"""
CapEx Proposal Workflow Activities

Thin wrappers that delegate to services.
NO business logic here - just call services and transform data for Temporal.

Architecture:
  Workflows → Activities (this file) → Services/Helpers → Repositories → DB
"""

from temporalio import activity
from uuid import UUID
from typing import Dict, List, Optional, Any

from core_platform.db.async_session import get_async_session_context
from core_platform.services.finance.capex import ApprovalMatrixService
from core_platform.services.workflow.common.approver_resolution_service import ApproverResolutionService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ========== Proposal Validation ==========

@activity.defn
async def validate_proposal(proposal_id: str) -> Dict[str, Any]:
    """
    Validate proposal - thin wrapper.

    Delegates to: CapExProposalRepository (simple get)
    """
    activity.logger.info(f"Validating proposal | id={proposal_id}")

    from core_platform.repositories.finance.capex import CapExProposalRepository

    async with get_async_session_context() as session:
        repo = CapExProposalRepository(session)
        proposal = await repo.get_by_id(UUID(proposal_id))

        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        if proposal.status not in ["draft", "waiting_for_cross_util"]:
            raise ValueError(f"Proposal in invalid state: {proposal.status}")

        return {
            "id": str(proposal.id),
            "name": proposal.name,
            "amount": str(proposal.amount),
            "budget_status": proposal.budget_status,
            "department_id": str(proposal.department_id) if proposal.department_id else None,
            "workspace_id": str(proposal.workspace_id) if proposal.workspace_id else None,
            "account_id": str(proposal.account_id),
            "fiscal_year": proposal.fiscal_year
        }


# ========== Budget Check ==========

@activity.defn
async def check_budget_availability(proposal_id: str) -> Dict[str, Any]:
    """
    Check budget - thin wrapper.

    Delegates to: BudgetCheckHelper (contains business logic)
    """
    activity.logger.info(f"Checking budget | proposal_id={proposal_id}")

    async with get_async_session_context() as session:
        helper = BudgetCheckHelper(session)

        # ✅ Delegate to helper
        result = await helper.check_proposal_budget(UUID(proposal_id))

        # ✅ Just transform for Temporal (Decimal → str)
        return {
            "required": str(result.required),
            "available": str(result.available),
            "shortfall": str(result.shortfall),
            "has_sufficient": result.has_sufficient
        }


# ========== Approval Matrix Matching ==========

@activity.defn
async def match_approval_matrix(proposal_id: str) -> Optional[Dict[str, Any]]:
    """
    Match approval matrix - thin wrapper.

    Delegates to: ApprovalMatrixService (contains business logic)
    """
    activity.logger.info(f"Matching approval matrix | proposal_id={proposal_id}")

    from core_platform.repositories.finance.capex import CapExProposalRepository

    async with get_async_session_context() as session:
        proposal_repo = CapExProposalRepository(session)
        approval_service = ApprovalMatrixService(session)

        proposal = await proposal_repo.get_by_id(UUID(proposal_id))

        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        # ✅ Delegate to service
        is_budgeted = (proposal.budget_status == "budgeted")

        result = await approval_service.resolve_approval_chain(
            account_id=proposal.account_id,
            amount=proposal.amount,
            is_budgeted=is_budgeted,
            workspace_id=proposal.workspace_id,
            playbook_id=proposal.playbook_id,
            department_id=proposal.department_id
        )

        if not result.success or not result.data:
            activity.logger.warning("No approval matrix matched")
            return None

        chain = result.data

        # Transform for workflow
        return {
            "matrix_name": f"Amount-based (₹{proposal.amount})",
            "chain_id": str(chain.id),
            "chain_name": chain.name,
            "levels": [
                {
                    "level_order": level.level_order,
                    "business_role_id": str(level.business_role_id),
                    "business_role_code": level.business_role.code if level.business_role else "Unknown",
                    "business_role_name": level.business_role.name if level.business_role else "Unknown",
                    "sla_hours": level.sla_hours,
                    "can_delegate": level.can_delegate,
                    "is_parallel": level.is_parallel
                }
                for level in sorted(chain.levels, key=lambda l: l.level_order)
            ]
        }


# ========== Approver Resolution ==========

