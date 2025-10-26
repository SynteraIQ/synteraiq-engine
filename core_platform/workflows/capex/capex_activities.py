"""
CapEx Proposal Workflow Activities

Activities for CapEx proposal approval workflow.
Activities are the actual work units that interact with databases, external services, etc.
"""

from temporalio import activity
from uuid import UUID
from decimal import Decimal
from typing import Dict, List, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session_context
from core_platform.repositories.finance.capex_proposal_repository import CapExProposalRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.repositories.playbook.business_role import BusinessRoleRepository
from core_platform.repositories.playbook.role_map_repository import RoleMapRepository
from core_platform.repositories.core.user_repository import UserRepository
from core_platform.services.finance.approval_matrix_service import ApprovalMatrixService
from core_platform.services.core.notification_service import NotificationService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ========== Proposal Activities ==========

@activity.defn
async def validate_proposal(proposal_id: str) -> Dict[str, Any]:
    """
    Validate proposal exists and is in correct state.

    Args:
        proposal_id: UUID of proposal

    Returns:
        Proposal dict
    """
    activity.logger.info(f"Validating proposal | id={proposal_id}")

    async with get_async_session_context() as session:
        repo = CapExProposalRepository(session)
        proposal = await repo.get_by_id(UUID(proposal_id))

        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        if proposal.status not in ["draft", "waiting_for_cross_util"]:
            raise ValueError(f"Proposal in invalid state: {proposal.status}")

        activity.logger.info(f"✅ Proposal valid | name={proposal.name}")

        return {
            "id": str(proposal.id),
            "name": proposal.name,
            "amount": str(proposal.amount),
            "budget_status": proposal.budget_status,
            "department_id": str(proposal.department_id) if proposal.department_id else None,
            "workspace_id": str(proposal.workspace_id) if proposal.workspace_id else None,
            "account_id": str(proposal.account_id)
        }


@activity.defn
async def check_budget_availability(proposal_id: str) -> Dict[str, Any]:
    """
    Check if department has sufficient budget for proposal.

    Args:
        proposal_id: UUID of proposal

    Returns:
        Dict with available, required, shortfall, has_sufficient
    """
    activity.logger.info(f"Checking budget availability | proposal_id={proposal_id}")

    async with get_async_session_context() as session:
        proposal_repo = CapExProposalRepository(session)
        budget_repo = BudgetAllocationRepository(session)

        proposal = await proposal_repo.get_by_id(UUID(proposal_id))

        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        required_amount = proposal.amount

        # Get department budget
        if proposal.department_id:
            dept_budget = await budget_repo.get_department_available_budget(
                department_id=proposal.department_id,
                fiscal_year=proposal.fiscal_year
            )
            available_amount = dept_budget or Decimal(0)
        else:
            # Account-level proposal
            available_amount = Decimal(0)  # TODO: Implement account-level budget

        shortfall = max(Decimal(0), required_amount - available_amount)
        has_sufficient = shortfall == 0

        activity.logger.info(
            f"✅ Budget check complete | "
            f"required=₹{required_amount} | "
            f"available=₹{available_amount} | "
            f"shortfall=₹{shortfall}"
        )

        return {
            "required": str(required_amount),
            "available": str(available_amount),
            "shortfall": str(shortfall),
            "has_sufficient": has_sufficient
        }


