from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional, Dict, Any, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.number_formatting import format_number
from core_platform.utils.fiscal_year import get_current_fiscal_year
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.repositories.finance.capex import (
    CapExProposalRepository,
    AOPProjectRepository,
    AOPProjectYearRepository,
    CapExBudgetMovementRepository,
)
from core_platform.exceptions import ResourceNotFoundException

logger = logging.getLogger(__name__)


@dataclass
class BudgetStatus:
    required: Decimal
    available: Decimal
    shortfall: Decimal
    has_sufficient: bool
    fiscal_year: int
    department_id: Optional[UUID]


class BudgetQueryService(BaseService):
    """Read-only CapEx budget queries (allocations, movements, availability)."""

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._budget_repo = BudgetAllocationRepository(session)
        self._budget_movement_repo = CapExBudgetMovementRepository(session)
        self._proposal_repo = CapExProposalRepository(session)
        self._aop_project_repo = AOPProjectRepository(session)
        self._aop_year_repo = AOPProjectYearRepository(session)

    def get_service_name(self) -> str:
        return "BudgetQueryService"

    async def list_budget_allocations(
        self,
        *,
        account_id: UUID,
        fiscal_year: Optional[int] = None,
        department_id: Optional[UUID] = None,
        budget_type: str = "capex",
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 100,
        sort_by: str = "department_id",
        sort_order: str = "asc",
    ) -> ServiceResult:
        try:
            # Default to current fiscal year if not specified
            effective_fiscal_year = fiscal_year if fiscal_year is not None else get_current_fiscal_year()

            logger.info(
                "Fetching budget allocations",
                extra={
                    "account_id": str(account_id),
                    "fiscal_year": fiscal_year,
                    "effective_fiscal_year": effective_fiscal_year,
                    "department_id": str(department_id) if department_id else None,
                    "budget_type": budget_type,
                    "search": search,
                    "page": page,
                    "page_size": page_size,
                },
            )

            # Fetch ALL allocations matching filters for summary calculation
            # (Don't apply pagination here - we need totals across all matching records)
            all_allocations_for_summary, _ = await self._budget_repo.list_by_filters(
                account_id=account_id,
                fiscal_year=effective_fiscal_year,  # Use effective fiscal year (defaults to current)
                budget_type=budget_type,
                is_active=True,
                entity_id=department_id,
                search=search,
                limit=10000,  # High limit to get all matching records
                offset=0,
                # Don't need sorting for summary calculation
            )

            # Calculate summary from ALL matching allocations
            total_budget = Decimal("0")
            total_allocated = Decimal("0")
            total_reserved = Decimal("0")
            total_available = Decimal("0")

            for allocation in all_allocations_for_summary:
                total_budget += allocation.total_budget
                total_allocated += allocation.allocated_amount
                total_reserved += allocation.reserved
                total_available += allocation.available_budget

            # Now fetch the paginated subset for display
            offset = (page - 1) * page_size
            allocations, total_count = await self._budget_repo.list_by_filters(
                account_id=account_id,
                fiscal_year=effective_fiscal_year,  # Use effective fiscal year (defaults to current)
                budget_type=budget_type,
                is_active=True,
                entity_id=department_id,
                search=search,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=page_size,
                offset=offset,
            )

            allocations_data: List[Dict[str, Any]] = []

            for allocation in allocations:
                project = allocation.aop_project
                department = allocation.department or (project.department_entity if project else None)

                allocations_data.append(
                    {
                        "id": str(allocation.id),
                        "department_id": str(allocation.department_id) if allocation.department_id else None,
                        "department_name": department.name if department else "N/A",
                        "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
                        "aop_project_name": project.name if project else "N/A",
                        "aop_project_no": project.project_no if project else None,
                        "fiscal_year": allocation.fiscal_year,
                        "budget_type": allocation.budget_type,
                        "total": float(allocation.total_budget),
                        "allocated_amount": float(allocation.allocated_amount),
                        "reserved": float(allocation.reserved),
                        "available_budget": float(allocation.available_budget),
                        "currency": allocation.currency or "INR",
                        "total_display": format_number(allocation.total_budget, "indian"),
                        "allocated_display": format_number(allocation.allocated_amount, "indian"),
                        "reserved_display": format_number(allocation.reserved, "indian"),
                        "available_display": format_number(allocation.available_budget, "indian"),
                        "allocated_percent": (
                            float(allocation.allocated_amount) / float(allocation.total_budget) * 100
                            if allocation.total_budget > 0
                            else 0
                        ),
                        "reserved_percent": (
                            float(allocation.reserved) / float(allocation.total_budget) * 100
                            if allocation.total_budget > 0
                            else 0
                        ),
                        "available_percent": (
                            float(allocation.available_budget) / float(allocation.total_budget) * 100
                            if allocation.total_budget > 0
                            else 0
                        ),
                    }
                )

            return ServiceResult.success_result(
                message=f"Retrieved {len(allocations_data)} budget allocations",
                data={
                    "allocations": allocations_data,
                    "total_count": total_count,
                    "summary": {
                        "total_budget": float(total_budget),
                        "total_allocated": float(total_allocated),
                        "total_reserved": float(total_reserved),
                        "total_available": float(total_available),
                        "total_budget_display": format_number(total_budget, "indian"),
                        "total_allocated_display": format_number(total_allocated, "indian"),
                        "total_reserved_display": format_number(total_reserved, "indian"),
                        "total_available_display": format_number(total_available, "indian"),
                    },
                },
            )

        except Exception as exc:  # pragma: no cover - defensive logging
            logger.error("Failed to fetch budget allocations", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget allocations: {exc}",
                errors=["FETCH_ERROR"],
            )

    async def get_budget_allocation(
        self,
        *,
        allocation_id: UUID,
        account_id: UUID,
    ) -> ServiceResult:
        try:
            allocation = await self._budget_repo.get_by_id_with_details(
                allocation_id=allocation_id,
                account_id=account_id,
            )

            if not allocation:
                return ServiceResult.error_result(
                    message="Budget allocation not found",
                    errors=["NOT_FOUND"],
                )

            project = allocation.aop_project
            department = allocation.department_entity or (project.department_entity if project else None)

            data = {
                "id": str(allocation.id),
                "department_id": str(allocation.department_id) if allocation.department_id else None,
                "department_name": department.name if department else None,
                "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
                "aop_project_name": project.name if project else None,
                "aop_project_no": project.project_no if project else None,
                "fiscal_year": allocation.fiscal_year,
                "budget_type": allocation.budget_type,
                "total": float(allocation.total),
                "allocated_amount": float(allocation.allocated_amount),
                "reserved": float(allocation.reserved),
                "available_budget": float(allocation.available_budget),
                "currency": allocation.currency or "INR",
                "created_at": allocation.created_at.isoformat() if allocation.created_at else None,
                "updated_at": allocation.updated_at.isoformat() if allocation.updated_at else None,
            }

            return ServiceResult.success_result(
                message="Budget allocation retrieved successfully",
                data=data,
            )

        except Exception as exc:  # pragma: no cover
            logger.error("Error fetching budget allocation", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget allocation: {exc}",
                errors=["FETCH_ERROR"],
            )

    async def list_budget_movements(
        self,
        *,
        account_id: UUID,
        proposal_id: Optional[UUID] = None,
        movement_type: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> ServiceResult:
        try:
            movements, total_count = await self._budget_movement_repo.list_movements(
                account_id=account_id,
                proposal_id=proposal_id,
                movement_type=movement_type,
                fiscal_year=fiscal_year,
                date_from=start_date,
                date_to=end_date,
                sort_by="performed_at",
                sort_order="desc",
                limit=limit,
                offset=offset,
            )

            movements_data = []
            for movement in movements:
                movements_data.append(
                    {
                        "id": str(movement.id),
                        "proposal_id": str(movement.proposal_id),
                        "proposal_no": movement.proposal.proposal_no if movement.proposal else None,
                        "movement_type": movement.movement_type,
                        "from_entity_type": movement.from_entity_type,
                        "from_entity_id": str(movement.from_entity_id) if movement.from_entity_id else None,
                        "from_entity_name": movement.from_entity_name,
                        "to_entity_type": movement.to_entity_type,
                        "to_entity_id": str(movement.to_entity_id) if movement.to_entity_id else None,
                        "to_entity_name": movement.to_entity_name,
                        "amount": float(movement.amount),
                        "currency": movement.currency,
                        "fiscal_year": movement.fiscal_year,
                        "before_allocated": float(movement.before_allocated) if movement.before_allocated else None,
                        "after_allocated": float(movement.after_allocated) if movement.after_allocated else None,
                        "before_reserved": float(movement.before_reserved) if movement.before_reserved else None,
                        "after_reserved": float(movement.after_reserved) if movement.after_reserved else None,
                        "before_available": float(movement.before_available) if movement.before_available else None,
                        "after_available": float(movement.after_available) if movement.after_available else None,
                        "reason": movement.reason,
                        "context": movement.context,
                        "performed_by": str(movement.performed_by),
                        "performed_by_name": movement.performer.full_name if movement.performer else None,
                        "performed_at": movement.performed_at.isoformat(),
                    }
                )

            return ServiceResult.success_result(
                message="Budget movements retrieved successfully",
                data={
                    "movements": movements_data,
                    "total_count": total_count,
                    "limit": limit,
                    "offset": offset,
                    "has_more": (offset + len(movements)) < total_count,
                },
            )

        except Exception as exc:  # pragma: no cover
            logger.error("Failed to fetch budget movements", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget movements: {exc}",
                errors=["FETCH_ERROR"],
            )

    async def get_budget_movement(
        self,
        *,
        movement_id: UUID,
        account_id: UUID,
    ) -> ServiceResult:
        try:
            movement = await self._budget_movement_repo.get_by_id_with_details(
                movement_id=movement_id,
                account_id=account_id,
            )

            if not movement:
                return ServiceResult.error_result(
                    message="Budget movement not found",
                    errors=["NOT_FOUND"],
                )

            data = {
                "id": str(movement.id),
                "proposal_id": str(movement.proposal_id),
                "proposal_no": movement.proposal.proposal_no if movement.proposal else None,
                "proposal_name": movement.proposal.name if movement.proposal else None,
                "movement_type": movement.movement_type,
                "from_entity_type": movement.from_entity_type,
                "from_entity_id": str(movement.from_entity_id) if movement.from_entity_id else None,
                "from_entity_name": movement.from_entity_name,
                "to_entity_type": movement.to_entity_type,
                "to_entity_id": str(movement.to_entity_id) if movement.to_entity_id else None,
                "to_entity_name": movement.to_entity_name,
                "amount": float(movement.amount),
                "currency": movement.currency,
                "fiscal_year": movement.fiscal_year,
                "before_allocated": float(movement.before_allocated) if movement.before_allocated else None,
                "after_allocated": float(movement.after_allocated) if movement.after_allocated else None,
                "before_reserved": float(movement.before_reserved) if movement.before_reserved else None,
                "after_reserved": float(movement.after_reserved) if movement.after_reserved else None,
                "before_available": float(movement.before_available) if movement.before_available else None,
                "after_available": float(movement.after_available) if movement.after_available else None,
                "reason": movement.reason,
                "context": movement.context,
                "performed_by": str(movement.performed_by),
                "performed_by_name": movement.performer.full_name if movement.performer else None,
                "performed_by_email": movement.performer.email if movement.performer else None,
                "performed_at": movement.performed_at.isoformat(),
            }

            return ServiceResult.success_result(
                message="Budget movement retrieved successfully",
                data=data,
            )

        except Exception as exc:  # pragma: no cover
            logger.error("Failed to fetch budget movement", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget movement: {exc}",
                errors=["FETCH_ERROR"],
            )

    async def check_budget_availability(
        self,
        *,
        department_id: UUID,
        fiscal_year: int,
        amount: Decimal,
    ) -> ServiceResult:
        try:
            available_budget = await self._budget_repo.get_department_available_budget(
                department_id=department_id,
                fiscal_year=fiscal_year,
            )

            shortfall = max(Decimal("0"), amount - available_budget)
            has_sufficient = shortfall == 0

            return ServiceResult.success_result(
                message="Budget check completed",
                data={
                    "has_sufficient": has_sufficient,
                    "required": float(amount),
                    "available": float(available_budget),
                    "shortfall": float(shortfall),
                    "fiscal_year": fiscal_year,
                    "department_id": str(department_id),
                },
            )

        except Exception as exc:  # pragma: no cover
            logger.error("Budget availability check failed", exc_info=True)
            return ServiceResult.error_result(
                message=f"Budget check failed: {exc}",
                errors=["BUDGET_CHECK_ERROR"],
            )

    async def check_proposal_budget(self, proposal_id: UUID) -> BudgetStatus:
        proposal = await self._proposal_repo.get_by_id(proposal_id)
        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        required_amount = proposal.amount
        fiscal_year = proposal.fiscal_year

        if proposal.department_id:
            available_amount = await self._calculate_department_budget_from_aop(
                department_id=proposal.department_id,
                fiscal_year=fiscal_year,
            )
        else:
            logger.warning("Account-level budget check not yet implemented")
            available_amount = Decimal(0)

        shortfall = max(Decimal(0), required_amount - available_amount)

        return BudgetStatus(
            required=required_amount,
            available=available_amount,
            shortfall=shortfall,
            has_sufficient=(shortfall == 0),
            fiscal_year=fiscal_year,
            department_id=proposal.department_id,
        )

    async def validate_budget_sufficient(self, proposal_id: UUID) -> bool:
        status = await self.check_proposal_budget(proposal_id)
        return status.has_sufficient

    async def find_budget_allocation_by_filters(
        self,
        *,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        aop_project_id: Optional[UUID] = None,
        budget_type: Optional[str] = None,
    ) -> ServiceResult:
        """
        Find a budget allocation matching the given filters.

        This method provides a migration path from the old BudgetService.get_budget_allocation()
        by accepting the same filter parameters.

        Args:
            account_id: Account ID (required)
            workspace_id: Workspace ID (optional)
            department_id: Department ID (optional)
            fiscal_year: Fiscal year (optional)
            aop_project_id: AOP Project ID (optional)
            budget_type: Budget type like 'capex', 'opex' (optional, defaults to 'capex')

        Returns:
            ServiceResult with budget allocation data or error
        """
        try:
            # Build filter kwargs
            filter_kwargs = {
                "account_id": account_id,
                "is_active": True,
                "budget_type": budget_type or "capex",
            }

            if workspace_id is not None:
                filter_kwargs["workspace_id"] = workspace_id
            if department_id is not None:
                filter_kwargs["entity_id"] = department_id
            if fiscal_year is not None:
                filter_kwargs["fiscal_year"] = fiscal_year
            if aop_project_id is not None:
                filter_kwargs["aop_project_id"] = aop_project_id

            # Query for allocation using repository
            allocations, _ = await self._budget_repo.list_by_filters(
                **filter_kwargs,
                limit=1,
                offset=0,
            )

            if not allocations:
                return ServiceResult.not_found_result(
                    message="Budget allocation not found",
                    data={"filters": {k: str(v) for k, v in filter_kwargs.items()}}
                )

            allocation = allocations[0]
            project = allocation.aop_project
            department = allocation.department or (project.department_entity if project else None)

            # Return allocation data
            return ServiceResult.success_result(
                message="Budget allocation retrieved successfully",
                data={
                    "id": str(allocation.id),
                    "account_id": str(allocation.account_id),
                    "workspace_id": str(allocation.workspace_id) if allocation.workspace_id else None,
                    "department_id": str(allocation.department_id) if allocation.department_id else None,
                    "department_name": department.name if department else None,
                    "fiscal_year": allocation.fiscal_year,
                    "budget_type": allocation.budget_type,
                    "total_budget": float(allocation.total_budget),
                    "allocated_amount": float(allocation.allocated_amount or 0),
                    "reserved": float(allocation.reserved or 0),
                    "available_budget": float(allocation.available_budget),
                    "currency": allocation.currency or "INR",
                    "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
                    "aop_project_name": project.name if project else None,
                }
            )

        except Exception as exc:
            logger.error(f"Failed to find budget allocation: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to find budget allocation: {exc}",
                errors=["UNEXPECTED_ERROR", str(exc)]
            )

    async def _calculate_department_budget_from_aop(
        self,
        *,
        department_id: UUID,
        fiscal_year: int,
    ) -> Decimal:
        """
        Calculate available budget for a department from AOPProjectYear (source of truth).
        Available = planned - allocated - reserved (excludes actuals).
        """
        available_budget = await self._aop_year_repo.sum_available_budget(
            department_id=department_id,
            fiscal_year=fiscal_year,
        )
        return Decimal(str(available_budget))
