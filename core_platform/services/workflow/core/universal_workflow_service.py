"""
Universal Workflow Service

Domain-agnostic workflow service that works with ANY entity type.
Replaces domain-specific workflow services with a unified approach.

Features (Phase 1 Integration):
- Entity validation against JSON schemas
- Entity snapshots for audit trail
- SLA deadline calculation
- Progress tracking
- Domain classification
- Type-safe operations

This service is the core of the Enterprise Workflow Architecture.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID, uuid4
from datetime import datetime, timedelta
from decimal import Decimal
import jsonschema
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.entities.workflow import (
    WorkflowDefinition,
    WorkflowRun,
    EntityTypeRegistry,
    DomainRegistry
)
from core_platform.repositories import (
    WorkflowDefinitionRepository,
    WorkflowRunRepository
)
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger
from core_platform.constants import RUN_STATUS_PENDING, RUN_STATUS_RUNNING

logger = get_logger(__name__)


class EntityValidationError(Exception):
    """Raised when entity validation fails"""
    def __init__(self, message: str, errors: List[Dict[str, Any]] = None):
        super().__init__(message)
        self.errors = errors or []


class EntityTypeMismatchError(Exception):
    """Raised when entity type doesn't match workflow definition"""
    pass


class WorkflowDefinitionNotFoundError(Exception):
    """Raised when workflow definition not found"""
    pass