@activity.defn
async def resolve_approvers(
    business_role_id: str,
    department_id: Optional[str],
    workspace_id: Optional[str],
    account_id: str
) -> List[Dict[str, str]]:
    """
    Resolve approvers - thin wrapper.

    Delegates to: ApproverResolutionService (contains business logic)
    """
    activity.logger.info(f"Resolving approvers | role={business_role_id}")

    async with get_async_session_context() as session:
        service = ApproverResolutionService(session)

        # ✅ Delegate to service
        users = await service.resolve_approvers_for_role(
            business_role_id=UUID(business_role_id),
            department_id=UUID(department_id) if department_id else None,
            workspace_id=UUID(workspace_id) if workspace_id else None,
            account_id=UUID(account_id) if account_id else None
        )

        # Transform for workflow
        return [
            {
                "id": str(user.id),
                "name": user.full_name,
                "email": user.email
            }
            for user in users
        ]


# ========== Notifications ==========

@activity.defn
async def send_approval_notification(
    proposal_id: str,
    approver_id: str,
    level: int
):
    """Send notification - thin wrapper."""
    activity.logger.info(f"Sending notification | approver={approver_id} | level={level}")

    from core_platform.services.core.notification_service import NotificationService

    async with get_async_session_context() as session:
        service = NotificationService(session)

        await service.create_notification(
            user_id=UUID(approver_id),
            title=f"Proposal Approval Required (Level {level})",
            message="Please review and approve the proposal",
            notification_type="approval_request",
            entity_type="CapExProposal",
            entity_id=UUID(proposal_id)
        )


@activity.defn
async def send_escalation_notification(
    proposal_id: str,
    approver_id: str,
    level: int,
    overdue_hours: int
):
    """Send escalation - thin wrapper."""
    activity.logger.warning(f"Sending escalation | approver={approver_id} | overdue={overdue_hours}h")

    from core_platform.services.core.notification_service import NotificationService

    async with get_async_session_context() as session:
        service = NotificationService(session)

        await service.create_notification(
            user_id=UUID(approver_id),
            title=f"⚠️ OVERDUE: Proposal Approval (Level {level})",
            message=f"This approval is {overdue_hours} hours overdue. Please take action immediately.",
            notification_type="approval_escalation",
            entity_type="CapExProposal",
            entity_id=UUID(proposal_id),
            priority="high"
        )


# ========== Proposal Status Updates ==========

@activity.defn
async def approve_proposal(proposal_id: str):
    """
    Mark proposal as approved - thin wrapper.

    Delegates to: ApprovalWorkflowHelper
    """
    activity.logger.info(f"Approving proposal | id={proposal_id}")

    async with get_async_session_context() as session:
        helper = ApprovalWorkflowHelper(session)

        # ✅ Delegate to helper
        await helper.mark_as_approved(UUID(proposal_id))


@activity.defn
async def reject_proposal(proposal_id: str, reason: str):
    """
    Mark proposal as rejected - thin wrapper.

    Delegates to: ApprovalWorkflowHelper
    """
    activity.logger.info(f"Rejecting proposal | id={proposal_id} | reason={reason}")

    async with get_async_session_context() as session:
        helper = ApprovalWorkflowHelper(session)

        # ✅ Delegate to helper
        await helper.record_rejection(
            proposal_id=UUID(proposal_id),
            rejector_id=None,  # System rejection
            reason=reason
        )


# ========== Workflow Completion Callbacks (Phase 4 - Temporal Refactor) ==========
#
# TODO: Phase 4 Implementation
# These activities will be called by Temporal workflows after workflow step approval/rejection
# to update domain-specific entities (CapEx proposals).
#
# Architecture Pattern (Service → Repository):
#   Temporal Workflow → Activity → CapExProposalService → CapExProposalRepository → DB
#
# Current State (Phase 3):
#   WorkflowApprovalService currently has direct CapEx update logic (architectural violation)
#   Lines 306-317 and 458-472 in approval_service.py
#
# Phase 4 Changes:
#   1. Implement these activities fully
#   2. Update DefinitionExecutorWorkflow to call these activities after step approval/rejection
#   3. Remove domain-specific logic from WorkflowApprovalService
#   4. WorkflowApprovalService remains purely workflow orchestration (domain-agnostic)


