"""
Cross-Utilization Workflow Activities

Thin wrappers that delegate to services.
NO business logic here - just call services and transform data for Temporal.

Architecture:
  Workflows → Activities (this file) → Services/Helpers → Repositories → DB
"""

from temporalio import activity
from uuid import UUID
from typing import Dict, List, Optional, Any
from decimal import Decimal

from core_platform.db.async_session import get_async_session_context
from core_platform.services.finance.capex.cross_utilization_service import CrossUtilizationService
from core_platform.services.workflow.approver_resolution_service import ApproverResolutionService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ========== Cross-Util Request Validation ==========

@activity.defn
async def validate_cross_util_request(request_id: str) -> Dict[str, Any]:
    """
    Validate request - thin wrapper.

    Delegates to: CrossUtilWorkflowHelper
    """
    activity.logger.info(f"Validating cross-util request | id={request_id}")

    async with get_async_session_context() as session:
        service = CrossUtilizationService(session)

        # ✅ Delegate to service
        request, allocations = await service.get_request_with_allocations(UUID(request_id))

        # Return dict format expected by workflow
        return {
            "id": str(request.id),
            "type": request.type,
            "status": request.status,
            "requested_amount": float(request.requested_amount),
            "requesting_department_id": str(request.requesting_department_id) if request.requesting_department_id else None,
            "requesting_entity_type": request.requesting_entity_type,
            "requesting_entity_id": str(request.requesting_entity_id) if request.requesting_entity_id else None,
            "justification": request.justification
        }


# ========== HOD Edits (Internal Only) ==========

@activity.defn
async def get_internal_projects_with_budget(
    department_id: str,
    fiscal_year: int
) -> List[Dict[str, Any]]:
    """
    Get projects with available budget - thin wrapper.

    Delegates to: AOPProjectRepository + BudgetAllocationRepository
    """
    activity.logger.info(f"Getting projects | dept={department_id} | fy={fiscal_year}")

    from core_platform.repositories.finance.aop_project_repository import AOPProjectRepository
    from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository

    async with get_async_session_context() as session:
        project_repo = AOPProjectRepository(session)
        budget_repo = BudgetAllocationRepository(session)

        # Get all projects in department
        projects = await project_repo.find_by_department_and_year(
            department_id=UUID(department_id),
            fiscal_year=fiscal_year
        )

        # Filter to those with budget > 0
        projects_with_budget = []

        for project in projects:
            available = await budget_repo.get_department_available_budget(
                department_id=UUID(department_id),
                fiscal_year=fiscal_year
            )

            if available > 0:
                projects_with_budget.append({
                    "project_id": str(project.id),
                    "project_name": project.project_name,
                    "available_budget": str(available)
                })

        return projects_with_budget


@activity.defn
async def save_hod_selections(
    request_id: str,
    selected_sources: List[Dict[str, str]]
):
    """
    Save HOD source selections - thin wrapper.

    Delegates to: CrossUtilizationAllocationRepository
    """
    activity.logger.info(f"Saving HOD selections | request={request_id}")

    from core_platform.repositories.finance.capex.cross_utilization_allocation import CrossUtilizationAllocationRepository
    from core_platform.entities.finance.capex.cross_utilization_allocation import CrossUtilizationAllocation

    async with get_async_session_context() as session:
        allocation_repo = CrossUtilizationAllocationRepository(session)

        for source in selected_sources:
            allocation = CrossUtilizationAllocation(
                request_id=UUID(request_id),
                source_project_id=UUID(source["project_id"]),
                allocated_amount=Decimal(source["amount"]),
                status="pending_spg_approval",
                created_by=None  # HOD
            )

            await allocation_repo.create(allocation)

        await session.commit()


# ========== Approver Resolution ==========

@activity.defn
async def resolve_spg_approvers(
    account_id: str,
    workspace_id: Optional[str]
) -> List[Dict[str, str]]:
    """
    Resolve SPG approvers - thin wrapper.

    Delegates to: ApproverResolutionService
    """
    activity.logger.info(f"Resolving SPG approvers | account={account_id}")

    from core_platform.repositories.core.business_role import BusinessRoleRepository

    async with get_async_session_context() as session:
        # Get SPG business role
        role_repo = BusinessRoleRepository(session)
        spg_role = await role_repo.find_by_code_and_account(
            code="SPG",
            account_id=UUID(account_id)
        )

        if not spg_role:
            raise ValueError("SPG business role not configured")

        # Resolve approvers
        approver_service = ApproverResolutionService(session)

        users = await approver_service.resolve_approvers_for_role(
            business_role_id=spg_role.id,
            account_id=UUID(account_id),
            workspace_id=UUID(workspace_id) if workspace_id else None
        )

        return [
            {
                "id": str(user.id),
                "name": user.full_name,
                "email": user.email
            }
            for user in users
        ]