@activity.defn
async def match_approval_matrix(proposal_id: str) -> Optional[Dict[str, Any]]:
    """
    Match proposal to approval matrix based on amount and budget status.

    Args:
        proposal_id: UUID of proposal

    Returns:
        Approval configuration dict or None if no match
    """
    activity.logger.info(f"Matching approval matrix | proposal_id={proposal_id}")

    async with get_async_session_context() as session:
        proposal_repo = CapExProposalRepository(session)
        approval_service = ApprovalMatrixService(session)

        proposal = await proposal_repo.get_by_id(UUID(proposal_id))

        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        # Resolve approval chain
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
            activity.logger.warning("⚠️ No approval matrix matched (auto-approve)")
            return None

        chain = result.data

        activity.logger.info(
            f"✅ Matrix matched | chain={chain.name} | levels={len(chain.levels)}"
        )

        # Build approval config
        return {
            "matrix_name": f"Amount-based ({str(proposal.amount)})",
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


@activity.defn
async def resolve_approvers(
    business_role_id: str,
    department_id: Optional[str],
    workspace_id: Optional[str],
    account_id: str
) -> List[Dict[str, str]]:
    """
    Resolve actual users for a business role in given context.

    Resolution hierarchy (based on BusinessRole.scope):
    - department scope → Find role mapping in department
    - workspace scope → Find role mapping in workspace
    - account scope → Find role mapping at account level

    Args:
        business_role_id: Business role UUID
        department_id: Department UUID (optional)
        workspace_id: Workspace UUID (optional)
        account_id: Account UUID

    Returns:
        List of users who can approve [{id, name, email}, ...]
    """
    activity.logger.info(
        f"Resolving approvers | "
        f"role={business_role_id} | "
        f"dept={department_id} | "
        f"workspace={workspace_id}"
    )

    async with get_async_session_context() as session:
        business_role_repo = BusinessRoleRepository(session)
        role_map_repo = RoleMapRepository(session)
        user_repo = UserRepository(session)

        # Get business role to determine scope
        business_role = await business_role_repo.get_by_id(UUID(business_role_id))

        if not business_role:
            raise ValueError(f"Business role {business_role_id} not found")

        scope = business_role.scope

        activity.logger.info(f"Business role scope: {scope}")

        # Find role mappings based on scope
        if scope == "department":
            if not department_id:
                raise ValueError("Department scope requires department_id")

            role_maps = await role_map_repo.find_by_role_and_department(
                business_role_id=UUID(business_role_id),
                department_id=UUID(department_id)
            )
        elif scope == "workspace":
            if not workspace_id:
                raise ValueError("Workspace scope requires workspace_id")

            role_maps = await role_map_repo.find_by_role_and_workspace(
                business_role_id=UUID(business_role_id),
                workspace_id=UUID(workspace_id)
            )
        elif scope == "account":
            role_maps = await role_map_repo.find_by_role_and_account(
                business_role_id=UUID(business_role_id),
                account_id=UUID(account_id)
            )
        else:
            raise ValueError(f"Unknown scope: {scope}")

        if not role_maps:
            activity.logger.warning(
                f"⚠️ No approvers found for {business_role.code} in {scope}"
            )
            return []

        # Get users
        approvers = []
        for role_map in role_maps:
            user = await user_repo.get_by_id(role_map.user_id)
            if user and user.is_active:
                approvers.append({
                    "id": str(user.id),
                    "name": user.full_name,
                    "email": user.email
                })

        activity.logger.info(f"✅ Resolved {len(approvers)} approver(s)")

        return approvers


@activity.defn
async def send_approval_notification(
    proposal_id: str,
    approver_id: str,
    level: int
):
    """
    Send notification to approver.

    Args:
        proposal_id: UUID of proposal
        approver_id: UUID of approver
        level: Approval level number
    """
    activity.logger.info(
        f"Sending approval notification | "
        f"approver={approver_id} | "
        f"level={level}"
    )

    async with get_async_session_context() as session:
        notification_service = NotificationService(session)

        await notification_service.create_notification(
            user_id=UUID(approver_id),
            title=f"Proposal Approval Required (Level {level})",
            message=f"Please review and approve proposal",
            notification_type="approval_request",
            entity_type="CapExProposal",
            entity_id=UUID(proposal_id)
        )

    activity.logger.info("✅ Notification sent")


@activity.defn
async def send_escalation_notification(
    proposal_id: str,
    approver_id: str,
    level: int,
    overdue_hours: int
):
    """
    Send escalation notification when SLA exceeded.

    Args:
        proposal_id: UUID of proposal
        approver_id: UUID of approver
        level: Approval level number
        overdue_hours: How many hours overdue
    """
    activity.logger.warning(
        f"⏰ Sending escalation | approver={approver_id} | overdue={overdue_hours}h"
    )

    async with get_async_session_context() as session:
        notification_service = NotificationService(session)

        await notification_service.create_notification(
            user_id=UUID(approver_id),
            title=f"⚠️ OVERDUE: Proposal Approval (Level {level})",
            message=f"This approval is {overdue_hours} hours overdue. Please take action immediately.",
            notification_type="approval_escalation",
            entity_type="CapExProposal",
            entity_id=UUID(proposal_id),
            priority="high"
        )

    activity.logger.info("✅ Escalation sent")


@activity.defn
async def approve_proposal(proposal_id: str):
    """
    Mark proposal as approved (final state).

    Args:
        proposal_id: UUID of proposal
    """
    activity.logger.info(f"Approving proposal | id={proposal_id}")

    async with get_async_session_context() as session:
        repo = CapExProposalRepository(session)

        proposal = await repo.get_by_id(UUID(proposal_id))

        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        proposal.status = "approved"
        await repo.update(proposal)
        await session.commit()

    activity.logger.info("✅ Proposal approved")


@activity.defn
async def reject_proposal(proposal_id: str, reason: str):
    """
    Mark proposal as rejected.

    Args:
        proposal_id: UUID of proposal
        reason: Rejection reason
    """
    activity.logger.info(f"Rejecting proposal | id={proposal_id} | reason={reason}")

    async with get_async_session_context() as session:
        repo = CapExProposalRepository(session)

        proposal = await repo.get_by_id(UUID(proposal_id))

        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        proposal.status = "rejected"
        proposal.rejection_reason = reason
        await repo.update(proposal)
        await session.commit()

    activity.logger.info("✅ Proposal rejected")