@activity.defn
async def update_capex_proposal_on_approval(
    proposal_id: str,
    workflow_run_id: str,
    approved_by: str
) -> Dict[str, Any]:
    """
    Domain activity: Update CapEx proposal when workflow is fully approved.

    This activity is called by Temporal workflow after all approval steps complete.
    It handles domain-specific business logic for marking proposals as approved.

    TODO: Phase 4 Implementation
    - Create CapExProposalService.mark_approved() method
    - Create CapExProposalRepository.update_status() method
    - Implement proper transaction handling
    - Add audit trail logging

    Args:
        proposal_id: CapEx proposal UUID (string for Temporal serialization)
        workflow_run_id: Workflow run UUID that completed
        approved_by: User UUID who gave final approval

    Returns:
        Dict containing updated proposal status and metadata

    Delegates to:
        CapExProposalService.mark_approved() → CapExProposalRepository
    """
    activity.logger.info(
        f"Updating CapEx proposal on workflow approval | "
        f"proposal_id={proposal_id} | workflow_run_id={workflow_run_id} | "
        f"approved_by={approved_by}"
    )

    # TODO: Phase 4 - Implement domain service call
    # async with get_async_session_context() as session:
    #     from core_platform.services.finance.capex import CapExProposalService
    #
    #     service = CapExProposalService(session)
    #     result = await service.mark_approved(
    #         proposal_id=UUID(proposal_id),
    #         approved_by=UUID(approved_by),
    #         workflow_run_id=UUID(workflow_run_id)
    #     )
    #
    #     return {
    #         "proposal_id": str(result.id),
    #         "status": result.status,
    #         "approved_at": result.approved_at.isoformat(),
    #         "approved_by": str(result.approved_by)
    #     }

    # Placeholder for Phase 4
    activity.logger.warning("Activity stub - Phase 4 implementation pending")
    return {
        "proposal_id": proposal_id,
        "status": "pending_implementation",
        "message": "Phase 4: Domain service integration needed"
    }


@activity.defn
async def update_capex_proposal_on_rejection(
    proposal_id: str,
    workflow_run_id: str,
    rejected_by: str,
    reason: Optional[str] = None
) -> Dict[str, Any]:
    """
    Domain activity: Update CapEx proposal when workflow is rejected.

    This activity is called by Temporal workflow when any approval step is rejected.
    It handles domain-specific business logic for marking proposals as rejected.

    TODO: Phase 4 Implementation
    - Create CapExProposalService.mark_rejected() method
    - Create CapExProposalRepository.update_status() method
    - Implement proper transaction handling
    - Add audit trail logging
    - Handle rejection notifications

    Args:
        proposal_id: CapEx proposal UUID (string for Temporal serialization)
        workflow_run_id: Workflow run UUID that was rejected
        rejected_by: User UUID who rejected
        reason: Optional rejection reason/comment

    Returns:
        Dict containing updated proposal status and metadata

    Delegates to:
        CapExProposalService.mark_rejected() → CapExProposalRepository
    """
    activity.logger.info(
        f"Updating CapEx proposal on workflow rejection | "
        f"proposal_id={proposal_id} | workflow_run_id={workflow_run_id} | "
        f"rejected_by={rejected_by} | reason={reason}"
    )

    # TODO: Phase 4 - Implement domain service call
    # async with get_async_session_context() as session:
    #     from core_platform.services.finance.capex import CapExProposalService
    #
    #     service = CapExProposalService(session)
    #     result = await service.mark_rejected(
    #         proposal_id=UUID(proposal_id),
    #         rejected_by=UUID(rejected_by),
    #         rejection_reason=reason,
    #         workflow_run_id=UUID(workflow_run_id)
    #     )
    #
    #     return {
    #         "proposal_id": str(result.id),
    #         "status": result.status,
    #         "rejected_at": result.rejected_at.isoformat(),
    #         "rejected_by": str(result.rejected_by),
    #         "rejection_reason": result.rejection_reason
    #     }

    # Placeholder for Phase 4
    activity.logger.warning("Activity stub - Phase 4 implementation pending")
    return {
        "proposal_id": proposal_id,
        "status": "pending_implementation",
        "message": "Phase 4: Domain service integration needed",
        "reason": reason
    }
