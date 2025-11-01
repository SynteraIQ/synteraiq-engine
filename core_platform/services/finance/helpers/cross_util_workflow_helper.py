"""
Cross-Utilization Workflow Helper

Helper for cross-util workflow operations.
Clean separation from main cross-util service.
"""

from uuid import UUID
from decimal import Decimal
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex.cross_utilization_request import CrossUtilizationRequestRepository
from core_platform.repositories.finance.capex.cross_utilization_allocation import CrossUtilizationAllocationRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.entities.finance.capex.cross_utilization_request import CrossUtilizationRequest
from core_platform.entities.finance.capex.cross_utilization_allocation import CrossUtilizationAllocation
from core_platform.exceptions import ResourceNotFoundException, BusinessException
from core_platform.utils.logging import get_logger
from core_platform.services.audit.decorators import audit_event

logger = get_logger(__name__)


@dataclass
class BudgetTransferResult:
    """Result of budget transfer operation."""
    total_transferred: Decimal
    allocations_count: int
    source_projects: List[UUID]
    target_department: UUID
    request_id: Optional[UUID] = None  # For audit trail


class CrossUtilWorkflowHelper:
    """
    Helper for cross-utilization workflow operations.

    Responsibilities:
    - HOD approval with edits
    - Budget transfer execution
    - Validation logic
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.request_repo = CrossUtilizationRequestRepository(session)
        self.allocation_repo = CrossUtilizationAllocationRepository(session)
        self.budget_repo = BudgetAllocationRepository(session)

    async def get_request_details(self, request_id: UUID) -> Dict[str, Any]:
        """
        Get cross-util request with all details.

        Args:
            request_id: Request UUID

        Returns:
            Request dict with all fields
        """
        request = await self.request_repo.get_by_id(request_id)

        if not request:
            raise ResourceNotFoundException(f"Cross-util request {request_id} not found")

        return {
            "id": str(request.id),
            "type": request.type,
            "status": request.status,
            "requested_amount": request.requested_amount,
            "requesting_department_id": request.requesting_department_id,
            "requesting_entity_type": request.requesting_entity_type,
            "requesting_entity_id": request.requesting_entity_id,
            "justification": request.justification
        }

    @audit_event(
        event_type="cross_util.budgets_transferred",
        entity_type="CrossUtilizationRequest",
        extract_entity_id=lambda result: result.request_id if hasattr(result, 'request_id') else None,
        extract_actor_id=lambda args, kwargs: None  # System action
    )
    async def transfer_budgets(self, request_id: UUID) -> BudgetTransferResult:
        """
        Execute budget transfers for approved cross-util request.

        Business Logic:
        1. Get all approved allocations
        2. For each allocation:
           - Deduct from source project
           - Add to requesting department
        3. Update request status to completed
        4. Return transfer summary

        Args:
            request_id: Request UUID

        Returns:
            BudgetTransferResult

        Raises:
            ResourceNotFoundException: If request not found
            BusinessException: If insufficient budget in source
        """
        logger.info(f"Transferring budgets for request {request_id}")

        # 1. Get request
        request = await self.request_repo.get_by_id(request_id)

        if not request:
            raise ResourceNotFoundException(f"Request {request_id} not found")

        if not request.requesting_department_id:
            raise BusinessException("Request must have requesting_department_id")

        # 2. Get all approved allocations
        allocations = await self.allocation_repo.find_by_request(request_id)

        approved_allocations = [a for a in allocations if a.status == "approved"]

        if not approved_allocations:
            raise BusinessException(f"No approved allocations found for request {request_id}")

        # 3. Execute transfers
        total_transferred = Decimal(0)
        source_projects = []

        for allocation in approved_allocations:
            if not allocation.source_project_id:
                logger.warning(f"Allocation {allocation.id} has no source_project_id, skipping")
                continue

            try:
                # Deduct from source
                await self.budget_repo.deduct_from_project(
                    project_id=allocation.source_project_id,
                    amount=allocation.allocated_amount
                )

                # Add to target
                await self.budget_repo.add_to_department(
                    department_id=request.requesting_department_id,
                    amount=allocation.allocated_amount
                )

                # Track
                total_transferred += allocation.allocated_amount
                source_projects.append(allocation.source_project_id)

                # Update allocation status
                allocation.status = "completed"
                allocation.transferred_at = datetime.now(timezone.utc)
                await self.allocation_repo.update(allocation)

                logger.info(
                    f"✅ Transferred ₹{allocation.allocated_amount} | "
                    f"from project {allocation.source_project_id}"
                )

            except Exception as e:
                logger.error(
                    f"❌ Failed to transfer from {allocation.source_project_id}: {str(e)}"
                )
                raise BusinessException(
                    f"Budget transfer failed: {str(e)}"
                )

        # 4. Update request status
        request.status = "completed"
        request.completed_at = datetime.now(timezone.utc)
        await self.request_repo.update(request)

        await self.session.commit()

        logger.info(
            f"🎉 Budget transfer complete | "
            f"total=₹{total_transferred} | "
            f"sources={len(source_projects)}"
        )

        result = BudgetTransferResult(
            total_transferred=total_transferred,
            allocations_count=len(approved_allocations),
            source_projects=source_projects,
            target_department=request.requesting_department_id,
            request_id=request_id  # For audit trail
        )

        return result

