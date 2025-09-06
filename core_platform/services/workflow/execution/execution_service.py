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
from flow.temporal.workflows.conductor_workflow import ConductorWorkflow

# Constants
DEFAULT_TIMEOUT_MINUTES = 10080  # 7 days
DEFAULT_TAT_HOURS = 48
DEFAULT_STEP_TIMEOUT_HOURS = 72
SLA_ALERT_THRESHOLD = 0.8
TEMPORAL_TASK_QUEUE = "workflow-execution-queue"
APPROVAL_AMOUNT_THRESHOLDS = [100000, 1000000, 10000000]  # 1 Lac, 10 Lacs, 1 Crore
DOP_THRESHOLDS = {
    'L1': 100000,   # 1 Lac
    'L2': 1000000,  # 10 Lacs  
    'L3': 10000000, # 1 Crore
    'Board': float('inf')
}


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
            try:
                from flow.temporal.client import get_temporal_client
                self._temporal_client = await get_temporal_client()
                self.logger.info("Temporal client initialized successfully")
            except Exception as e:
                self.logger.warning(f"Failed to initialize Temporal client: {e}")
                # Continue without Temporal - allows DB operations to work
    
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
        context: Dict[str, Any] = None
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
                        'slug': definition.slug,
                        'version': definition.version,
                        'status': definition.status
                    }
                )

            if not definition:
                self.service_logger.log_validation_error(
                    field="workflow_definition",
                    value=f"definition_id={definition_id}, slug={slug}, version={version}",
                    rule="definition_not_found",
                    entity_type="WorkflowDefinition"
                )
                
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
                self.service_logger.log_business_rule_violation(
                    rule="workflow_definition_must_be_published",
                    entity_type="WorkflowDefinition",
                    entity_id=definition.id,
                    context={"current_status": definition.status, "required_status": "published"}
                )
                
                return ServiceResult.error_result(
                    message=f"Workflow definition is not published",
                    errors=[f"Workflow definition status: {definition.status}"],
                    metadata={
                        "definition_id": str(definition.id),
                        "status": definition.status
                    }
                )

            # Apply dynamic tweaks based on context
            snapshot = await self._compute_dynamic_snapshot(
                definition=definition,
                context=context
            )

            # Create the workflow run with snapshot (using definition.id directly)
            workflow_run = await self._run_repo.create_run_with_snapshot(
                workflow_id=definition.id,
                definition_id=definition.id,
                definition_version=definition.version,
                definition_snapshot=snapshot,
                target_entity_type=target_entity_type,
                target_entity_id=target_entity_id,
                context=context,
                timeout_minutes=definition.sla_days * 24 * 60 if definition.sla_days else DEFAULT_TIMEOUT_MINUTES
            )

            # Seed initial step runs
            first_steps = await self._get_first_executable_steps(snapshot)
            await self._run_repo.seed_initial_step_runs(
                workflow_run_id=workflow_run.id,
                first_group_steps=first_steps
            )

            # Start Temporal workflow
            temporal_workflow_id = await self._start_temporal_workflow(
                workflow_run_id=workflow_run.id,
                workflow_definition=snapshot,
                context=context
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

    async def resubmit_workflow(
        self,
        original_run_id: UUID,
        revision_comment: str,
        updated_context: Dict[str, Any]
    ) -> Tuple[ str]:
        """
        Resubmit a workflow with updated context.

        Args:
            original_run_id: ID of the original run
            revision_comment: Comment explaining changes
            updated_context: Updated context data

        Returns:
            Tuple of (new WorkflowRun, temporal_workflow_id)

        Raises:
            ValueError: If original run not found
        """
        # Create resubmission
        new_run = await self._run_repo.create_resubmission(
            original_run_id=original_run_id,
            revision_comment=revision_comment,
            updated_context=updated_context
        )

        # Seed initial step runs
        first_steps = await self._get_first_executable_steps(new_run.definition_snapshot)
        await self._run_repo.seed_initial_step_runs(
            workflow_run_id=new_run.id,
            first_group_steps=first_steps
        )

        # Start Temporal workflow
        temporal_workflow_id = await self._start_temporal_workflow(
            workflow_run_id=new_run.id,
            workflow_definition=new_run.definition_snapshot,
            context=updated_context
        )

        # Transaction committed automatically by @transactional decorator

        return new_run, temporal_workflow_id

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
            definition = await self._definition_repo.get(definition_id)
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
        Compute dynamic snapshot with context-based tweaks.

        Args:
            definition: Base workflow definition
            context: Runtime context

        Returns:
            Modified workflow snapshot with dynamic adjustments
        """
        # Start with base schema
        snapshot = definition.schema_json.copy()

        # Add metadata
        snapshot['_metadata'] = {
            'definition_id': str(definition.id),
            'definition_version': definition.version,
            'snapshot_created_at': datetime.utcnow().isoformat(),
            'account_id': str(definition.account_id),
            'workspace_id': str(definition.workspace_id) if definition.workspace_id else None
        }

        # Apply CapEx-specific dynamic rules
        if context:
            amount = context.get('amount', 0)
            department = context.get('department')
            currency = context.get('currency', 'USD')

            # Dynamic threshold adjustments
            if definition.approval_matrix:
                snapshot['_dynamic'] = {
                    'approval_matrix': self._apply_approval_matrix(
                        matrix=definition.approval_matrix,
                        amount=amount,
                        department=department,
                        currency=currency
                    )
                }

            # Add DoP requirements
            if definition.requires_dop:
                snapshot['_dynamic'] = snapshot.get('_dynamic', {})
                snapshot['_dynamic']['requires_dop'] = definition.requires_dop
                snapshot['_dynamic']['dop_threshold'] = self._get_dop_threshold(
                    dop_level=definition.requires_dop,
                    amount=amount
                )

            # Add SLA/TAT info
            if definition.sla_days or definition.tat_hours:
                snapshot['_sla'] = {
                    'sla_days': definition.sla_days,
                    'tat_hours': definition.tat_hours,
                    'alert_threshold_hours': (definition.tat_hours or DEFAULT_TAT_HOURS) * SLA_ALERT_THRESHOLD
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
        context: Dict[str, Any]
    ) -> str:
        """
        Start Temporal workflow execution.

        Args:
            workflow_run_id: ID of the workflow run
            workflow_definition: Complete workflow definition snapshot
            context: Runtime context

        Returns:
            Temporal workflow ID
        """
        temporal_workflow_id = f"workflow-run-{workflow_run_id}"

        if self.temporal_client:
            # Start actual Temporal workflow
            handle = await self.temporal_client.start_workflow(
                ConductorWorkflow.run,
                args=[
                    workflow_definition,  # Complete definition snapshot
                    {
                        **context,
                        'workflow_run_id': str(workflow_run_id)
                    }
                ],
                id=temporal_workflow_id,
                task_queue=TEMPORAL_TASK_QUEUE
            )
            return handle.id
        else:
            # For testing without Temporal
            return temporal_workflow_id

    def _apply_approval_matrix(
        self,
        matrix: Dict[str, Any],
        amount: float,
        department: str,
        currency: str
    ) -> Dict[str, Any]:
        """Apply approval matrix rules based on context."""
        applied_matrix = matrix.copy()

        # Dynamic rules based on amount thresholds (amounts are in Lacs)
        if amount > APPROVAL_AMOUNT_THRESHOLDS[2]:  # > 100 Lacs (1 Crore)
            applied_matrix['required_levels'] = ['L1', 'L2', 'L3', 'Board']
        elif amount > APPROVAL_AMOUNT_THRESHOLDS[1]:  # > 10 Lacs
            applied_matrix['required_levels'] = ['L1', 'L2', 'L3']
        elif amount > APPROVAL_AMOUNT_THRESHOLDS[0]:  # > 1 Lac
            applied_matrix['required_levels'] = ['L1', 'L2']
        else:
            applied_matrix['required_levels'] = ['L1']

        # Department-specific rules (amounts are in Lacs)
        if department in ['IT', 'Technology']:
            applied_matrix['cto_approval_required'] = amount > (APPROVAL_AMOUNT_THRESHOLDS[1] / 2)  # > 5 Lacs

        # Currency adjustments
        if currency != 'USD':
            applied_matrix['forex_review_required'] = True

        return applied_matrix

    def _get_dop_threshold(self, dop_level: str, amount: float) -> float:
        """Get Delegation of Power threshold for a level."""
        return DOP_THRESHOLDS.get(dop_level, 0)
    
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
    
    async def send_workflow_pause(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> bool:
        """
        Send pause signal to Temporal workflow.
        
        Args:
            workflow_run_id: The workflow run ID
            user_id: User who is pausing the workflow
            reason: Optional reason for pausing
            
        Returns:
            True if signal sent successfully, False otherwise
        """
        # Validate workflow exists
        workflow_run = await self._run_repo.get_by_id(workflow_run_id)
        if not workflow_run:
            self.logger.warning(f"Workflow run {workflow_run_id} not found")
            return False
        
        self.logger.info(
            f"Sending pause signal for workflow {workflow_run_id}",
            extra={
                'workflow_id': str(workflow_run_id),
                'user_id': str(user_id),
                'reason': reason,
                'workflow_status': workflow_run.status
            }
        )
        
        # Ensure Temporal client is initialized
        await self._ensure_temporal_client()
        
        # Send pause signal to Temporal workflow
        if self._temporal_client:
            try:
                handle = self._temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await handle.signal("pause", {
                    "user_id": str(user_id),
                    "reason": reason,
                    "timestamp": datetime.utcnow().isoformat()
                })
                
                self.logger.info(
                    f"Successfully sent pause signal to Temporal workflow {workflow_run_id}"
                )
                return True
                
            except Exception as e:
                # Log but don't fail - workflow might not be in Temporal
                self.logger.warning(
                    f"Failed to send pause signal to Temporal: {e}",
                    extra={
                        'workflow_run_id': str(workflow_run_id),
                        'user_id': str(user_id),
                        'error': str(e)
                    }
                )
                return False
        else:
            self.logger.debug(
                "Temporal client not configured - pause signal not sent to workflow engine"
            )
            return False
    
    async def send_workflow_resume(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> bool:
        """
        Send resume signal to Temporal workflow.
        
        Args:
            workflow_run_id: The workflow run ID
            user_id: User who is resuming the workflow
            reason: Optional reason for resuming
            
        Returns:
            True if signal sent successfully, False otherwise
        """
        # Validate workflow exists
        workflow_run = await self._run_repo.get_by_id(workflow_run_id)
        if not workflow_run:
            self.logger.warning(f"Workflow run {workflow_run_id} not found")
            return False
        
        self.logger.info(
            f"Sending resume signal for workflow {workflow_run_id}",
            extra={
                'workflow_id': str(workflow_run_id),
                'user_id': str(user_id),
                'reason': reason,
                'workflow_status': workflow_run.status
            }
        )
        
        # Ensure Temporal client is initialized
        await self._ensure_temporal_client()
        
        # Send resume signal to Temporal workflow
        if self._temporal_client:
            try:
                handle = self._temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await handle.signal("resume", {
                    "user_id": str(user_id),
                    "reason": reason,
                    "timestamp": datetime.utcnow().isoformat()
                })
                
                self.logger.info(
                    f"Successfully sent resume signal to Temporal workflow {workflow_run_id}"
                )
                return True
                
            except Exception as e:
                # Log but don't fail - workflow might not be in Temporal
                self.logger.warning(
                    f"Failed to send resume signal to Temporal: {e}",
                    extra={
                        'workflow_run_id': str(workflow_run_id),
                        'user_id': str(user_id),
                        'error': str(e)
                    }
                )
                return False
        else:
            self.logger.debug(
                "Temporal client not configured - resume signal not sent to workflow engine"
            )
            return False
    
    async def get_workflow_run_by_id(self, run_id: UUID) -> Optional[WorkflowRun]:
        """
        Get a workflow run by ID.
        
        Args:
            run_id: The workflow run ID
            
        Returns:
            WorkflowRun or None if not found
        """
        return await self._run_repo.get_by_id(run_id)
    
    async def get_workflow_run(self, run_id: UUID) -> Optional[WorkflowRun]:
        """
        Get a workflow run by ID (alias for compatibility).
        
        Args:
            run_id: The workflow run ID
            
        Returns:
            WorkflowRun or None if not found
        """
        return await self._run_repo.get(run_id)
    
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
    
    async def get_enhanced_workflow_run(
        self, 
        run_id: UUID, 
        account_id: Optional[UUID] = None,
        include_steps: bool = True
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get enhanced workflow run with user details and calculated fields.
        
        Args:
            run_id: The workflow run ID
            account_id: Optional account ID for tenant isolation
            include_steps: Whether to include step details (default True)
            
        Returns:
            ServiceResult containing enhanced workflow run data
        """
        try:
            from sqlalchemy import select
            from core_platform.entities.core.user import User
            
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
            enhanced_steps = []
            if include_steps:
                steps = await self.get_steps_for_run(run_id)
                # Enhance steps with assignee details and due dates
                enhanced_steps = await self._enhance_steps(steps)
            
            # Enhance context with user information
            enhanced_context = workflow_run.context.copy() if workflow_run.context else {}
            
            # Get submitter details
            if enhanced_context.get('submitter_id'):
                try:
                    submitter_id = enhanced_context.get('submitter_id')
                    # Handle both string and UUID types
                    if isinstance(submitter_id, str):
                        submitter_id = UUID(submitter_id)
                    
                    stmt = select(User).where(User.id == submitter_id)
                    result = await self.session.execute(stmt)
                    submitter = result.scalar_one_or_none()
                    
                    if submitter:
                        enhanced_context['submitter_name'] = f"{submitter.first_name or ''} {submitter.last_name or ''}".strip() or "Unknown"
                        enhanced_context['submitter_email'] = submitter.email
                except Exception as e:
                    # If we can't get user details, just continue without them
                    pass
            
            # Calculate SLA and progress
            workflow_progress = self._calculate_workflow_progress(workflow_run, steps)
            
            result_data = {
                'workflow_run': workflow_run,
                'enhanced_context': enhanced_context,
                'steps': enhanced_steps,
                'workflow_progress': workflow_progress
            }
            
            return ServiceResult.success_result(
                message="Enhanced workflow run retrieved successfully",
                data=result_data,
                metadata={
                    "run_id": str(run_id),
                    "status": workflow_run.status,
                    "steps_count": len(steps),
                    "progress_percentage": workflow_progress.get('progress_percentage', 0)
                }
            )
            
        except Exception as e:
            self.logger.error(
                f"Failed to get enhanced workflow run: {e}",
                exc_info=True,
                extra={
                    'run_id': str(run_id),
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Failed to get enhanced workflow run",
                errors=[f"System error: {str(e)}"],
                metadata={"run_id": str(run_id), "error_type": type(e).__name__}
            )
    
    def _calculate_workflow_progress(self, workflow_run: WorkflowRun, steps: List[Any]) -> Dict[str, Any]:
        """Calculate workflow progress metrics."""
        from datetime import datetime, timezone, timedelta
        
        total_steps = len(steps) if steps else 0
        completed_steps = sum(1 for s in steps if s.status == 'completed') if steps else 0
        
        # Calculate estimated completion
        avg_step_duration = timedelta(hours=48)  # Default 48 hours per step
        remaining_steps = total_steps - completed_steps
        estimated_completion = None
        
        if workflow_run.started_at and remaining_steps > 0:
            now = datetime.now(timezone.utc)
            estimated_completion = now + (avg_step_duration * remaining_steps)
        
        return {
            'total_steps': total_steps,
            'completed_steps': completed_steps,
            'progress_percentage': int((completed_steps / total_steps * 100) if total_steps > 0 else 0),
            'approval_progress': f"{completed_steps} of {total_steps}",
            'estimated_completion_date': estimated_completion.isoformat() if estimated_completion else None,
            'is_on_track': True,  # TODO: Calculate based on SLA
            'is_escalated': False  # TODO: Check escalation status
        }
    
    async def _enhance_steps(self, steps: List[Any]) -> List[Any]:
        """Enhance steps with user details and calculated fields."""
        from datetime import datetime, timezone, timedelta
        
        enhanced_steps = []
        
        for step in steps:
            # Calculate due date based on timeout
            due_date = None
            if step.status in ['pending', 'running'] and hasattr(step, 'context') and step.context:
                timeout_hours = step.context.get('step_config', {}).get('timeout_hours', DEFAULT_STEP_TIMEOUT_HOURS)
                if step.created_at:
                    due_date = step.created_at + timedelta(hours=timeout_hours)
            
            # Get eligible approvers based on role
            eligible_approvers = []
            if hasattr(step, 'context') and step.context:
                required_role = step.context.get('step_config', {}).get('role')
                if required_role:
                    # For now, just include the role name in the context
                    # TODO: Implement proper role-based user lookup
                    # This would require joining UserRole with Role table to match by role name
                    eligible_approvers = []  # Will be populated later when role system is ready
            
            # Add enhanced data to step context
            if not hasattr(step, 'context') or not step.context:
                step.context = {}
            
            step.context.update({
                'due_date': due_date.isoformat() if due_date else None,
                'eligible_approvers': eligible_approvers,
                'sla_status': self._calculate_sla_status(step, due_date)
            })
            
            enhanced_steps.append(step)
        
        return enhanced_steps
    
    def _calculate_sla_status(self, step: Any, due_date: datetime) -> str:
        """Calculate SLA status for a step."""
        from datetime import datetime, timezone
        
        if step.status == 'completed':
            return 'completed'
        
        if not due_date:
            return 'unknown'
        
        now = datetime.now(timezone.utc)
        if now > due_date:
            return 'overdue'
        elif (due_date - now).total_seconds() < 86400:  # Less than 24 hours
            return 'at_risk'
        else:
            return 'on_track'
    
    async def list_runs_by_entity(
        self,
        target_entity_type: str,
        target_entity_id: UUID,
        skip: int = 0,
        limit: int = 10
    ) -> Tuple[List[WorkflowRun], int]:
        """
        List workflow runs by target entity.
        
        Args:
            target_entity_type: Type[Any]of the target entity
            target_entity_id: ID of the target entity
            skip: Number of items to skip
            limit: Maximum number of items to return
            
        Returns:
            Tuple of (runs, total_count)
        """
        return await self._run_repo.list_runs_by_target(
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
            skip=skip,
            limit=limit
        )
    
    async def list_runs_by_workflow(
        self,
        workflow_id: UUID,
        skip: int = 0,
        limit: int = 10
    ) -> Tuple[List[WorkflowRun], int]:
        """
        List workflow runs by workflow ID.
        
        Args:
            workflow_id: The workflow ID
            skip: Number of items to skip
            limit: Maximum number of items to return
            
        Returns:
            Tuple of (runs, total_count)
        """
        return await self._run_repo.list_runs_by_workflow(
            workflow_id=workflow_id,
            skip=skip,
            limit=limit
        )
    
    async def list_runs_by_status(
        self,
        status: str,
        skip: int = 0,
        limit: int = 10
    ) -> Tuple[List[WorkflowRun], int]:
        """
        List workflow runs by status.
        
        Args:
            status: The workflow run status
            skip: Number of items to skip
            limit: Maximum number of items to return
            
        Returns:
            Tuple of (runs, total_count)
        """
        return await self._run_repo.list_runs_by_status(
            status=status,
            skip=skip,
            limit=limit
        )
    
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
            from core_platform.entities.workflow import StepRun
            stmt = select(StepRun).where(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.status.in_(["pending", "running"])
            ).order_by(StepRun.created_at)
            
            result = await self.session.execute(stmt)
            current_step = result.first()
            
            if not current_step:
                return ServiceResult.error_result(
                    message="No pending approval step found",
                    errors=["NO_PENDING_STEP"]
                )
            
            step_run = current_step[0]
            self.logger.info(f"Found pending step: {step_run.id} - {step_run.step_name}")
            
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
            
            # Check if there are more steps
            stmt = select(StepRun).where(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.status == "pending"
            ).order_by(StepRun.created_at)
            
            result = await self.session.execute(stmt)
            next_steps = result.all()
            
            workflow_complete = len(next_steps) == 0
            next_step_name = None
            
            if not workflow_complete and next_steps:
                # Mark the next step as running (not in_progress - that's not a valid status)
                next_step = next_steps[0][0]
                next_step.status = "running"
                next_step.started_at = datetime.now()
                next_step_name = next_step.step_name
                await self.session.flush()
            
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
            from core_platform.entities.workflow import StepRun
            stmt = select(StepRun).where(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.status.in_(["pending", "running"])
            ).order_by(StepRun.created_at)
            
            result = await self.session.execute(stmt)
            current_step = result.first()
            
            if not current_step:
                return ServiceResult.error_result(
                    message="No pending approval step found",
                    errors=["NO_PENDING_STEP"]
                )
            
            step_run = current_step[0]
            self.logger.info(f"Found pending step to reject: {step_run.id} - {step_run.step_name}")
            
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
    
    async def list_all_runs(
        self,
        skip: int = 0,
        limit: int = 10
    ) -> Tuple[List[WorkflowRun], int]:
        """
        List all workflow runs.
        
        Args:
            skip: Number of items to skip
            limit: Maximum number of items to return
            
        Returns:
            Tuple of (runs, total_count)
        """
        return await self._run_repo.list_all(
            skip=skip,
            limit=limit
        )
    
    async def update_run_status(
        self,
        run_id: UUID,
        status: str,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None
    ) -> bool:
        """
        Update the status of a workflow run.
        
        Args:
            run_id: The workflow run ID
            status: New status
            result: Optional result data
            error: Optional error message
            
        Returns:
            True if updated successfully
        """
        return await self._run_repo.update_run_status(
            run_id=run_id,
            status=status,
            result=result,
            error=error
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
        workflow_run = await self.get_workflow_run(run_id)
        if not workflow_run:
            self.service_logger.log_validation_error(
                field="workflow_run_id",
                value=str(run_id),
                rule="workflow_run_exists",
                entity_type="WorkflowRun"
            )
            return None
        
        # Verify run can be cancelled
        if workflow_run.status not in ["pending", "running", "paused"]:
            self.service_logger.log_business_rule_violation(
                rule="workflow_must_be_active_to_cancel",
                entity_type="WorkflowRun",
                entity_id=run_id,
                context={
                    "current_status": workflow_run.status,
                    "allowed_statuses": ["pending", "running", "paused"]
                }
            )
            raise ValidationException(
                f"Cannot cancel run with status: {workflow_run.status}"
            )
        
        # Update status with cancellation info
        await self.update_run_status(
            run_id=run_id,
            status="cancelled",
            error=f"Cancelled by {cancelled_by_email}: {reason}"
        )
        
        # Get updated run and add cancellation context
        updated_run = await self.get_workflow_run(run_id)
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
    
    # ========================================
    # Batch Operations for Performance
    # ========================================
    
    async def get_workflow_runs_batch(
        self,
        entity_ids: List[UUID],
        entity_type: str
    ) -> Dict[UUID, WorkflowRun]:
        """
        Get workflow runs for multiple entities in a single query.
        
        Args:
            entity_ids: List of entity IDs to fetch workflow runs for
            entity_type: Type of entity (e.g., 'capex_proposal', 'purchase_order')
            
        Returns:
            Dict mapping entity_id to WorkflowRun
        """
        if not entity_ids:
            return {}
        
        try:
            # Use repository pattern
            runs = await self._run_repo.get_runs_by_entity_ids(
                entity_ids=entity_ids,
                entity_type=entity_type
            )
            
            # Map by entity_id
            runs_map = {}
            for run in runs:
                runs_map[run.entity_id] = run
            
            return runs_map
            
        except Exception as e:
            self.logger.warning(f"Error getting workflow runs batch: {e}")
            return {}
    
    async def process_workflow_data_batch(
        self,
        workflow_runs: Dict[UUID, WorkflowRun]
    ) -> Dict[UUID, Dict[str, Any]]:
        """
        Process workflow data for multiple runs efficiently.
        
        Args:
            workflow_runs: Dict mapping entity_id to WorkflowRun
            
        Returns:
            Dict mapping entity_id to processed workflow data
        """
        results = {}
        
        for entity_id, workflow_run in workflow_runs.items():
            results[entity_id] = await self.process_single_workflow_data(workflow_run)
        
        return results
    
    async def process_single_workflow_data(
        self,
        workflow_run: Optional[WorkflowRun]
    ) -> Dict[str, Any]:
        """
        Process workflow metrics data.
        
        Args:
            workflow_run: The workflow run to process
            
        Returns:
            Dict containing progress metrics
        """
        if not workflow_run:
            return {
                'progress': None,
                'current_step': None,
                'workflow_status': None
            }
        
        result = {}
        
        # Process workflow progress
        if workflow_run.steps:
            total_steps = len(workflow_run.steps)
            completed_steps = 0
            current_step = None
            
            for step in workflow_run.steps:
                if step.status == 'completed':
                    completed_steps += 1
                elif step.status in ['running', 'pending'] and not current_step:
                    # Found the current active step
                    current_step = step
            
            # Calculate progress
            progress_percentage = int((completed_steps / total_steps) * 100) if total_steps > 0 else 0
            
            result['progress'] = {
                'total_steps': total_steps,
                'completed_steps': completed_steps,
                'percentage': progress_percentage
            }
            result['current_step'] = current_step.step_name if current_step else None
            result['workflow_status'] = workflow_run.status
        else:
            result['progress'] = None
            result['current_step'] = None
            result['workflow_status'] = workflow_run.status
        
        return result
    
    async def get_workflow_run_with_steps(
        self,
        run_id: UUID,
        account_id: UUID,
        include_steps: bool = True
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Alias for get_enhanced_workflow_run with required account_id parameter.
        Used by workflow execution router.
        """
        return await self.get_enhanced_workflow_run(
            run_id=run_id,
            account_id=account_id,
            include_steps=include_steps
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
    
