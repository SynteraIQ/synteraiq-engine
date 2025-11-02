"""
Service layer for workflow orchestration.

Handles starting, pausing, resuming, and cancelling workflow runs
with proper definition resolution, snapshot creation, and Temporal integration.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.services.interfaces.service_protocols import ServiceResult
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
from flow.core.models import WorkflowDefinition as WorkflowModel
from flow.temporal.workflows import UniversalWorkflow

# Constants
DEFAULT_TIMEOUT_MINUTES = 10080  # 7 days
DEFAULT_TAT_HOURS = 48
DEFAULT_STEP_TIMEOUT_HOURS = 72
TEMPORAL_TASK_QUEUE = "workflow-execution-queue"


class WorkflowOrchestrationService:
    """Service for orchestrating workflow runs (start, pause, resume, cancel)."""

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
        return "WorkflowOrchestrationService"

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
            target_entity_type: Type of entity being processed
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
        workflow_run = await self._run_repo.get_by_id(run_id)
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
