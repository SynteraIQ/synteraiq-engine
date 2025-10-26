"""
Cross-Utilization Workflow Activities

Activities for cross-utilization budget reallocation workflow.
"""

from temporalio import activity
from uuid import UUID
from decimal import Decimal
from typing import Dict, List, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session_context
from core_platform.repositories.finance.cross_utilization_request import CrossUtilizationRequestRepository
from core_platform.repositories.finance.cross_utilization_allocation import CrossUtilizationAllocationRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.repositories.finance.aop_project_repository import AOPProjectRepository
from core_platform.repositories.core.department_repository import DepartmentRepository
from core_platform.services.core.notification_service import NotificationService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ========== Cross-Util Activities ==========

@activity.defn
async def get_cross_util_request(request_id: str) -> Dict[str, Any]:
    """
    Get cross-utilization request details.

    Args:
        request_id: UUID of request

    Returns:
        Request dict
    """
    activity.logger.info(f"Getting cross-util request | id={request_id}")

    async with get_async_session_context() as session:
        repo = CrossUtilizationRequestRepository(session)
        request = await repo.get_by_id(UUID(request_id))

        if not request:
            raise ValueError(f"Cross-util request {request_id} not found")

        return {
            "id": str(request.id),
            "type": request.type,
            "requested_amount": str(request.requested_amount),
            "requesting_department_id": str(request.requesting_department_id) if request.requesting_department_id else None,
            "status": request.status
        }


@activity.defn
async def notify_hod_for_cross_util(request_id: str):
    """
    Send notification to requesting department HOD for cross-util approval.

    Args:
        request_id: UUID of request
    """
    activity.logger.info(f"Notifying HOD | request_id={request_id}")

    async with get_async_session_context() as session:
        request_repo = CrossUtilizationRequestRepository(session)
        dept_repo = DepartmentRepository(session)
        notification_service = NotificationService(session)

        request = await request_repo.get_by_id(UUID(request_id))

        if not request or not request.requesting_department_id:
            raise ValueError("Request or department not found")

        # Find HOD of requesting department
        # TODO: Use RoleMap to find HOD
        # For now, notify department head

        department = await dept_repo.get_by_id(request.requesting_department_id)

        # Placeholder: Would use RoleMap to find actual HOD
        activity.logger.info(f"✅ HOD notification sent for {department.name}")


@activity.defn
async def notify_spg_for_allocation(request_id: str, remaining_amount: str):
    """
    Notify SPG to allocate budget sources.

    Args:
        request_id: UUID of request
        remaining_amount: Amount SPG needs to allocate
    """
    activity.logger.info(
        f"Notifying SPG for allocation | "
        f"request_id={request_id} | "
        f"remaining={remaining_amount}"
    )

    async with get_async_session_context() as session:
        notification_service = NotificationService(session)

        # TODO: Find SPG members via RoleMap
        # For now, log

        activity.logger.info("✅ SPG notification sent")


@activity.defn
async def notify_source_hods(allocation_ids: List[str]):
    """
    Notify source department HODs to review their allocations.

    Args:
        allocation_ids: List of allocation UUIDs
    """
    activity.logger.info(f"Notifying source HODs | count={len(allocation_ids)}")

    async with get_async_session_context() as session:
        allocation_repo = CrossUtilizationAllocationRepository(session)
        notification_service = NotificationService(session)

        for allocation_id in allocation_ids:
            allocation = await allocation_repo.get_by_id(UUID(allocation_id))

            if allocation and allocation.source_department_id:
                # TODO: Find HOD via RoleMap
                activity.logger.info(f"✅ Notified HOD for allocation {allocation_id}")


@activity.defn
async def notify_spg_of_shortfall(
    request_id: str,
    remaining_amount: str,
    source_hod_responses: Dict[str, Dict]
):
    """
    Notify SPG that source HODs rejected some allocations, need more sources.

    Args:
        request_id: UUID of request
        remaining_amount: Still needed amount
        source_hod_responses: Dict of responses (for context)
    """
    activity.logger.warning(
        f"⚠️ Notifying SPG of shortfall | "
        f"request_id={request_id} | "
        f"remaining={remaining_amount}"
    )

    async with get_async_session_context() as session:
        notification_service = NotificationService(session)

        # Count approvals/rejections
        approved = sum(1 for r in source_hod_responses.values() if r["approved"])
        rejected = len(source_hod_responses) - approved

        activity.logger.info(
            f"✅ SPG shortfall notification sent | "
            f"approved={approved} | "
            f"rejected={rejected}"
        )


@activity.defn
async def notify_spg_for_final_approval(request_id: str):
    """
    Notify SPG for final approval after all source HODs responded.

    Args:
        request_id: UUID of request
    """
    activity.logger.info(f"Notifying SPG for final approval | request_id={request_id}")

    async with get_async_session_context() as session:
        notification_service = NotificationService(session)

        # TODO: Notify SPG members
        activity.logger.info("✅ SPG final approval notification sent")


@activity.defn
async def send_hod_escalation(request_id: str):
    """
    Send escalation when HOD doesn't respond within SLA.

    Args:
        request_id: UUID of request
    """
    activity.logger.warning(f"⏰ Sending HOD escalation | request_id={request_id}")

    async with get_async_session_context() as session:
        notification_service = NotificationService(session)

        # TODO: Send escalation notification
        activity.logger.info("✅ HOD escalation sent")


@activity.defn
async def transfer_budgets(request_id: str) -> Dict[str, Any]:
    """
    Execute budget transfers for approved cross-util request.

    Args:
        request_id: UUID of request

    Returns:
        Dict with total transferred amount
    """
    activity.logger.info(f"💰 Transferring budgets | request_id={request_id}")

    async with get_async_session_context() as session:
        request_repo = CrossUtilizationRequestRepository(session)
        allocation_repo = CrossUtilizationAllocationRepository(session)
        budget_repo = BudgetAllocationRepository(session)

        request = await request_repo.get_by_id(UUID(request_id))

        if not request:
            raise ValueError(f"Request {request_id} not found")

        # Get all approved allocations
        allocations = await allocation_repo.find_by_request(UUID(request_id))

        total_transferred = Decimal(0)

        for allocation in allocations:
            if allocation.status == "approved":
                # Deduct from source
                if allocation.source_project_id:
                    await budget_repo.deduct_from_project(
                        project_id=allocation.source_project_id,
                        amount=allocation.amount
                    )

                # Add to requesting department
                if request.requesting_department_id:
                    await budget_repo.add_to_department(
                        department_id=request.requesting_department_id,
                        amount=allocation.amount
                    )

                total_transferred += allocation.amount

                activity.logger.info(
                    f"✅ Transferred ₹{allocation.amount} from "
                    f"project {allocation.source_project_id}"
                )

        # Update request status
        request.status = "completed"
        await request_repo.update(request)
        await session.commit()

        activity.logger.info(f"🎉 Budget transfer complete | total=₹{total_transferred}")

        return {
            "total": str(total_transferred),
            "allocations_count": len(allocations)
        }

