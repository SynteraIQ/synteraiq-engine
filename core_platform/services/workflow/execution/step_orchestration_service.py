"""
Workflow Step Orchestration Service (Temporal signals for CapEx)

Orchestrates workflow step actions (RBAC + Temporal signal sending).
Temporal is only used for CapEx proposal workflows; other entity types are rejected.

Does NOT update database — leaves that to Temporal activities for CapEx.

ARCHITECTURE:
- Validates user permissions (RBAC)
- Checks step context (workflow, step state)
- Sends signal to Temporal (CapEx only)
- Returns enriched response for UI

DATABASE UPDATES:
- None for this path; Temporal activities apply changes for CapEx
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.service import RPCError

from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.constants import StepStatusEnum
from core_platform.repositories.workflow import WorkflowRunRepository, StepRunRepository
from core_platform.exceptions import BusinessException
from core_platform.exceptions.workflow_exceptions import TemporalErrorCodes
from core_platform.utils.logging import get_logger
from core_platform.services.workflow.entity_config_registry import entity_type_uses_temporal_workflow

logger = get_logger(__name__)


class WorkflowStepOrchestrationService:
    """
    Orchestration for workflow step actions that use Temporal (CapEx proposals only).

    Responsibilities:
    1. RBAC validation (can user act on this step?)
    2. State validation (is step actionable?)
    3. Signal sending to Temporal (CapEx entity types only)
    4. Response enrichment (for UI)

    NOT responsible for:
    - Database updates (handled by Temporal activities)
    - Workflow state transitions (handled by Temporal)
    - Entity status updates (handled by activities)
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.workflow_run_repo = WorkflowRunRepository(session)
        self.step_run_repo = StepRunRepository(session)

        # Lazy-load Temporal client
        self._temporal_client = None

    def _temporal_capex_only_guard(self, workflow_run) -> Optional[ServiceResult]:
        """Reject step actions when the run is not a CapEx proposal (Temporal not used)."""
        et = getattr(workflow_run, "entity_type", None) or ""
        if entity_type_uses_temporal_workflow(et):
            return None
        logger.warning(
            "Step orchestration requested for non-CapEx entity_type=%s — Temporal is CapEx-only",
            et,
        )
        return ServiceResult.error_result(
            message="Temporal workflow actions are only supported for CapEx proposal workflows",
            errors=["TEMPORAL_CAPEX_ONLY"],
            metadata={"entity_type": et},
        )

    async def _ensure_temporal_client(self):
        """Lazy-load Temporal client."""
        if not self._temporal_client:
            from flow.temporal.client import get_temporal_client
            self._temporal_client = await get_temporal_client()
            logger.info("Temporal client initialized")

    def _handle_temporal_error(self, error: Exception, action: str, workflow_id: str) -> ServiceResult:
        """
        Convert Temporal errors to user-friendly ServiceResult errors.

        TODO - TECH DEBT: Enhance error tracking and correlation
        --------------------------------------------------------
        Current limitation: We only log errors locally without correlating them
        with Temporal's workflow history events.

        Future improvement:
        1. Query Temporal workflow history to get full context
        2. Correlate our error logs with Temporal event timeline
        3. Create unified error view combining:
           - Application logs (this error)
           - Temporal workflow history
           - Database state at time of error
        4. Store error context in dedicated error_log table for analysis
        5. Build error dashboard showing correlation across all sources

        This will enable:
        - Better debugging (see full timeline)
        - Pattern detection (common error paths)
        - Root cause analysis (what led to error)
        - Metrics/alerting on error patterns

        Related: See Temporal workflow history API for event correlation
        --------------------------------------------------------

        Args:
            error: The exception raised by Temporal
            action: The action being performed (e.g., "approval", "rejection")
            workflow_id: The Temporal workflow ID

        Returns:
            ServiceResult with user-friendly error message
        """
        error_str = str(error)

        # Check for workflow completion errors (most common case)
        # RPCError with "workflow execution already completed" message
        if "workflow execution already completed" in error_str:
            logger.error(
                f"❌ Workflow already completed\n"
                f"   Workflow ID: {workflow_id}\n"
                f"   Action: {action}\n"
                f"   Reason: This workflow has already finished (completed, failed, or cancelled).\n"
                f"   The step may have been already processed or the workflow was terminated.\n"
                f"   Check Temporal UI for workflow history: http://localhost:8233"
            )
            return ServiceResult.error_result(
                message=f"Cannot {action}: Workflow has already completed",
                errors=[TemporalErrorCodes.WORKFLOW_ALREADY_COMPLETED],
                metadata={
                    "workflow_id": workflow_id,
                    "action": action,
                    "reason": "The workflow has finished execution and can no longer receive signals",
                    "troubleshooting": "Check workflow status in Temporal UI or create a new workflow instance"
                }
            )

        # Check for other RPC communication errors
        elif isinstance(error, RPCError):
            rpc_code = getattr(error, 'status', 'UNKNOWN')
            logger.error(
                f"❌ Temporal RPC error\n"
                f"   Workflow ID: {workflow_id}\n"
                f"   Action: {action}\n"
                f"   RPC Code: {rpc_code}\n"
                f"   Error: {error_str}"
            )
            return ServiceResult.error_result(
                message=f"Communication error with workflow engine during {action}",
                errors=[TemporalErrorCodes.TEMPORAL_RPC_ERROR],
                metadata={
                    "workflow_id": workflow_id,
                    "action": action,
                    "rpc_code": str(rpc_code),
                    "error": error_str
                }
            )

        else:
            # Generic error
            logger.error(
                f"❌ Unexpected error sending signal\n"
                f"   Workflow ID: {workflow_id}\n"
                f"   Action: {action}\n"
                f"   Error: {error_str}",
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to send {action} signal to workflow",
                errors=["SIGNAL_FAILED"],
                metadata={
                    "workflow_id": workflow_id,
                    "action": action,
                    "error": error_str
                }
            )

    async def approve_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        comment: Optional[str] = None,
        project_selections: Optional[List[Dict[str, Any]]] = None,
        approved_amount: Optional[float] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve a specific workflow step (GENERIC - works for all entities).

        This method:
        1. Validates step exists and belongs to workflow
        2. Validates RBAC (can user approve this step?)
        3. Validates state (is step approvable?)
        4. Sends signal to Temporal
        5. Returns enriched response (for UI)

        Does NOT update database - that's done by Temporal activities!

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to approve (explicit!)
            user_id: User making the approval
            comment: Optional approval comment
            project_selections: Optional project selections for cross-utilization approvals
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with approval details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"🎯 WORKFLOW STEP ORCHESTRATION - APPROVE\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: APPROVE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # 1. Get workflow run
            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=[TemporalErrorCodes.WORKFLOW_NOT_FOUND]
                )

            if workflow_run.is_complete:
                return ServiceResult.error_result(
                    message="Workflow has already terminated (rejected, completed, or failed). No further actions are allowed.",
                    errors=[TemporalErrorCodes.WORKFLOW_ALREADY_COMPLETED]
                )

            guard = self._temporal_capex_only_guard(workflow_run)
            if guard is not None:
                return guard

            # 2. Get all steps for this workflow
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # 3. Find the specific step to approve (by step run UUID)
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            # 4. RBAC validation
            can_approve, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_approve:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to approve this step",
                    errors=["UNAUTHORIZED_APPROVAL"]
                )

            logger.info(f"✅ RBAC passed")

            # 5. State validation
            if target_step.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"Step is not approvable (status: {target_step.status})",
                    errors=["STEP_NOT_APPROVABLE"],
                    metadata={"current_status": target_step.status}
                )

            logger.info(f"✅ State validation passed")

            # 6. Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID (not the database workflow_run_id!)
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                logger.error(f"❌ No temporal_workflow_id found for workflow_run {workflow_run_id}")
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=[TemporalErrorCodes.TEMPORAL_ID_MISSING]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_definition_id,  # Step definition ID for Temporal (e.g., "approval_level_1")
                "decision": "approved",
                "user_id": str(user_id),
                "comment": comment,
                "timestamp": datetime.utcnow().isoformat()
            }

            # Add project_selections if provided (for cross-utilization approvals)
            if project_selections:
                signal_data["project_selections"] = project_selections
                logger.info(f"💰 Including {len(project_selections)} project selections in approval signal")

            # Add approved_amount if provided (final approver only - if differs from requested, triggers linked workflow)
            if approved_amount is not None:
                signal_data["approved_amount"] = approved_amount
                logger.info(f"💰 Approved amount: {approved_amount} (final approver override)")

            try:
                # Use the temporal_workflow_id from database (already retrieved above)
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                return self._handle_temporal_error(e, "approval", temporal_workflow_id)

            # 7. Build enriched response
            next_steps = [s for s in all_steps if s.sequence > target_step.sequence]
            next_step_name = next_steps[0].step_name if next_steps else None

            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"✅ APPROVAL ORCHESTRATION COMPLETE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            return ServiceResult.success_result(
                message=f"Approval signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "approved_by": str(user_id),
                    "comment": comment,
                    "next_step": next_step_name,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in approval orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate approval",
                errors=[str(e)]
            )

    async def reject_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        reason: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Reject a specific workflow step (GENERIC - works for all entities).

        Similar to approve_step but sends 'rejected' decision.

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to reject (explicit!)
            user_id: User making the rejection
            reason: Rejection reason (recommended)
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with rejection details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"🚫 WORKFLOW STEP ORCHESTRATION - REJECT\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: REJECT\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # 1. Get workflow run
            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=[TemporalErrorCodes.WORKFLOW_NOT_FOUND]
                )

            if workflow_run.is_complete:
                return ServiceResult.error_result(
                    message="Workflow has already terminated (rejected, completed, or failed). No further actions are allowed.",
                    errors=[TemporalErrorCodes.WORKFLOW_ALREADY_COMPLETED]
                )

            guard = self._temporal_capex_only_guard(workflow_run)
            if guard is not None:
                return guard

            # 2. Get all steps for this workflow
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # 3. Find the specific step to reject (by step run UUID)
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            # 4. RBAC validation (same as approve)
            can_reject, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_reject:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to reject this step",
                    errors=["UNAUTHORIZED_REJECTION"]
                )

            logger.info(f"✅ RBAC passed")

            # 5. State validation
            allowed_statuses = ["pending", "running", "waiting", "on_hold"]
            if target_step.status not in allowed_statuses:
                return ServiceResult.error_result(
                    message=f"Step is not rejectable (status: {target_step.status})",
                    errors=["STEP_NOT_REJECTABLE"],
                    metadata={"current_status": target_step.status}
                )

            logger.info(f"✅ State validation passed")

            # 6. Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=[TemporalErrorCodes.TEMPORAL_ID_MISSING]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_definition_id,  # Step definition ID for Temporal (e.g., "approval_level_1")
                "decision": "rejected",
                "user_id": str(user_id),
                "comment": reason,
                "timestamp": datetime.utcnow().isoformat()
            }

            try:
                # Use the temporal_workflow_id from database (already retrieved above)
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                return self._handle_temporal_error(e, "rejection", temporal_workflow_id)

            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"✅ REJECTION ORCHESTRATION COMPLETE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            return ServiceResult.success_result(
                message=f"Rejection signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "rejected_by": str(user_id),
                    "rejection_reason": reason,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in rejection orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate rejection",
                errors=[str(e)]
            )

    async def hold_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        reason: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Put a workflow step on hold (GENERIC - works for all entities).

        Similar to approve_step but sends 'hold' decision.

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to hold (explicit!)
            user_id: User putting on hold
            reason: Hold reason (recommended)
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with hold details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"⏸️  WORKFLOW STEP ORCHESTRATION - HOLD\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: HOLD\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # Same validation logic as approve/reject
            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=[TemporalErrorCodes.WORKFLOW_NOT_FOUND]
                )

            if workflow_run.is_complete:
                return ServiceResult.error_result(
                    message="Workflow has already terminated (rejected, completed, or failed). No further actions are allowed.",
                    errors=[TemporalErrorCodes.WORKFLOW_ALREADY_COMPLETED]
                )

            guard = self._temporal_capex_only_guard(workflow_run)
            if guard is not None:
                return guard

            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # Find step by step run UUID
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            can_hold, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_hold:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to hold this step",
                    errors=["UNAUTHORIZED_HOLD"]
                )

            if target_step.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"Step cannot be held (status: {target_step.status})",
                    errors=["STEP_NOT_HOLDABLE"],
                    metadata={"current_status": target_step.status}
                )

            # Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=[TemporalErrorCodes.TEMPORAL_ID_MISSING]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_definition_id,  # Step definition ID for Temporal (e.g., "approval_level_1")
                "decision": "hold",
                "user_id": str(user_id),
                "comment": reason,
                "timestamp": datetime.utcnow().isoformat()
            }

            try:
                # Use the temporal_workflow_id from database (already retrieved above)
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Hold signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                return self._handle_temporal_error(e, "hold", temporal_workflow_id)

            return ServiceResult.success_result(
                message=f"Hold signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "held_by": str(user_id),
                    "hold_reason": reason,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in hold orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate hold",
                errors=[str(e)]
            )

    async def release_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        comment: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Release a workflow step from hold (GENERIC - works for all entities).

        Similar to approve_step but sends 'release' decision.

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to release (explicit!)
            user_id: User releasing from hold
            comment: Optional release comment
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with release details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"▶️  WORKFLOW STEP ORCHESTRATION - RELEASE\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: RELEASE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=[TemporalErrorCodes.WORKFLOW_NOT_FOUND]
                )

            if workflow_run.is_complete:
                return ServiceResult.error_result(
                    message="Workflow has already terminated (rejected, completed, or failed). No further actions are allowed.",
                    errors=[TemporalErrorCodes.WORKFLOW_ALREADY_COMPLETED]
                )

            guard = self._temporal_capex_only_guard(workflow_run)
            if guard is not None:
                return guard

            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # Find step by step run UUID
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            can_release, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_release:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to release this step",
                    errors=["UNAUTHORIZED_RELEASE"]
                )

            # Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=[TemporalErrorCodes.TEMPORAL_ID_MISSING]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_definition_id,  # Step definition ID for Temporal (e.g., "approval_level_1")
                "decision": "release",
                "user_id": str(user_id),
                "comment": comment,
                "timestamp": datetime.utcnow().isoformat()
            }

            try:
                # Use temporal_workflow_id from database (already retrieved above)
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Release signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                return self._handle_temporal_error(e, "release", temporal_workflow_id)

            next_steps = [s for s in all_steps if s.sequence > target_step.sequence]
            next_step_name = next_steps[0].step_name if next_steps else None

            return ServiceResult.success_result(
                message=f"Release signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "released_by": str(user_id),
                    "comment": comment,
                    "next_step": next_step_name,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in release orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate release",
                errors=[str(e)]
            )

    async def _validate_can_act_on_step(
        self,
        user_id: UUID,
        step_run,
        workflow_run
    ) -> tuple[bool, Optional[str]]:
        """
        Validate if user can act on this step (GENERIC RBAC).

        ✅ NOW USES CENTRALIZED WorkflowPermissionResolver

        This ensures consistent permission checking across Query and Command services.

        Args:
            user_id: User attempting to act
            step_run: StepRun entity
            workflow_run: WorkflowRun entity

        Returns:
            Tuple of (can_act: bool, error_message: Optional[str])
        """
        # ✅ Use centralized permission resolver
        from core_platform.services.workflow.utils import WorkflowPermissionResolver

        resolver = WorkflowPermissionResolver(self.session)
        can_act, reason = await resolver.can_user_act_on_step(
            user_id=user_id,
            step_run=step_run,
            action="approve"  # Generic action
        )

        if not can_act:
            return False, reason

        # Check 3: Previous steps completed
        if step_run.sequence > 1:
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run.id)
            previous_steps = [s for s in all_steps if s.sequence < step_run.sequence]

            incomplete = [
                s for s in previous_steps
                if not StepStatusEnum.is_final(s.status)
            ]

            if incomplete:
                logger.warning(f"  ❌ Previous steps incomplete: {[s.step_name for s in incomplete]}")
                return False, "Previous approval steps must be completed first"

            logger.info(f"  ✅ Previous steps completed")

        logger.info(f"✅ RBAC validation passed")
        return True, None

    async def _check_user_has_business_role(
        self,
        user_id: UUID,
        business_role_code: str
    ) -> bool:
        """
        Check if user has the required business role (GENERIC).

        Args:
            user_id: User ID
            business_role_code: Required role code (HOD, VP, CFO, etc.)

        Returns:
            True if user has the role
        """
        from sqlalchemy import select, and_
        from core_platform.entities.core.user_business_role import UserBusinessRole
        from core_platform.entities.core.business_role import BusinessRole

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

        return len(user_roles) > 0