@activity.defn
async def resolve_hod_approver(department_id: str, account_id: str) -> Dict[str, str]:
    """
    Resolve HOD approver - thin wrapper.

    Delegates to: ApproverResolutionService
    """
    activity.logger.info(f"Resolving HOD | dept={department_id}")

    from core_platform.repositories.core.business_role import BusinessRoleRepository

    async with get_async_session_context() as session:
        # Get HOD business role
        role_repo = BusinessRoleRepository(session)
        hod_role = await role_repo.find_by_code_and_account(
            code="HOD",
            account_id=UUID(account_id)
        )

        if not hod_role:
            raise ValueError("HOD business role not configured")

        # Resolve approver
        approver_service = ApproverResolutionService(session)

        users = await approver_service.resolve_approvers_for_role(
            business_role_id=hod_role.id,
            department_id=UUID(department_id),
            account_id=UUID(account_id)
        )

        if not users:
            raise ValueError(f"No HOD assigned to department {department_id}")

        # Return first (assuming single HOD per department)
        return {
            "id": str(users[0].id),
            "name": users[0].full_name,
            "email": users[0].email
        }


# ========== Notifications ==========

@activity.defn
async def send_cross_util_notification(
    request_id: str,
    recipient_id: str,
    message: str
):
    """Send notification - thin wrapper."""
    activity.logger.info(f"Sending notification | recipient={recipient_id}")

    from core_platform.services.core.notification_service import NotificationService

    async with get_async_session_context() as session:
        service = NotificationService(session)

        await service.create_notification(
            user_id=UUID(recipient_id),
            title="Cross-Utilization Action Required",
            message=message,
            notification_type="cross_util_request",
            entity_type="CrossUtilizationRequest",
            entity_id=UUID(request_id)
        )


# ========== Budget Transfers ==========

@activity.defn
async def transfer_budgets(request_id: str, performed_by: Optional[str] = None) -> Dict[str, Any]:
    """
    Execute budget transfers - thin wrapper.

    Delegates to: CrossUtilizationService.execute_budget_transfers()
    """
    activity.logger.info(f"Transferring budgets | request={request_id}")

    async with get_async_session_context() as session:
        service = CrossUtilizationService(session)

        # ✅ Delegate to service
        # Note: performed_by defaults to None (system action)
        result = await service.execute_budget_transfers(
            request_id=UUID(request_id),
            performed_by=UUID(performed_by) if performed_by else None
        )

        return result


# ========== Request Status Updates ==========

@activity.defn
async def update_cross_util_status(request_id: str, status: str):
    """Update request status - thin wrapper."""
    activity.logger.info(f"Updating status | request={request_id} | status={status}")

    from core_platform.repositories.finance.capex.cross_utilization_request import CrossUtilizationRequestRepository

    async with get_async_session_context() as session:
        repo = CrossUtilizationRequestRepository(session)

        request = await repo.get_by_id(UUID(request_id))

        if not request:
            raise ValueError(f"Request {request_id} not found")

        request.status = status

        await repo.update(request)
        await session.commit()


@activity.defn
async def mark_cross_util_rejected(request_id: str, reason: str):
    """Mark request as rejected - thin wrapper."""
    activity.logger.info(f"Rejecting request | id={request_id} | reason={reason}")

    from core_platform.repositories.finance.capex.cross_utilization_request import CrossUtilizationRequestRepository
    from datetime import datetime, timezone

    async with get_async_session_context() as session:
        repo = CrossUtilizationRequestRepository(session)

        request = await repo.get_by_id(UUID(request_id))

        if not request:
            raise ValueError(f"Request {request_id} not found")

        request.status = "rejected"
        request.rejection_reason = reason
        request.rejected_at = datetime.now(timezone.utc)

        await repo.update(request)
        await session.commit()
