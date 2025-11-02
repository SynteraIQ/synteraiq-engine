"""
Service layer for workflow execution.

Handles starting workflow runs with proper definition resolution,
snapshot creation, and Temporal integration.
"""

from typing import Any, Dict, List, Optional, Tuple, Type
from uuid import UUID
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import ValidationException, BusinessException
from core_platform.utils.logging import (
    get_logger,
    LogEvent,
    log_workflow_event,
    log_audit_trail
)
from core_platform.entities.workflow import (
    WorkflowDefinition,
    WorkflowRun
)
from core_platform.repositories import (
    WorkflowDefinitionRepository,
    WorkflowRunRepository
)
from core_platform.repositories.workflow.step_run import StepRunRepository
from flow.core.models import WorkflowDefinition as WorkflowModel
from flow.temporal.workflows import UniversalWorkflow

# Constants
DEFAULT_TIMEOUT_MINUTES = 10080  # 7 days
DEFAULT_TAT_HOURS = 48
DEFAULT_STEP_TIMEOUT_HOURS = 72
TEMPORAL_TASK_QUEUE = "workflow-execution-queue"


class WorkflowExecutionService:
    """Service for executing workflow runs."""

    def __init__(
        self,
        session: AsyncSession,
        temporal_client: Optional[TemporalClient] = None
    ):
        self.session = session
        # Store the client for lazy initialization
        self._temporal_client = temporal_client
        self._definition_repo = WorkflowDefinitionRepository(session)
        self._run_repo = WorkflowRunRepository(session)
        self._step_repo = StepRunRepository(session)

        # Initialize service logger
        self.logger = get_logger(__name__)

    @property
    def temporal_client(self):
        """Lazy-load the Temporal client when needed."""
        return self._temporal_client

    async def _ensure_temporal_client(self):
        """Ensure Temporal client is initialized."""
        if not self._temporal_client:
            from flow.temporal.client import get_temporal_client
            self._temporal_client = await get_temporal_client()
            self.logger.info("Temporal client initialized successfully")

    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowExecutionService"

    async def start_workflow_run(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        definition_id: Optional[UUID] = None,
        slug: Optional[str] = None,
        version: Optional[str] = None,
        target_entity_type: str = "CapExProposal",
        target_entity_id: UUID = None,
        context: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Start a new workflow run with proper snapshot and Temporal execution.

        Args:
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID (optional)
            definition_id: Direct definition ID (takes precedence)
            slug: Definition slug (used if definition_id not provided)
            version: Specific version (None for latest published)
            target_entity_type: Type[Any]of entity being processed
            target_entity_id: ID of the target entity
            context: Runtime context including:
                - proposal_id: CapEx proposal ID
                - amount: Proposal amount
                - currency: Currency code
                - department: Department code
                - user_id: Initiating user
                - Additional dynamic data

        Returns:
            ServiceResult containing workflow run and temporal workflow ID

        Raises:
            ValueError: If definition not found or not published
        """
        try:
            # Log workflow start attempt
            self.logger.info(
                f"Starting workflow run",
                extra={
                    'account_id': str(account_id),
                    'workspace_id': str(workspace_id) if workspace_id else None,
                    'definition_id': str(definition_id) if definition_id else None,
                    'slug': slug,
                    'version': version,
                    'target_entity_type': target_entity_type,
                    'target_entity_id': str(target_entity_id) if target_entity_id else None
                }
            )

            # Resolve the canonical definition
            definition = await self._resolve_definition(
                account_id=account_id,
                workspace_id=workspace_id,
                definition_id=definition_id,
                slug=slug,
                version=version
            )

            if definition:
                self.logger.debug(
                    f"Successfully resolved workflow definition",
                    extra={
                        'definition_id': str(definition.id),
                        'slug': definition.name,
                        'version': str(definition.version),
                        'status': definition.is_active
                    }
                )

            if not definition:
                # self.service_logger.log_validation_error(
                #     field="workflow_definition",
                #     value=f"definition_id={definition_id}, slug={slug}, version={version}",
                #     rule="definition_not_found",
                #     entity_type="WorkflowDefinition"
                # )

                return ServiceResult.error_result(
                    message="Workflow definition not found",
                    errors=["No workflow definition matches the provided criteria"],
                    metadata={
                        "definition_id": str(definition_id) if definition_id else None,
                        "slug": slug,
                        "version": version
                    }
                )

            if not definition.is_active:
                # self.service_logger.log_business_rule_violation(
                #     rule="workflow_definition_must_be_published",
                #     entity_type="WorkflowDefinition",
                #     entity_id=definition.id,
                #     context={"current_status": definition.status, "required_status": "published"}
                # )

                return ServiceResult.error_result(
                    message=f"Workflow definition is not published",
                    errors=["Workflow definition is not published"],
                    metadata={
                        "definition_id": str(definition.id),
                        "status": "not_published"
                    }
                )

            # Apply dynamic tweaks based on context
            snapshot = await self._compute_dynamic_snapshot(
                definition=definition,
                context=context or {}
            )

            # Get started_by from context or use a default
            ctx = context or {}
            started_by_id = None
            if 'submitter_id' in ctx:
                try:
                    started_by_id = UUID(ctx['submitter_id']) if isinstance(ctx['submitter_id'], str) else ctx['submitter_id']
                except (ValueError, TypeError):
                    pass
            if not started_by_id and 'user_id' in ctx:
                try:
                    started_by_id = UUID(ctx['user_id']) if isinstance(ctx['user_id'], str) else ctx['user_id']
                except (ValueError, TypeError):
                    pass

            # Create the workflow run with snapshot (using definition.id for both workflow_id and definition_id)
            workflow_run = await self._run_repo.create_run_with_snapshot(
                workflow_id=definition.id,  # Using definition ID directly as workflow ID
                definition_id=definition.id,
                definition_version=str(definition.version),
                definition_snapshot=snapshot,
                target_entity_type=target_entity_type,
                target_entity_id=target_entity_id,
                context=ctx,
                timeout_minutes=definition.settings.get('timeout_minutes', DEFAULT_TIMEOUT_MINUTES) if hasattr(definition, 'settings') and definition.settings else DEFAULT_TIMEOUT_MINUTES,
                account_id=account_id,
                workspace_id=workspace_id,
                started_by=started_by_id
            )

            # Seed initial step runs
            first_steps = await self._get_first_executable_steps(snapshot)
            await self._run_repo.seed_initial_step_runs(
                workflow_run_id=workflow_run.id,
                first_group_steps=first_steps
            )

            # CRITICAL: Commit the transaction BEFORE starting Temporal workflow
            # The Temporal activity will run in a separate DB session and needs to see the workflow_run record
            await self.session.commit()
            self.logger.debug(f"Committed workflow_run {workflow_run.id} to database before starting Temporal workflow")

            # Start Temporal workflow
            # Ensure required fields are not None
            if not workspace_id:
                raise ValueError("workspace_id is required")
            if not started_by_id:
                raise ValueError("started_by is required (must be provided in context as 'submitter_id' or 'user_id')")

            temporal_workflow_id = await self._start_temporal_workflow(
                workflow_run_id=workflow_run.id,
                workflow_definition=snapshot,
                context=context or {},
                entity_type=target_entity_type,
                entity_id=target_entity_id,
                account_id=account_id,
                workspace_id=workspace_id,
                started_by=started_by_id
            )

            # Log successful workflow start
            log_workflow_event(
                event=LogEvent.WORKFLOW_STARTED,
                message=f"Workflow run {workflow_run.id} started for {target_entity_type} {target_entity_id}",
                workflow_run_id=workflow_run.id,
                extra={
                    'definition_id': str(definition.id),
                    'definition_version': definition.version,
                    'target_entity_type': target_entity_type,
                    'target_entity_id': str(target_entity_id) if target_entity_id else None,
                    'temporal_workflow_id': temporal_workflow_id,
                    'steps_count': len(first_steps)
                }
            )

            # Log audit trail
            log_audit_trail(
                action="START",
                entity_type="WorkflowRun",
                entity_id=workflow_run.id,
                user_id=context.get('user_id') if context else None,
                changes={
                    "initial_data": {
                        "definition_id": str(definition.id),
                        "target_entity_type": target_entity_type,
                        "target_entity_id": str(target_entity_id) if target_entity_id else None,
                        "status": "running"
                    }
                }
            )

            # Transaction committed automatically by @transactional decorator

            result_data = {
                "workflow_run": workflow_run,
                "workflow_run_id": workflow_run.id,
                "temporal_workflow_id": temporal_workflow_id,
                "definition_id": definition.id,
                "definition_version": definition.version,
                "steps_count": len(first_steps)
            }

            return ServiceResult.success_result(
                message=f"Workflow run started successfully",
                data=result_data,
                metadata={
                    "workflow_run_id": str(workflow_run.id),
                    "temporal_workflow_id": temporal_workflow_id,
                    "target_entity_type": target_entity_type,
                    "target_entity_id": str(target_entity_id) if target_entity_id else None,
                    "definition_version": definition.version
                }
            )

        except ValidationException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Validation error: {str(e)}"],
                metadata={"validation_error": True}
            )
        except BusinessException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Business error: {str(e)}"],
                metadata={"business_error": True}
            )
        except Exception as e:
            self.logger.error(
                f"Failed to start workflow run: {e}",
                exc_info=True,
                extra={
                    'account_id': str(account_id),
                    'definition_id': str(definition_id) if definition_id else None,
                    'slug': slug,
                    'target_entity_type': target_entity_type,
                    'target_entity_id': str(target_entity_id) if target_entity_id else None,
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Failed to start workflow run",
                errors=[f"System error: {str(e)}"],
                metadata={"error_type": type(e).__name__}
            )

    async def _resolve_definition(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        definition_id: Optional[UUID],
        slug: Optional[str],
        version: Optional[str]
    ) -> Optional[WorkflowDefinition]:
        """Resolve the workflow definition from various inputs."""
        if definition_id:
            # Direct ID lookup
            definition = await self._definition_repo.get_by_id(definition_id)
            # Verify account access
            if definition and definition.account_id != account_id:
                return None
            return definition

        elif slug:
            # Lookup by slug and version
            return await self._definition_repo.get_by_slug_and_version(
                account_id=account_id,
                slug=slug,
                version=version,
                workspace_id=workspace_id
            )

        return None

    async def _compute_dynamic_snapshot(
        self,
        definition: WorkflowDefinition,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Create simple snapshot with metadata.

        Args:
            definition: Base workflow definition
            context: Runtime context

        Returns:
            Workflow snapshot with basic metadata
        """
        # Start with base definition
        snapshot = definition.definition.copy() if isinstance(definition.definition, dict) else {}

        # Add metadata
        snapshot['_metadata'] = {
            'definition_id': str(definition.id),
            'definition_version': definition.version,
            'snapshot_created_at': datetime.utcnow().isoformat(),
            'account_id': str(definition.account_id),
            'workspace_id': str(definition.workspace_id) if definition.workspace_id else None
        }

        return snapshot

    async def _get_first_executable_steps(
        self,
        workflow_snapshot: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Extract the first group of executable steps from the snapshot."""
        # Parse the snapshot to get workflow model
        try:
            workflow_model = WorkflowModel.from_dict(workflow_snapshot)

            # Get first step group or direct steps
            if workflow_model.step_groups:
                first_group = workflow_model.step_groups[0]
                return [step.to_dict() for step in first_group.steps]
            elif workflow_model.steps:
                # Return first batch of parallel steps or single step
                first_steps = []
                for step in workflow_model.steps:
                    if not hasattr(step, 'depends_on') or not step.depends_on:
                        first_steps.append(step.to_dict())
                return first_steps[:1] if not first_steps else first_steps

        except Exception:
            # Fallback to direct dictionary parsing
            if 'step_groups' in workflow_snapshot and workflow_snapshot['step_groups']:
                first_group = workflow_snapshot['step_groups'][0]
                return first_group.get('steps', [])
            elif 'steps' in workflow_snapshot:
                return workflow_snapshot['steps'][:1]

        return []

    # Removed _get_or_create_workflow_entity - no longer needed without backward compatibility
    # Now using definition.id directly as workflow_id

    async def _start_temporal_workflow(
        self,
        workflow_run_id: UUID,
        workflow_definition: Dict[str, Any],
        context: Dict[str, Any],
        entity_type: str,
        entity_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        started_by: UUID
    ) -> str:
        """
        Start Temporal workflow execution.

        Args:
            workflow_run_id: ID of the workflow run
            workflow_definition: Complete workflow definition snapshot
            context: Runtime context
            entity_type: Type of entity being processed
            entity_id: ID of the entity
            account_id: Account ID
            workspace_id: Workspace ID
            started_by: User who started the workflow

        Returns:
            Temporal workflow ID
        """
        from flow.temporal.models import WorkflowInput
        from flow.core.models import WorkflowDefinition as FlowWorkflowDefinition

        temporal_workflow_id = f"workflow-run-{workflow_run_id}"

        if self.temporal_client:
            # Convert workflow_definition dict to FlowWorkflowDefinition object
            flow_workflow_def = FlowWorkflowDefinition.from_dict(workflow_definition)

            # Create proper WorkflowInput Pydantic object
            workflow_input = WorkflowInput(
                workflow_run_id=workflow_run_id,
                workflow_definition=flow_workflow_def,
                entity_type=entity_type,
                entity_id=entity_id,
                entity_data=context,  # The context contains the entity data
                workspace_id=workspace_id,
                account_id=account_id,
                started_by=started_by,
                sla_deadline=None,
                context={}  # Additional context if needed
            )

            # Start actual Temporal workflow with proper input
            handle = await self.temporal_client.start_workflow(
                UniversalWorkflow.run,
                workflow_input,  # Pass the WorkflowInput Pydantic object
                id=temporal_workflow_id,
                task_queue=TEMPORAL_TASK_QUEUE
            )
            return handle.id
        else:
            # For testing without Temporal
            return temporal_workflow_id

    async def pause_workflow(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: str = None
    ) -> bool:
        """
        Pause a workflow run.

        Args:
            workflow_run_id: The workflow run to pause
            user_id: The user pausing the workflow
            reason: Optional reason for pausing

        Returns:
            True if successfully paused
        """
        workflow_run = await self._run_repo.get_by_id(workflow_run_id)

        if not workflow_run:
            self.service_logger.log_validation_error(
                field="workflow_run_id",
                value=str(workflow_run_id),
                rule="workflow_run_exists",
                entity_type="WorkflowRun"
            )
            raise ValueError(f"Workflow run {workflow_run_id} not found")

        if workflow_run.status not in ['running', 'pending']:
            self.service_logger.log_business_rule_violation(
                rule="workflow_must_be_running_or_pending_to_pause",
                entity_type="WorkflowRun",
                entity_id=workflow_run_id,
                context={"current_status": workflow_run.status, "allowed_statuses": ["running", "pending"]}
            )
            raise ValueError(f"Cannot pause workflow in {workflow_run.status} status")

        # Update workflow run status
        workflow_run.status = 'paused'
        workflow_run.context = {
            **workflow_run.context,
            'paused_at': datetime.utcnow().isoformat(),
            'paused_by': str(user_id),
            'pause_reason': reason
        }

        await self.session.flush()

        # Log workflow pause event
        log_workflow_event(
            event=LogEvent.WORKFLOW_PAUSED,
            message=f"Workflow run {workflow_run_id} paused by user {user_id}: {reason or 'No reason provided'}",
            workflow_run_id=workflow_run_id,
            user_id=str(user_id),
            extra={
                'pause_reason': reason,
                'previous_status': workflow_run.status,
                'new_status': 'paused'
            }
        )

        # If using Temporal, send pause signal
        if self.temporal_client:
            try:
                handle = self.temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await handle.signal("pause_workflow", {"reason": reason})
            except Exception as e:
                # Log but don't fail - workflow might not be in Temporal
                self.service_logger.log_external_service_call(
                    service_name="temporal",
                    operation="pause_workflow",
                    success=False,
                    error=str(e)
                )

        return True

    async def resume_workflow(
        self,
        workflow_run_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Resume a paused workflow run.

        Args:
            workflow_run_id: The workflow run to resume
            user_id: The user resuming the workflow

        Returns:
            True if successfully resumed
        """
        workflow_run = await self._run_repo.get_by_id(workflow_run_id)

        if not workflow_run:
            self.service_logger.log_validation_error(
                field="workflow_run_id",
                value=str(workflow_run_id),
                rule="workflow_run_exists",
                entity_type="WorkflowRun"
            )
            raise ValueError(f"Workflow run {workflow_run_id} not found")

        if workflow_run.status != 'paused':
            self.service_logger.log_business_rule_violation(
                rule="workflow_must_be_paused_to_resume",
                entity_type="WorkflowRun",
                entity_id=workflow_run_id,
                context={"current_status": workflow_run.status, "required_status": "paused"}
            )
            raise ValueError(f"Workflow is not paused (status: {workflow_run.status})")

        # Update workflow run status
        workflow_run.status = 'running'
        workflow_run.context = {
            **workflow_run.context,
            'resumed_at': datetime.utcnow().isoformat(),
            'resumed_by': str(user_id)
        }

        await self.session.flush()

        # Log workflow resume event
        log_workflow_event(
            event=LogEvent.WORKFLOW_RESUMED,
            message=f"Workflow run {workflow_run_id} resumed by user {user_id}",
            workflow_run_id=workflow_run_id,
            user_id=str(user_id),
            extra={
                'previous_status': 'paused',
                'new_status': 'running'
            }
        )

        # If using Temporal, send resume signal
        if self.temporal_client:
            try:
                handle = self.temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await handle.signal("resume_workflow", {})
            except Exception as e:
                # Log but don't fail - workflow might not be in Temporal
                self.service_logger.log_external_service_call(
                    service_name="temporal",
                    operation="resume_workflow",
                    success=False,
                    error=str(e)
                )

        return True

    async def send_approval_decision(
        self,
        workflow_run_id: UUID,
        step_run_id: UUID,
        user_id: UUID,
        decision: str,
        comment: Optional[str] = None
    ) -> bool:
        """
        Send approval decision signal to Temporal workflow.

        Args:
            workflow_run_id: The workflow run to signal
            step_run_id: The step being approved/rejected
            user_id: The user making the decision
            decision: The decision (approved/rejected)
            comment: Optional comment

        Returns:
            True if signal sent successfully
        """
        # Validate workflow run exists
        workflow_run = await self._run_repo.get_by_id(workflow_run_id)

        if not workflow_run:
            self.logger.warning(
                f"Cannot send approval signal - workflow run {workflow_run_id} not found"
            )
            return False

        # Log the approval decision event
        log_workflow_event(
            event=LogEvent.WORKFLOW_APPROVAL_DECISION,
            message=f"Sending {decision} signal for step {step_run_id} in workflow {workflow_run_id}",
            workflow_run_id=workflow_run_id,
            user_id=str(user_id),
            extra={
                'step_run_id': str(step_run_id),
                'decision': decision,
                'comment': comment,
                'workflow_status': workflow_run.status
            }
        )

        # Ensure Temporal client is initialized
        await self._ensure_temporal_client()

        # If using Temporal, send approval decision signal
        if self._temporal_client:
            try:
                handle = self._temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await handle.signal("approval_decision", {
                    "step_id": str(step_run_id),
                    "decision": decision,
                    "user_id": str(user_id),
                    "comment": comment,
                    "timestamp": datetime.utcnow().isoformat()
                })

                self.logger.info(
                    f"Successfully sent {decision} signal to Temporal workflow {workflow_run_id}"
                )

            except Exception as e:
                # Log but don't fail - workflow might not be in Temporal
                self.logger.warning(
                    f"Failed to send approval signal to Temporal: {e}",
                    extra={
                        'workflow_run_id': str(workflow_run_id),
                        'step_run_id': str(step_run_id),
                        'decision': decision,
                        'error': str(e)
                    }
                )
                # Return False to indicate signal wasn't sent
                return False
        else:
            self.logger.debug(
                "Temporal client not configured - approval decision not sent to workflow engine"
            )

        return True

    async def get_workflow_run_by_id(self, run_id: UUID) -> Optional[WorkflowRun]:
        """
        Get a workflow run by ID.

        Args:
            run_id: The workflow run ID

        Returns:
            WorkflowRun or None if not found
        """
        return await self._run_repo.get_by_id(run_id)

    async def list_workflow_runs(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Filters
        status: Optional[str] = None,
        definition_id: Optional[UUID] = None,
        target_entity_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        domain: Optional[str] = None,
        # Search
        search_term: Optional[str] = None,
        # Date range
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        # Sorting
        sort_by: str = "started_at",
        sort_order: str = "desc",
        # Pagination
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult:
        """
        List/Search workflow runs with filtering, search, and pagination.

        Single method for both listing and searching workflow runs.

        Args:
            account_id: Account ID
            workspace_id: Optional workspace ID for scoping
            status: Optional status filter
            definition_id: Optional definition ID filter
            target_entity_id: Optional target entity ID filter
            entity_type: Optional entity type filter
            domain: Optional domain filter
            search_term: Text search term
            date_from: Start date filter
            date_to: End date filter
            sort_by: Sort field
            sort_order: Sort order (asc/desc)
            limit: Number of results to return
            offset: Offset for pagination

        Returns:
            ServiceResult with data containing items and total count
        """
        from sqlalchemy import select, func, and_, or_
        from core_platform.entities.workflow.workflow_run import WorkflowRun

        # Build query filters
        filters = [WorkflowRun.account_id == account_id]

        if workspace_id:
            filters.append(WorkflowRun.workspace_id == workspace_id)

        if status:
            filters.append(WorkflowRun.status == status)

        if definition_id:
            filters.append(WorkflowRun.workflow_definition_id == definition_id)

        if target_entity_id:
            filters.append(WorkflowRun.target_entity_id == target_entity_id)

        if entity_type:
            filters.append(WorkflowRun.entity_type == entity_type)

        if domain:
            filters.append(WorkflowRun.domain == domain)

        # Date range filters
        if date_from:
            filters.append(WorkflowRun.started_at >= date_from)

        if date_to:
            filters.append(WorkflowRun.started_at <= date_to)

        # Text search
        if search_term:
            filters.append(
                or_(
                    WorkflowRun.current_stage.ilike(f"%{search_term}%"),
                    WorkflowRun.status.ilike(f"%{search_term}%"),
                    WorkflowRun.error_message.ilike(f"%{search_term}%") if hasattr(WorkflowRun, 'error_message') else False
                )
            )

        # Count total
        count_query = select(func.count()).select_from(WorkflowRun).where(and_(*filters))
        total_result = await self.session.execute(count_query)
        total = total_result.scalar() or 0

        # Get paginated results with sorting
        query = select(WorkflowRun).where(and_(*filters))

        # Dynamic sorting
        if hasattr(WorkflowRun, sort_by):
            sort_column = getattr(WorkflowRun, sort_by)
            if sort_order.lower() == "asc":
                query = query.order_by(sort_column.asc())
            else:
                query = query.order_by(sort_column.desc())
        else:
            # Default sorting
            query = query.order_by(WorkflowRun.started_at.desc())

        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        runs = result.scalars().all()

        return ServiceResult(
            success=True,
            status=ServiceResultStatus.SUCCESS,
            message=f"Found {total} workflow runs",
            data={
                "items": runs,
                "total": total
            }
        )

    async def get_steps_for_run(self, run_id: UUID) -> List[Any]:
        """
        Get all steps for a workflow run.

        Args:
            run_id: The workflow run ID

        Returns:
            List of step runs
        """
        return await self._step_repo.find_by_workflow_run(run_id)

    async def get_step_run_by_id(self, step_run_id: UUID) -> Optional[Any]:
        """
        Get a step run by ID.

        Args:
            step_run_id: The step run ID

        Returns:
            Step run entity or None
        """
        return await self._step_repo.get_by_id(step_run_id)

    async def approve_workflow_step(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        comment: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve the current pending step in a workflow.

        This method:
        1. Finds the current pending step
        2. Marks it as approved
        3. Triggers the next step (if any)
        4. Updates proposal status when workflow completes

        Args:
            workflow_run_id: The workflow run ID
            user_id: User performing the approval
            comment: Optional approval comment

        Returns:
            ServiceResult with step approval details
        """
        try:
            # Get the current pending step
            # Include 'waiting' for approval steps that are waiting for signals
            # Order by sequence for sequential workflows (not created_at)
            from core_platform.entities.workflow import StepRun
            stmt = select(StepRun).where(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.status.in_(["pending", "running", "waiting"])
            ).order_by(StepRun.sequence, StepRun.created_at)  # Use sequence first!

            result = await self.session.execute(stmt)
            current_step = result.first()

            if not current_step:
                return ServiceResult.error_result(
                    message="No pending approval step found",
                    errors=["NO_PENDING_STEP"]
                )

            step_run = current_step[0]
            self.logger.info(f"Found pending step: {step_run.id} - {step_run.step_name}")

            # RBAC: Validate user can approve this step
            can_approve, error_message = await self._validate_user_can_approve_step(
                user_id=user_id,
                step_run=step_run,
                workflow_run_id=workflow_run_id
            )

            if not can_approve:
                self.logger.warning(
                    f"❌ RBAC DENIAL: User {user_id} cannot approve step {step_run.step_name}\n"
                    f"   Reason: {error_message}"
                )
                return ServiceResult.error_result(
                    message=error_message,
                    errors=["UNAUTHORIZED_APPROVAL"],
                    metadata={
                        "user_id": str(user_id),
                        "step_id": step_run.step_id,
                        "step_name": step_run.step_name,
                        "required_role": step_run.context.get('metadata', {}).get('business_role_code')
                    }
                )

            self.logger.info(f"✅ RBAC: User {user_id} authorized to approve step")

            # Concurrent approval protection: Re-check status before updating
            # (Another user might have approved between RBAC check and now)
            await self.session.refresh(step_run)

            if step_run.status not in ["pending", "running", "waiting"]:
                self.logger.warning(
                    f"⚠️  CONCURRENT APPROVAL DETECTED:\n"
                    f"   Step {step_run.step_name} already {step_run.status}\n"
                    f"   Another user may have approved this step"
                )
                return ServiceResult.error_result(
                    message=f"This step has already been {step_run.status}",
                    errors=["STEP_ALREADY_COMPLETED"],
                    metadata={
                        "step_id": step_run.step_id,
                        "current_status": step_run.status,
                        "completed_by": str(step_run.actor_id) if step_run.actor_id else None
                    }
                )

            self.logger.info(f"✅ Concurrent check passed: Step still {step_run.status}")

            # Send approval signal to Temporal
            signal_sent = await self.send_approval_decision(
                workflow_run_id=workflow_run_id,
                step_run_id=step_run.id,
                user_id=user_id,
                decision="approved",
                comment=comment
            )

            if not signal_sent:
                self.logger.warning(f"Failed to send approval signal to Temporal for step {step_run.id}")

            # Update step status to completed
            step_run.status = "completed"
            step_run.completed_at = datetime.now()
            step_run.actor_id = user_id
            step_run.action = "approved"
            step_run.result = {"comment": comment} if comment else {}

            await self.session.flush()

            # Check if there are more steps (pending OR not_started)
            stmt = select(StepRun).where(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.status.in_(["pending", "not_started"])
            ).order_by(StepRun.sequence, StepRun.created_at)

            result = await self.session.execute(stmt)
            next_steps = result.all()

            workflow_complete = len(next_steps) == 0
            next_step_name = None

            if not workflow_complete and next_steps:
                # Activate the next step (not_started → pending, or keep pending)
                next_step = next_steps[0][0]
                next_step.status = "pending"  # Ready for approval
                next_step.started_at = datetime.now() if not next_step.started_at else next_step.started_at
                next_step_name = next_step.step_name
                await self.session.flush()
                self.logger.info(f"Activated next step: {next_step_name} (sequence={next_step.sequence})")

            # Update workflow run status if complete
            if workflow_complete:
                workflow_run = await self._run_repo.get_by_id(workflow_run_id)
                if workflow_run:
                    workflow_run.status = "completed"
                    workflow_run.completed_at = datetime.now()
                    await self.session.flush()

                # Update proposal status to approved
                from core_platform.entities.finance.capex import CapExProposal
                stmt = select(CapExProposal).where(
                    CapExProposal.workflow_run_id == workflow_run_id
                )
                prop_result = await self.session.execute(stmt)
                proposal = prop_result.scalar_one_or_none()
                if proposal:
                    proposal.status = "approved"
                    proposal.approved_by = user_id
                    proposal.approved_at = datetime.now()
                    proposal.is_locked = True  # Required by ck_capex_final_locked constraint
                    await self.session.flush()

            return ServiceResult.success_result(
                message=f"Step '{step_run.step_name}' approved successfully",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": str(step_run.id),
                    "step_name": step_run.step_name,
                    "approved_by": str(user_id),
                    "approved_at": datetime.now().isoformat(),
                    "workflow_status": "completed" if workflow_complete else "running",
                    "next_step": next_step_name,
                    "is_complete": workflow_complete
                }
            )

        except Exception as e:
            self.logger.error(f"Error approving workflow step: {e}")
            return ServiceResult.error_result(
                message="Failed to approve workflow step",
                errors=[str(e)]
            )

    async def reject_workflow_step(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Reject the current pending step in a workflow.

        This method:
        1. Finds the current pending step
        2. Marks it as rejected
        3. Stops the workflow
        4. Updates proposal status to rejected

        Args:
            workflow_run_id: The workflow run ID
            user_id: User performing the rejection
            reason: Rejection reason

        Returns:
            ServiceResult with step rejection details
        """
        try:
            # Get the current pending step
            # Order by sequence for sequential workflows (not created_at)
            from core_platform.entities.workflow import StepRun
            stmt = select(StepRun).where(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.status.in_(["pending", "running"])
            ).order_by(StepRun.sequence, StepRun.created_at)  # Use sequence first!

            result = await self.session.execute(stmt)
            current_step = result.first()

            if not current_step:
                return ServiceResult.error_result(
                    message="No pending approval step found",
                    errors=["NO_PENDING_STEP"]
                )

            step_run = current_step[0]
            self.logger.info(f"Found pending step to reject: {step_run.id} - {step_run.step_name}")

            # RBAC: Validate user can reject this step
            can_reject, error_message = await self._validate_user_can_approve_step(
                user_id=user_id,
                step_run=step_run,
                workflow_run_id=workflow_run_id
            )

            if not can_reject:
                self.logger.warning(
                    f"❌ RBAC DENIAL: User {user_id} cannot reject step {step_run.step_name}\n"
                    f"   Reason: {error_message}"
                )
                return ServiceResult.error_result(
                    message=error_message,
                    errors=["UNAUTHORIZED_REJECTION"],
                    metadata={
                        "user_id": str(user_id),
                        "step_id": step_run.step_id,
                        "step_name": step_run.step_name
                    }
                )

            self.logger.info(f"✅ RBAC: User {user_id} authorized to reject step")

            # Concurrent rejection protection: Re-check status before updating
            await self.session.refresh(step_run)

            if step_run.status not in ["pending", "running"]:
                self.logger.warning(
                    f"⚠️  CONCURRENT ACTION DETECTED:\n"
                    f"   Step {step_run.step_name} already {step_run.status}\n"
                    f"   Another user may have acted on this step"
                )
                return ServiceResult.error_result(
                    message=f"This step has already been {step_run.status}",
                    errors=["STEP_ALREADY_COMPLETED"],
                    metadata={
                        "step_id": step_run.step_id,
                        "current_status": step_run.status
                    }
                )

            self.logger.info(f"✅ Concurrent check passed: Step still {step_run.status}")

            # Send rejection signal to Temporal
            signal_sent = await self.send_approval_decision(
                workflow_run_id=workflow_run_id,
                step_run_id=step_run.id,
                user_id=user_id,
                decision="rejected",
                comment=reason
            )

            if not signal_sent:
                self.logger.warning(f"Failed to send rejection signal to Temporal for step {step_run.id}")

            # Update step status to completed with rejected action
            step_run.status = "completed"  # Use completed status (rejected is stored in action field)
            step_run.completed_at = datetime.now()
            step_run.actor_id = user_id
            step_run.action = "rejected"
            step_run.result = {"reason": reason} if reason else {}
            step_run.error_message = reason

            await self.session.flush()

            # Update workflow run status to failed
            workflow_run = await self._run_repo.get_by_id(workflow_run_id)
            if workflow_run:
                workflow_run.status = "failed"
                workflow_run.completed_at = datetime.now()
                await self.session.flush()

            # Update proposal status to rejected
            from core_platform.entities.finance.capex import CapExProposal
            stmt = select(CapExProposal).where(
                CapExProposal.workflow_run_id == workflow_run_id
            )
            prop_result = await self.session.execute(stmt)
            proposal = prop_result.scalar_one_or_none()
            if proposal:
                proposal.status = "rejected"
                proposal.rejection_reason = reason
                proposal.updated_by = user_id
                await self.session.flush()

            return ServiceResult.success_result(
                message=f"Step '{step_run.step_name}' rejected",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": str(step_run.id),
                    "step_name": step_run.step_name,
                    "rejected_by": str(user_id),
                    "rejected_at": datetime.now().isoformat(),
                    "rejection_reason": reason,
                    "workflow_status": "failed",
                    "proposal_status": "rejected"
                }
            )

        except Exception as e:
            self.logger.error(f"Error rejecting workflow step: {e}")
            return ServiceResult.error_result(
                message="Failed to reject workflow step",
                errors=[str(e)]
            )

    async def cancel_workflow_with_reason(
        self,
        run_id: UUID,
        reason: str,
        cancelled_by_user_id: UUID,
        cancelled_by_email: str
    ) -> Optional[WorkflowRun]:
        """
        Cancel a workflow run with proper reason tracking.

        Args:
            run_id: Workflow run ID to cancel
            reason: Cancellation reason
            cancelled_by_user_id: User ID who cancelled
            cancelled_by_email: Email of user who cancelled

        Returns:
            Updated workflow run or None if not found
        """
        # Get the workflow run
        workflow_run = await self.get_workflow_run_by_id(run_id)
        if not workflow_run:
            self.logger.warning(f"Workflow run {run_id} not found")
            return None

        # Verify run can be cancelled
        if workflow_run.status not in ["pending", "running", "paused"]:
            self.logger.warning(f"Cannot cancel workflow run {run_id} with status {workflow_run.status}")
            raise ValidationException(
                f"Cannot cancel run with status: {workflow_run.status}"
            )

        # Update status directly
        workflow_run.status = "cancelled"
        workflow_run.completed_at = datetime.now()
        await self.session.flush()

        # Add cancellation context
        updated_run = workflow_run
        if updated_run:
            if not updated_run.context:
                updated_run.context = {}
            updated_run.context["cancellation"] = {
                "cancelled_by": cancelled_by_email,
                "cancelled_at": datetime.now().isoformat(),
                "reason": reason
            }

            # Log workflow cancellation event
            log_workflow_event(
                event=LogEvent.WORKFLOW_CANCELLED,
                message=f"Workflow run {run_id} cancelled by {cancelled_by_email}: {reason}",
                workflow_run_id=run_id,
                user_id=str(cancelled_by_user_id),
                extra={
                    'cancellation_reason': reason,
                    'cancelled_by_email': cancelled_by_email,
                    'previous_status': workflow_run.status,
                    'new_status': 'cancelled'
                }
            )

            # Log audit trail for cancellation
            log_audit_trail(
                action="CANCEL",
                entity_type="WorkflowRun",
                entity_id=run_id,
                user_id=cancelled_by_user_id,
                changes={
                    "status": {"old": workflow_run.status, "new": "cancelled"},
                    "cancellation_reason": reason,
                    "cancelled_by": cancelled_by_email
                }
            )

            # Context update committed with service transaction

        return updated_run

    async def get_workflow_run_with_steps(
        self,
        run_id: UUID,
        account_id: UUID,
        include_steps: bool = True
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get workflow run with steps.
        Used by workflow execution router.
        """
        try:
            # Get the workflow run
            workflow_run = await self.get_workflow_run_by_id(run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=[f"No workflow run with ID {run_id}"],
                    metadata={"run_id": str(run_id)}
                )

            # Tenant isolation check
            if account_id and workflow_run.account_id != account_id:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["ACCESS_DENIED"],
                    metadata={"run_id": str(run_id)}
                )

            # Get steps conditionally
            steps = []
            if include_steps:
                steps = await self.get_steps_for_run(run_id)

            result_data = {
                'workflow_run': workflow_run,
                'steps': steps
            }

            return ServiceResult.success_result(
                message="Workflow run retrieved successfully",
                data=result_data,
                metadata={
                    "run_id": str(run_id),
                    "status": workflow_run.status,
                    "steps_count": len(steps)
                }
            )

        except Exception as e:
            self.logger.error(
                f"Failed to get workflow run: {e}",
                exc_info=True,
                extra={
                    'run_id': str(run_id),
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Failed to get workflow run",
                errors=[f"System error: {str(e)}"],
                metadata={"run_id": str(run_id), "error_type": type(e).__name__}
            )

    async def get_workflow_detail(
        self,
        run_id: UUID,
        account_id: UUID,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get workflow run detail with flattened, UI-friendly data.

        Args:
            run_id: The workflow run ID
            account_id: Account ID for tenant isolation
            current_user_id: Current user ID for permissions

        Returns:
            ServiceResult containing flattened workflow detail
        """
        try:
            from sqlalchemy import select
            from core_platform.entities.core.user import User
            from core_platform.entities.core.workspace import Workspace
            from core_platform.entities.core.department import Department
            from api_gateway.mappers.workflow.workflow_detail_mapper import WorkflowDetailMapper

            # Get the workflow run with steps
            workflow_run = await self.get_workflow_run_by_id(run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=[f"No workflow run with ID {run_id}"],
                    metadata={"run_id": str(run_id)}
                )

            # Tenant isolation check
            if workflow_run.account_id != account_id:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["ACCESS_DENIED"],
                    metadata={"run_id": str(run_id)}
                )

            # Get all steps for the workflow
            steps = await self.get_steps_for_run(run_id)

            # Collect all user IDs we need to resolve
            user_ids = set()

            # Add started_by user
            if workflow_run.started_by:
                user_ids.add(workflow_run.started_by)

            # Add submitter from context
            if workflow_run.context and workflow_run.context.get('submitter_id'):
                submitter_id = workflow_run.context.get('submitter_id')
                if isinstance(submitter_id, str):
                    try:
                        user_ids.add(UUID(submitter_id))
                    except:
                        pass
                elif isinstance(submitter_id, UUID):
                    user_ids.add(submitter_id)

            # Add users from steps
            for step in steps:
                # StepRun uses actor_id for the user who performed the action
                if hasattr(step, 'actor_id') and step.actor_id:
                    user_ids.add(step.actor_id)

                # Check context for assigned users
                if hasattr(step, 'context') and step.context:
                    assigned_to_list = step.context.get('assigned_to', [])
                    if isinstance(assigned_to_list, list):
                        for user_id in assigned_to_list:
                            if isinstance(user_id, str):
                                try:
                                    user_ids.add(UUID(user_id))
                                except:
                                    pass
                            elif isinstance(user_id, UUID):
                                user_ids.add(user_id)

                    # Also check for completed_by in context
                    if step.context.get('completed_by'):
                        completed_by = step.context.get('completed_by')
                        if isinstance(completed_by, str):
                            try:
                                user_ids.add(UUID(completed_by))
                            except:
                                pass
                        elif isinstance(completed_by, UUID):
                            user_ids.add(completed_by)

            # Batch fetch all users
            users_map = {}
            if user_ids:
                stmt = select(User).where(User.id.in_(list(user_ids)))
                result = await self.session.execute(stmt)
                users = result.scalars().all()

                for user in users:
                    users_map[str(user.id)] = {
                        'name': f"{user.first_name or ''} {user.last_name or ''}".strip() or "Unknown",
                        'email': user.email
                    }

            # Get workspace and department info
            workspace_info = {}
            if workflow_run.workspace_id:
                stmt = select(Workspace).where(Workspace.id == workflow_run.workspace_id)
                result = await self.session.execute(stmt)
                workspace = result.scalar_one_or_none()

                if workspace:
                    workspace_info['workspace_name'] = workspace.name

            # Get departments for the user who started the workflow
            department_ids = []
            department_names = []
            if workflow_run.started_by:
                # Try to get user's departments from UserDepartment relationship
                try:
                    from core_platform.entities.core.user_department import UserDepartment
                    stmt = select(UserDepartment, Department).join(
                        Department, UserDepartment.department_id == Department.id
                    ).where(
                        UserDepartment.user_id == workflow_run.started_by,
                        UserDepartment.is_active == True
                    )
                    result = await self.session.execute(stmt)
                    user_departments = result.all()

                    for user_dept, dept in user_departments:
                        department_ids.append(str(dept.id))
                        department_names.append(dept.name)
                except:
                    # If UserDepartment doesn't exist, try to get from context
                    if workflow_run.context and workflow_run.context.get('department_id'):
                        dept_id = workflow_run.context.get('department_id')
                        if isinstance(dept_id, str):
                            try:
                                dept_uuid = UUID(dept_id)
                                stmt = select(Department).where(Department.id == dept_uuid)
                                result = await self.session.execute(stmt)
                                department = result.scalar_one_or_none()
                                if department:
                                    department_ids.append(str(department.id))
                                    department_names.append(department.name)
                            except:
                                pass

            workspace_info['department_ids'] = department_ids
            workspace_info['department_names'] = department_names

            # Get workflow definition name from context or relationship
            workflow_name = 'Workflow'
            if workflow_run.context and isinstance(workflow_run.context, dict):
                # Try to get from context
                workflow_name = workflow_run.context.get('workflow_name', 'Workflow')
                if not workflow_name or workflow_name == 'Workflow':
                    # Try from definition snapshot in context
                    if workflow_run.context.get('definition'):
                        workflow_name = workflow_run.context['definition'].get('name', 'Workflow')

            # Convert workflow run to dictionary for mapper
            workflow_run_dict = {
                'id': str(workflow_run.id),
                'run_number': workflow_run.run_number if hasattr(workflow_run, 'run_number') else f"WF-{str(workflow_run.id)[:8]}",
                'workflow_definition_id': str(workflow_run.workflow_definition_id) if workflow_run.workflow_definition_id else None,
                'workflow_definition_name': workflow_name,
                'status': workflow_run.status,
                'entity_type': workflow_run.entity_type,
                'entity_id': str(workflow_run.entity_id) if workflow_run.entity_id else None,
                'started_by': str(workflow_run.started_by) if workflow_run.started_by else None,
                'workspace_id': str(workflow_run.workspace_id) if workflow_run.workspace_id else None,
                'account_id': str(workflow_run.account_id),
                'started_at': workflow_run.started_at,
                'completed_at': workflow_run.completed_at,
                'updated_at': workflow_run.updated_at if hasattr(workflow_run, 'updated_at') else workflow_run.started_at,
                'context': workflow_run.context or {},
                'steps': []
            }

            # Convert steps to dictionaries
            for step in steps:
                # Get assigned user from context or actor_id
                assigned_to = None
                if hasattr(step, 'context') and step.context:
                    assigned_to_list = step.context.get('assigned_to', [])
                    if assigned_to_list and isinstance(assigned_to_list, list):
                        assigned_to = str(assigned_to_list[0])

                # Get completed_by from context or use actor_id if step is completed
                completed_by = None
                if step.status == 'completed' and hasattr(step, 'actor_id') and step.actor_id:
                    completed_by = str(step.actor_id)
                elif hasattr(step, 'context') and step.context and step.context.get('completed_by'):
                    completed_by = str(step.context.get('completed_by'))

                step_dict = {
                    'id': str(step.id),
                    'step_id': step.step_id,
                    'step_name': step.step_name,
                    'step_type': step.step_type,
                    'status': step.status,
                    'assigned_to': assigned_to,
                    'completed_by': completed_by,
                    'started_at': step.started_at,
                    'completed_at': step.completed_at,
                    'error_message': step.error_message if hasattr(step, 'error_message') else None,
                    'retry_count': 0,  # StepRun doesn't have retry_count
                    'context': step.context if hasattr(step, 'context') and step.context else {}
                }
                workflow_run_dict['steps'].append(step_dict)

            # Use mapper to transform to flattened response
            workflow_detail = WorkflowDetailMapper.to_workflow_detail(
                workflow_run=workflow_run_dict,
                users_map=users_map,
                workspace_info=workspace_info,
                current_user_id=str(current_user_id) if current_user_id else None
            )

            # Convert Pydantic model to dict for response
            detail_dict = workflow_detail.model_dump()

            return ServiceResult.success_result(
                message="Workflow detail retrieved successfully",
                data=detail_dict,
                metadata={
                    "run_id": str(run_id),
                    "status": workflow_run.status,
                    "steps_count": len(steps)
                }
            )

        except Exception as e:
            self.logger.error(
                f"Failed to get workflow detail: {e}",
                exc_info=True,
                extra={
                    'run_id': str(run_id),
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Failed to get workflow detail",
                errors=[f"System error: {str(e)}"],
                metadata={"run_id": str(run_id), "error_type": type(e).__name__}
            )

    async def _validate_user_can_approve_step(
        self,
        user_id: UUID,
        step_run,
        workflow_run_id: UUID
    ) -> tuple[bool, Optional[str]]:
        """
        Comprehensive RBAC validation for approval/rejection.

        Checks:
        1. User is assigned to this step
        2. User has required business role
        3. User is in correct department (for HOD steps)
        4. Previous steps are completed

        Args:
            user_id: User attempting to approve/reject
            step_run: StepRun entity
            workflow_run_id: Workflow run ID

        Returns:
            Tuple of (can_approve: bool, error_message: Optional[str])
        """
        self.logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"🔒 RBAC VALIDATION\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"User: {user_id}\n"
            f"Step: {step_run.step_name}\n"
            f"Step Type: {step_run.step_type}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get step metadata
        metadata = step_run.context.get('metadata', {}) if step_run.context else {}
        business_role_code = metadata.get('business_role_code')
        department_id = metadata.get('department_id')
        assigned_users = metadata.get('approver_user_ids', [])

        self.logger.info(
            f"Step Requirements:\n"
            f"  Business Role: {business_role_code or 'None'}\n"
            f"  Department: {department_id or 'None'}\n"
            f"  Assigned Users: {len(assigned_users)} user(s)"
        )

        # Check 1: User Assignment
        if assigned_users and str(user_id) not in assigned_users:
            self.logger.warning(
                f"  ❌ Check 1 FAILED: User not assigned\n"
                f"     User ID: {user_id}\n"
                f"     Assigned: {assigned_users}"
            )
            return False, "You are not assigned to approve this step"

        self.logger.info(f"  ✅ Check 1 PASSED: User assignment")

        # Check 2: Business Role (if required)
        if business_role_code:
            has_role, role_error = await self._check_user_has_business_role(
                user_id=user_id,
                business_role_code=business_role_code,
                department_id=department_id if business_role_code == 'HOD' else None
            )

            if not has_role:
                self.logger.warning(
                    f"  ❌ Check 2 FAILED: Business role\n"
                    f"     Required: {business_role_code}\n"
                    f"     Department: {department_id}"
                )
                return False, role_error or f"You do not have the required business role: {business_role_code}"

            self.logger.info(f"  ✅ Check 2 PASSED: Business role '{business_role_code}'")
        else:
            self.logger.info(f"  ⏭️  Check 2 SKIPPED: No business role required")

        # Check 3: Previous Steps Completed
        if step_run.sequence > 1:
            from core_platform.entities.workflow import StepRun as StepRunEntity

            stmt = select(StepRunEntity).where(
                StepRunEntity.workflow_run_id == workflow_run_id,
                StepRunEntity.sequence < step_run.sequence
            )
            result = await self.session.execute(stmt)
            previous_steps = result.scalars().all()

            incomplete_steps = [s for s in previous_steps if s.status != 'completed']

            if incomplete_steps:
                self.logger.warning(
                    f"  ❌ Check 3 FAILED: Previous steps not completed\n"
                    f"     Incomplete: {[s.step_name for s in incomplete_steps]}"
                )
                return False, "Previous approval steps must be completed first"

            self.logger.info(f"  ✅ Check 3 PASSED: All previous steps completed")
        else:
            self.logger.info(f"  ⏭️  Check 3 SKIPPED: First step in workflow")

        self.logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ RBAC VALIDATION PASSED\n"
            f"═══════════════════════════════════════════════════════════"
        )

        return True, None

    async def _check_user_has_business_role(
        self,
        user_id: UUID,
        business_role_code: str,
        department_id: Optional[UUID] = None
    ) -> tuple[bool, Optional[str]]:
        """
        Check if user has the required business role.

        For department-specific roles (HOD), also validates department.

        Args:
            user_id: User ID to check
            business_role_code: Required role code (HOD, VP, EVP, etc.)
            department_id: Required department (for HOD role)

        Returns:
            Tuple of (has_role: bool, error_message: Optional[str])
        """
        from core_platform.repositories.core.user_business_role import UserBusinessRoleRepository
        from sqlalchemy import select, and_
        from core_platform.entities.core.user_business_role import UserBusinessRole
        from core_platform.entities.core.business_role import BusinessRole

        self.logger.info(
            f"    Checking business role:\n"
            f"      User: {user_id}\n"
            f"      Required Role: {business_role_code}\n"
            f"      Required Dept: {department_id or 'Any'}"
        )

        # Query user's business roles with join
        stmt = select(UserBusinessRole).join(
            BusinessRole,
            UserBusinessRole.business_role_id == BusinessRole.id
        ).where(
            and_(
                UserBusinessRole.user_id == user_id,
                BusinessRole.code == business_role_code,
                UserBusinessRole.is_active == True
            )
        )

        result = await self.session.execute(stmt)
        user_roles = result.scalars().all()

        if not user_roles:
            return False, f"User does not have business role: {business_role_code}"

        # For HOD, validate department
        if business_role_code == 'HOD' and department_id:
            # Check if any role assignment matches the department
            matching_roles = [
                r for r in user_roles
                if r.department_id == department_id
            ]

            if not matching_roles:
                user_depts = [str(r.department_id) for r in user_roles if r.department_id]
                return False, f"User is HOD of different department(s): {user_depts}. Required: {department_id}"

            self.logger.info(f"      ✓ User is HOD of required department")
        else:
            self.logger.info(f"      ✓ User has role {business_role_code}")

        return True, None