class UniversalWorkflowService:
    """
    Universal Workflow Service - Domain-Agnostic

    This service can handle workflows for ANY business domain:
    - Finance (CapEx proposals, invoices, expense reports)
    - HR (job applications, employee onboarding, performance reviews)
    - Procurement (purchase orders, RFQs, vendor management)
    - Legal (contract reviews, compliance checks)
    - Operations (maintenance tickets, facility requests)

    Key Features:
    1. Entity Validation: Validates entities against JSON schemas
    2. Entity Snapshots: Creates immutable snapshots for audit trail
    3. SLA Management: Calculates and tracks SLA deadlines
    4. Progress Tracking: Initializes progress tracking
    5. Domain Classification: Works with any domain/entity type

    Usage Example:
        service = UniversalWorkflowService(session)

        # Works for CapEx
        result = await service.start_workflow_run(
            definition_id=capex_workflow_id,
            entity_type="capex_proposal",
            entity_id=proposal_id,
            entity_data={"amount": 50000, "category": "equipment", ...},
            started_by=user_id,
            workspace_id=workspace_id
        )

        # Works for HR
        result = await service.start_workflow_run(
            definition_id=hiring_workflow_id,
            entity_type="job_application",
            entity_id=application_id,
            entity_data={"position": "Engineer", "candidate": "John", ...},
            started_by=user_id,
            workspace_id=workspace_id
        )
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.definition_repo = WorkflowDefinitionRepository(session)
        self.run_repo = WorkflowRunRepository(session)
        self.workspace_repo = None  # Lazy loaded when needed

    async def start_workflow_run(
        self,
        definition_id: UUID,
        entity_type: str,
        entity_id: UUID,
        entity_data: Dict[str, Any],
        started_by: UUID,
        workspace_id: Optional[UUID],
        account_id: UUID,
        context: Optional[Dict[str, Any]] = None,
        sla_hours: Optional[int] = None
    ) -> ServiceResult[WorkflowRun]:
        """
        Start a workflow run for ANY entity type.

        This is domain-agnostic - it works with:
        - CapEx proposals
        - Job applications
        - Purchase orders
        - Contract reviews
        - Any custom entity type

        Args:
            definition_id: Workflow definition to execute
            entity_type: Type of entity (must match workflow's entity_type)
            entity_id: ID of the business entity
            entity_data: Complete entity data for validation and snapshot
            started_by: User who started the workflow
            workspace_id: Workspace ID (optional - validated and set to None if invalid)
            account_id: Account ID
            context: Additional context data (optional)
            sla_hours: Override SLA deadline (optional)

        Returns:
            ServiceResult with WorkflowRun entity

        Raises:
            WorkflowDefinitionNotFoundError: If workflow not found
            EntityTypeMismatchError: If entity type doesn't match
            EntityValidationError: If entity validation fails
        """
        try:
            logger.info(
                f"Starting universal workflow run",
                extra={
                    "definition_id": str(definition_id),
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "workspace_id": str(workspace_id)
                }
            )

            # Step 1: Load workflow definition
            definition = await self.definition_repo.get_by_id(definition_id)

            if not definition:
                raise WorkflowDefinitionNotFoundError(
                    f"Workflow definition {definition_id} not found"
                )

            logger.info(f"Loaded workflow definition: {definition.name}")

            # Step 2: Validate entity type matches definition
            if definition.entity_type != entity_type:
                raise EntityTypeMismatchError(
                    f"Workflow '{definition.name}' expects entity type "
                    f"'{definition.entity_type}', got '{entity_type}'"
                )

            logger.info(f"Entity type matches: {entity_type}")

            # Step 2.5: Validate workspace exists (or set to None if invalid)
            validated_workspace_id = await self._validate_workspace(workspace_id, account_id)
            if validated_workspace_id != workspace_id:
                if workspace_id:
                    logger.warning(
                        f"Workspace {workspace_id} not found - setting to None for account-level workflow"
                    )
                workspace_id = validated_workspace_id

            # Step 3: Validate entity data against JSON schema
            validation_result = await self._validate_entity(
                entity_data=entity_data,
                entity_schema=definition.entity_schema,
                entity_type=entity_type
            )

            if not validation_result['valid']:
                error_msg = f"Entity validation failed: {', '.join(validation_result['errors'])}"
                logger.error(error_msg)
                raise EntityValidationError(
                    error_msg,
                    errors=validation_result.get('error_details', [])
                )

            logger.info("Entity validation passed")

            # Step 4: Create entity snapshot (immutable audit trail)
            entity_snapshot = self._create_entity_snapshot(
                entity_data=entity_data,
                entity_type=entity_type,
                entity_id=entity_id
            )

            logger.info("Created entity snapshot")

            # Step 5: Calculate SLA deadline (if configured)
            sla_deadline = self._calculate_sla_deadline(
                definition=definition,
                override_hours=sla_hours
            )

            if sla_deadline:
                logger.info(f"SLA deadline calculated: {sla_deadline}")

            # Step 6: Generate run number
            run_number = await self._generate_run_number(workspace_id)

            logger.info(f"Generated run number: {run_number}")

            # Step 7: Prepare context
            workflow_context = {
                "entity": entity_data,
                "domain": definition.domain,
                "workflow_name": definition.name,
                "workflow_type": definition.workflow_type,
                "started_by_id": str(started_by),
                "started_at": datetime.utcnow().isoformat(),
                **(context or {})
            }

            # Step 8: Create workflow run with all Phase 1 features
            workflow_run = WorkflowRun(
                id=uuid4(),
                workflow_definition_id=definition.id,
                run_number=run_number,
                entity_type=entity_type,
                entity_id=entity_id,
                entity_snapshot=entity_snapshot,  # NEW: Phase 1.2
                status=RUN_STATUS_RUNNING,
                started_at=datetime.utcnow(),     # Set started_at when workflow run is created
                context=workflow_context,
                sla_deadline=sla_deadline,        # NEW: Phase 1.2
                sla_status='on_track' if sla_deadline else None,  # NEW: Phase 1.2
                progress_percentage=0,            # NEW: Phase 1.2
                started_by=started_by,
                account_id=account_id,
                workspace_id=workspace_id
            )

            # Step 9: Save workflow run
            self.session.add(workflow_run)
            await self.session.flush()

            logger.info(
                f"Created workflow run: {workflow_run.id}",
                extra={
                    "run_number": run_number,
                    "workflow_run_id": str(workflow_run.id)
                }
            )

            # Step 10: Seed initial step runs for progress tracking
            try:
                first_steps, execution_type = self._get_first_executable_steps_with_type(definition)
                if first_steps:
                    await self._seed_initial_step_runs(
                        workflow_run_id=workflow_run.id,
                        workflow_run=workflow_run,
                        first_group_steps=first_steps,
                        group_execution_type=execution_type
                    )
                    logger.info(f"Seeded {len(first_steps)} initial step runs (execution_type={execution_type})")
            except Exception as e:
                logger.warning(f"Failed to seed initial step runs: {e}", exc_info=True)

            return ServiceResult.success_result(
                data=workflow_run,
                message=f"Workflow run {run_number} started successfully"
            )

        except (
            WorkflowDefinitionNotFoundError,
            EntityTypeMismatchError,
            EntityValidationError
        ) as e:
            logger.error(f"Workflow start failed: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["WORKFLOW_START_FAILED"]
            )
        except Exception as e:
            logger.error(f"Unexpected error starting workflow: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to start workflow: {str(e)}",
                errors=["INTERNAL_ERROR"]
            )

    async def _validate_workspace(
        self,
        workspace_id: Optional[UUID],
        account_id: UUID
    ) -> Optional[UUID]:
        """
        Validate that the workspace exists and belongs to the account.

        Returns:
            - The workspace_id if valid
            - None if workspace_id is None or doesn't exist
        """
        if not workspace_id:
            return None

        try:
            # Lazy load workspace repository
            if self.workspace_repo is None:
                from core_platform.repositories import WorkspaceRepository
                self.workspace_repo = WorkspaceRepository(self.session)

            # Check if workspace exists and belongs to account
            workspace = await self.workspace_repo.get_by_id(workspace_id)

            if not workspace:
                logger.warning(f"Workspace {workspace_id} not found")
                return None

            if workspace.account_id != account_id:
                logger.warning(
                    f"Workspace {workspace_id} does not belong to account {account_id}"
                )
                return None

            return workspace_id

        except Exception as e:
            logger.error(f"Error validating workspace: {e}", exc_info=True)
            # On error, default to None for safety
            return None

    async def _validate_entity(
        self,
        entity_data: Dict[str, Any],
        entity_schema: Dict[str, Any],
        entity_type: str
    ) -> Dict[str, Any]:
        """
        Validate entity data against JSON schema.

        Returns:
            Dict with 'valid' (bool) and 'errors' (list of str)
        """
        try:
            if not entity_schema:
                logger.warning(f"No schema defined for entity type: {entity_type}")
                return {"valid": True, "errors": []}

            # Validate using jsonschema
            jsonschema.validate(instance=entity_data, schema=entity_schema)

            return {"valid": True, "errors": []}

        except jsonschema.ValidationError as e:
            # Extract user-friendly error messages
            errors = []
            error_details = []

            # Primary error
            error_path = ".".join(str(p) for p in e.path) if e.path else "root"
            error_msg = f"{error_path}: {e.message}"
            errors.append(error_msg)
            error_details.append({
                "field": error_path,
                "message": e.message,
                "validator": e.validator
            })

            # Additional errors from validator
            if hasattr(e, 'context') and e.context:
                for sub_error in e.context:
                    sub_path = ".".join(str(p) for p in sub_error.path) if sub_error.path else "root"
                    sub_msg = f"{sub_path}: {sub_error.message}"
                    errors.append(sub_msg)
                    error_details.append({
                        "field": sub_path,
                        "message": sub_error.message,
                        "validator": sub_error.validator
                    })

            return {
                "valid": False,
                "errors": errors,
                "error_details": error_details
            }
        except Exception as e:
            logger.error(f"Error validating entity: {e}", exc_info=True)
            return {
                "valid": False,
                "errors": [f"Validation error: {str(e)}"]
            }

    def _create_entity_snapshot(
        self,
        entity_data: Dict[str, Any],
        entity_type: str,
        entity_id: UUID
    ) -> Dict[str, Any]:
        """
        Create immutable entity snapshot for audit trail.

        The snapshot includes:
        - Complete entity data
        - Metadata (timestamp, type, ID)
        - Reason for snapshot
        """
        # Convert Decimal to float for JSON serialization
        def convert_decimals(obj):
            if isinstance(obj, dict):
                return {k: convert_decimals(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert_decimals(item) for item in obj]
            elif isinstance(obj, Decimal):
                return float(obj)
            return obj

        cleaned_data = convert_decimals(entity_data)

        snapshot = {
            **cleaned_data,
            "_snapshot_metadata": {
                "snapshot_timestamp": datetime.utcnow().isoformat(),
                "snapshot_reason": "workflow_start",
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "snapshot_version": "1.0"
            }
        }

        return snapshot

    def _calculate_sla_deadline(
        self,
        definition: WorkflowDefinition,
        override_hours: Optional[int] = None
    ) -> Optional[datetime]:
        """
        Calculate SLA deadline for workflow completion.

        Args:
            definition: Workflow definition (may have sla_hours in settings)
            override_hours: Override SLA hours

        Returns:
            Deadline datetime or None
        """
        sla_hours = override_hours

        # If not overridden, check definition settings
        if sla_hours is None and isinstance(definition.settings, dict):
            sla_hours = definition.settings.get('sla_hours')

        if sla_hours and sla_hours > 0:
            return datetime.utcnow() + timedelta(hours=sla_hours)

        return None

    async def _generate_run_number(self, workspace_id: Optional[UUID]) -> str:
        """
        Generate human-readable run number.

        Format: WF-YYYY-NNNNNN (e.g., WF-2025-000001)

        For workspace-level: Count within workspace
        For account-level: Count all (workspace_id is None)
        """
        year = datetime.utcnow().year

        # Count existing runs for this year and workspace (or account-level if None)
        if workspace_id:
            stmt = select(WorkflowRun).where(
                WorkflowRun.workspace_id == workspace_id,
                WorkflowRun.run_number.like(f"WF-{year}-%")
            )
        else:
            # For account-level workflows, count all runs with NULL workspace_id
            stmt = select(WorkflowRun).where(
                WorkflowRun.workspace_id.is_(None),
                WorkflowRun.run_number.like(f"WF-{year}-%")
            )

        result = await self.session.execute(stmt)
        existing_runs = result.scalars().all()

        next_number = len(existing_runs) + 1

        return f"WF-{year}-{next_number:06d}"

    async def update_progress(
        self,
        workflow_run_id: UUID,
        progress_percentage: int
    ) -> ServiceResult[WorkflowRun]:
        """
        Update workflow run progress.

        Args:
            workflow_run_id: Workflow run ID
            progress_percentage: Progress (0-100)

        Returns:
            ServiceResult with updated WorkflowRun
        """
        try:
            run = await self.run_repo.get_by_id(workflow_run_id)

            if not run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["NOT_FOUND"]
                )

            # Validate progress percentage
            if not 0 <= progress_percentage <= 100:
                return ServiceResult.error_result(
                    message="Progress must be between 0 and 100",
                    errors=["INVALID_PROGRESS"]
                )

            run.progress_percentage = progress_percentage

            # Update SLA status based on progress and deadline
            if run.sla_deadline:
                run.sla_status = self._calculate_sla_status(
                    deadline=run.sla_deadline,
                    progress=progress_percentage
                )

            await self.session.flush()

            return ServiceResult.success_result(
                data=run,
                message=f"Progress updated to {progress_percentage}%"
            )

        except Exception as e:
            logger.error(f"Error updating progress: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=str(e),
                errors=["UPDATE_FAILED"]
            )

    def _calculate_sla_status(self, deadline: datetime, progress: int) -> str:
        """
        Calculate SLA status based on deadline and progress.

        Returns: 'on_track', 'at_risk', or 'breached'
        """
        now = datetime.utcnow()

        # Already breached?
        if now > deadline:
            return 'breached'

        # Calculate time remaining
        time_remaining = deadline - now
        time_total = deadline - (deadline - timedelta(hours=48))  # Assume 48h default

        time_remaining_pct = (time_remaining.total_seconds() / time_total.total_seconds()) * 100

        # At risk if less than 20% time remaining and less than 80% complete
        if time_remaining_pct < 20 and progress < 80:
            return 'at_risk'

        return 'on_track'

    def _get_first_executable_steps(self, definition: 'WorkflowDefinition') -> List[Dict[str, Any]]:
        """Extract the first group of executable steps from workflow definition."""
        steps, _ = self._get_first_executable_steps_with_type(definition)
        return steps

    def _get_first_executable_steps_with_type(self, definition: 'WorkflowDefinition') -> tuple[List[Dict[str, Any]], str]:
        """
        Extract the first group of executable steps and its execution type.

        Returns:
            Tuple of (steps_list, execution_type) where execution_type is 'sequential' or 'parallel'
        """
        try:
            # Parse the definition JSON - it's stored as dict in the Column
            workflow_def = definition.definition

            # If it's a dict already (from ORM), use it directly
            if isinstance(workflow_def, dict):
                # Get first step group or direct steps
                if 'step_groups' in workflow_def and workflow_def.get('step_groups'):
                    first_group = workflow_def['step_groups'][0]
                    steps = first_group.get('steps', [])
                    execution_type = first_group.get('execution_type', 'sequential')

                    if isinstance(steps, list):
                        return (steps, execution_type)
                elif 'steps' in workflow_def:
                    steps = workflow_def.get('steps', [])
                    if isinstance(steps, list):
                        # Direct steps default to sequential
                        return (steps[:1], 'sequential')

        except Exception as e:
            logger.warning(f"Failed to extract first steps: {e}")

        return ([], 'sequential')

    async def _seed_initial_step_runs(
        self,
        workflow_run_id: UUID,
        workflow_run: 'WorkflowRun',
        first_group_steps: List[Dict[str, Any]],
        group_execution_type: str = 'sequential'
    ) -> None:
        """
        Create initial StepRun records for the first executable group.

        For sequential groups: Only first step is 'pending', rest are 'paused'
        For parallel groups: All steps are 'pending'
        """
        from core_platform.entities.workflow.step_run import StepRun
        from core_platform.constants import STEP_STATUS_PENDING, STEP_NOT_STARTED

        for idx, step_def in enumerate(first_group_steps):
            # Determine status based on execution type
            if group_execution_type == 'sequential':
                # Only first step is pending, rest are not_started (waiting for previous step)
                status = STEP_STATUS_PENDING if idx == 0 else STEP_NOT_STARTED
            else:
                # Parallel: all steps are pending (ready to run)
                status = STEP_STATUS_PENDING

            # Build metadata from step definition
            metadata = {
                'is_cross_util_step': step_def.get('is_cross_util_step'),
                'cross_util_action': step_def.get('cross_util_action'),
                'cross_util_request_id': step_def.get('cross_util_request_id'),
                'business_role_code': step_def.get('business_role_code'),
                'business_role_name': step_def.get('business_role_name'),
                'description': step_def.get('description'),
                'timeout_hours': step_def.get('timeout_hours') or step_def.get('sla_hours'),
                'level_order': step_def.get('level_order'),
                'shortfall_amount': step_def.get('shortfall_amount'),
                'required_amount': step_def.get('required_amount'),
            }
            # Remove None values
            metadata = {k: v for k, v in metadata.items() if v is not None}

            step_run = StepRun(
                id=uuid4(),
                workflow_run_id=workflow_run_id,
                step_id=step_def.get('id'),
                step_name=step_def.get('name', 'Step'),
                step_type=step_def.get('type', 'action'),
                status=status,
                sequence=idx,  # Set sequence number for proper ordering
                context={
                    'inputs': step_def.get('inputs', {}),
                    'agent_type': step_def.get('agent_type'),
                    'metadata': metadata,  # Store all metadata in a nested object
                },
                account_id=workflow_run.account_id,
                workspace_id=workflow_run.workspace_id
            )

            self.session.add(step_run)

        await self.session.flush()

