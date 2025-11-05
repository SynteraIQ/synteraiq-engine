"""
CapEx Approval Orchestration Service

Orchestrates approval actions (RBAC + Signal sending).
Does NOT update database - leaves that to Temporal activities.

ARCHITECTURE:
- Validates user permissions (RBAC)
- Checks approval context (proposal, workflow, step)
- Sends signal to Temporal
- Returns enriched response for UI

DATABASE UPDATES:
- None! Database updates happen via Temporal activities
- This ensures consistency and recoverability
"""

from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories.workflow import WorkflowRunRepository, StepRunRepository
from core_platform.repositories.finance.capex import CapExProposalRepository
from core_platform.exceptions import BusinessException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ApprovalOrchestrationService:
    """
    Orchestrates approval actions without database updates.

    Responsibilities:
    1. RBAC validation (can user approve?)
    2. Context validation (is step approvable?)
    3. Signal sending (to Temporal)
    4. Response enrichment (for UI)

    NOT responsible for:
    - Database updates (handled by Temporal activities)
    - Workflow state transitions (handled by Temporal)
    - Proposal status updates (handled by activities)
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.workflow_run_repo = WorkflowRunRepository(session)
        self.step_run_repo = StepRunRepository(session)
        self.proposal_repo = CapExProposalRepository(session)

        # Lazy-load Temporal client
        self._temporal_client = None

    async def _ensure_temporal_client(self):
        """Lazy-load Temporal client."""
        if not self._temporal_client:
            from flow.temporal.client import get_temporal_client
            self._temporal_client = await get_temporal_client()
            logger.info("Temporal client initialized")

    async def approve_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        comment: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve a specific workflow step.
        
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
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)
            
        Returns:
            ServiceResult with approval details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"🎯 APPROVAL ORCHESTRATION\n"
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
                    errors=["WORKFLOW_NOT_FOUND"]
                )
            
            # 2. Get all steps for this workflow
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)
            
            # 3. Find the specific step to approve
            target_step = None
            for step in all_steps:
                if step.step_id == step_id:
                    target_step = step
                    break
            
            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )
            
            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            # 4. RBAC validation
            can_approve, rbac_error = await self._validate_can_approve(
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
            
            # 6. Send signal to Temporal
            await self._ensure_temporal_client()
            
            signal_data = {
                "step_id": step_id,  # Use the explicit step_id from request
                "decision": "approved",
                "user_id": str(user_id),
                "comment": comment,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            try:
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Signal sent to Temporal")
            except Exception as e:
                logger.error(f"❌ Failed to send signal to Temporal: {e}")
                return ServiceResult.error_result(
                    message="Failed to send approval signal",
                    errors=["SIGNAL_FAILED"],
                    metadata={"error": str(e)}
                )
            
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
        Reject a specific workflow step.
        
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
                f"🚫 REJECTION ORCHESTRATION\n"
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
                    errors=["WORKFLOW_NOT_FOUND"]
                )
            
            # 2. Get all steps for this workflow
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)
            
            # 3. Find the specific step to reject
            target_step = None
            for step in all_steps:
                if step.step_id == step_id:
                    target_step = step
                    break
            
            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )
            
            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            # 4. RBAC validation (same as approve)
            can_reject, rbac_error = await self._validate_can_approve(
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
            if target_step.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"Step is not rejectable (status: {target_step.status})",
                    errors=["STEP_NOT_REJECTABLE"],
                    metadata={"current_status": target_step.status}
                )
            
            logger.info(f"✅ State validation passed")
            
            # 6. Send signal to Temporal
            await self._ensure_temporal_client()
            
            signal_data = {
                "step_id": step_id,  # Use the explicit step_id from request
                "decision": "rejected",
                "user_id": str(user_id),
                "comment": reason,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            try:
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Signal sent to Temporal")
            except Exception as e:
                logger.error(f"❌ Failed to send signal to Temporal: {e}")
                return ServiceResult.error_result(
                    message="Failed to send rejection signal",
                    errors=["SIGNAL_FAILED"],
                    metadata={"error": str(e)}
                )
            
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

    async def _validate_can_approve(
        self,
        user_id: UUID,
        step_run,
        workflow_run
    ) -> tuple[bool, Optional[str]]:
        """
        Validate if user can approve/reject this step.

        Checks:
        1. User is assigned to this step
        2. User has required business role
        3. Previous steps are completed

        Args:
            user_id: User attempting to approve
            step_run: StepRun entity
            workflow_run: WorkflowRun entity

        Returns:
            Tuple of (can_approve: bool, error_message: Optional[str])
        """
        logger.info(
            f"🔒 RBAC Validation:\n"
            f"  User: {user_id}\n"
            f"  Step: {step_run.step_name}\n"
            f"  Step Type: {step_run.step_type}"
        )

        # Get step metadata
        metadata = step_run.context.get('metadata', {}) if step_run.context else {}
        business_role_code = metadata.get('business_role_code')
        assigned_users = metadata.get('approver_user_ids', [])

        # Check 1: User assignment
        if assigned_users and str(user_id) not in assigned_users:
            logger.warning(f"  ❌ User not assigned")
            return False, "You are not assigned to this step"

        logger.info(f"  ✅ User assignment")

        # Check 2: Business role (if required)
        if business_role_code:
            has_role = await self._check_user_has_business_role(
                user_id=user_id,
                business_role_code=business_role_code
            )

            if not has_role:
                logger.warning(f"  ❌ Missing business role: {business_role_code}")
                return False, f"You do not have the required business role: {business_role_code}"

            logger.info(f"  ✅ Business role: {business_role_code}")

        # Check 3: Previous steps completed
        if step_run.sequence > 1:
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run.id)
            previous_steps = [s for s in all_steps if s.sequence < step_run.sequence]
            incomplete = [s for s in previous_steps if s.status != 'completed']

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
        Check if user has the required business role.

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

