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
from core_platform.utils.fiscal_year import get_current_fiscal_year
from core_platform.utils.currency_utils import to_display, format_inr_cr_l
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.repositories.finance.capex import (
    CapExProposalRepository,
    AOPProjectRepository,
    AOPProjectYearRepository,
    CapExBudgetMovementRepository,
)
from core_platform.exceptions import ResourceNotFoundException

logger = logging.getLogger(__name__)


def _format_lacs(value: Decimal, currency: str = "INR") -> str:
    """Format budget amount for API display (Indian ₹10Cr58L when applicable).

    DB stores INR amounts in lakhs; column `currency` is often ISO ``INR``, which must not be
    passed to ``to_absolute`` as absolute rupees. Use default LACS (``currency_unit=None``).
    """
    cu = (currency or "").strip().upper()
    if cu in ("INR", ""):
        cu = None
    return format_inr_cr_l(value, currency_unit=cu)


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
        department_ids: Optional[List[UUID]] = None,
        budget_type: str = "capex",
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 100,
        sort_by: str = "department_id",
        sort_order: str = "asc",
    ) -> ServiceResult:
        try:
            # If fiscal_year is None, fetch ALL years and aggregate by project
            # If fiscal_year is provided, filter to that specific year (legacy behavior)
            fetch_all_years = fiscal_year is None

            logger.info(
                "Fetching budget allocations",
                extra={
                    "account_id": str(account_id),
                    "fiscal_year": fiscal_year,
                    "fetch_all_years": fetch_all_years,
                    "department_id": str(department_id) if department_id else None,
                    "department_ids_count": len(department_ids) if department_ids else 0,
                    "budget_type": budget_type,
                    "search": search,
                    "page": page,
                    "page_size": page_size,
                },
            )

            # Fetch ALL allocations matching filters (without fiscal_year filter if fetching all years)
            # Use department_ids for multi-dept consolidated view, else single department_id
            all_allocations, _ = await self._budget_repo.list_by_filters(
                account_id=account_id,
                fiscal_year=fiscal_year,  # None = all years, specific year = filter
                budget_type=budget_type,
                is_active=True,
                department_id=department_id,
                department_ids=department_ids,
                search=search,
                limit=10000,  # High limit to get all matching records
                offset=0,
            )

            if fetch_all_years:
                # Group allocations by project and aggregate across all fiscal years
                return await self._aggregate_allocations_by_project(
                    allocations=all_allocations,
                    page=page,
                    page_size=page_size,
                    sort_by=sort_by,
                    sort_order=sort_order,
                )
            else:
                # Legacy behavior: return allocations for single fiscal year
                return self._build_single_year_response(
                    allocations=all_allocations,
                    page=page,
                    page_size=page_size,
                )

        except Exception as exc:  # pragma: no cover - defensive logging
            logger.error("Failed to fetch budget allocations", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch budget allocations: {exc}",
                errors=["FETCH_ERROR"],
            )

    async def _aggregate_allocations_by_project(
        self,
        allocations: List,
        page: int,
        page_size: int,
        sort_by: str,
        sort_order: str,
    ) -> ServiceResult:
        """
        Aggregate allocations by project across all fiscal years.
        Returns total budget + per-year breakdown for each project.
        """
        # Group by project
        project_data: Dict[str, Dict[str, Any]] = {}
        all_fiscal_years: set = set()

        def _fy_bucket() -> Dict[str, Decimal]:
            return {
                "budget": Decimal("0"),
                "allocated": Decimal("0"),
                "reserved": Decimal("0"),
                "available": Decimal("0"),
            }

        grand_aop_budget = Decimal("0")
        grand_aop_allocated = Decimal("0")
        grand_aop_reserved = Decimal("0")
        grand_aop_available = Decimal("0")
        grand_non_budget = Decimal("0")
        grand_non_allocated = Decimal("0")
        grand_non_reserved = Decimal("0")
        grand_non_available = Decimal("0")
        fy_aop_totals: Dict[int, Dict[str, Decimal]] = {}
        fy_non_totals: Dict[int, Dict[str, Decimal]] = {}

        for allocation in allocations:
            project = allocation.aop_project
            department = allocation.department or (project.department_entity if project else None)
            project_id = str(allocation.aop_project_id) if allocation.aop_project_id else str(allocation.id)
            fy = allocation.fiscal_year
            is_aop_linked = allocation.aop_project_id is not None

            all_fiscal_years.add(fy)

            if is_aop_linked:
                grand_aop_budget += allocation.total_budget
                grand_aop_allocated += allocation.allocated_amount
                grand_aop_reserved += allocation.reserved
                grand_aop_available += allocation.available_budget
                if fy not in fy_aop_totals:
                    fy_aop_totals[fy] = _fy_bucket()
                fy_aop_totals[fy]["budget"] += allocation.total_budget
                fy_aop_totals[fy]["allocated"] += allocation.allocated_amount
                fy_aop_totals[fy]["reserved"] += allocation.reserved
                fy_aop_totals[fy]["available"] += allocation.available_budget
            else:
                grand_non_budget += allocation.total_budget
                grand_non_allocated += allocation.allocated_amount
                grand_non_reserved += allocation.reserved
                grand_non_available += allocation.available_budget
                if fy not in fy_non_totals:
                    fy_non_totals[fy] = _fy_bucket()
                fy_non_totals[fy]["budget"] += allocation.total_budget
                fy_non_totals[fy]["allocated"] += allocation.allocated_amount
                fy_non_totals[fy]["reserved"] += allocation.reserved
                fy_non_totals[fy]["available"] += allocation.available_budget

            if project_id not in project_data:
                project_data[project_id] = {
                    "id": project_id,
                    "department_id": str(allocation.department_id) if allocation.department_id else None,
                    "department_name": department.name if department else "N/A",
                    "project_no": project.project_no if project else None,
                    "project_name": project.name if project else "N/A",
                    "budget_type": allocation.budget_type,
                    "currency": allocation.currency or "INR",
                    # Aggregated totals across all years
                    "total_budget": Decimal("0"),
                    "total_allocated": Decimal("0"),
                    "total_reserved": Decimal("0"),
                    "total_available": Decimal("0"),
                    # Per-year breakdown
                    "years": {},
                }

            # Add to aggregated totals
            project_data[project_id]["total_budget"] += allocation.total_budget
            project_data[project_id]["total_allocated"] += allocation.allocated_amount
            project_data[project_id]["total_reserved"] += allocation.reserved
            project_data[project_id]["total_available"] += allocation.available_budget

            # Add year-specific data
            project_data[project_id]["years"][fy] = {
                "budget": float(allocation.total_budget),
                "allocated": float(allocation.allocated_amount),
                "reserved": float(allocation.reserved),
                "available": float(allocation.available_budget),
                "budget_display": _format_lacs(allocation.total_budget, allocation.currency or "INR"),
                "allocated_display": _format_lacs(allocation.allocated_amount, allocation.currency or "INR"),
                "reserved_display": _format_lacs(allocation.reserved, allocation.currency or "INR"),
                "available_display": _format_lacs(allocation.available_budget, allocation.currency or "INR"),
            }

        # Calculate grand totals for summary (all years combined)
        grand_total_budget = Decimal("0")
        grand_total_allocated = Decimal("0")
        grand_total_reserved = Decimal("0")
        grand_total_available = Decimal("0")

        # Calculate per-FY totals for summary.by_fiscal_year
        fy_totals: Dict[int, Dict[str, Decimal]] = {
            fy: {"budget": Decimal("0"), "allocated": Decimal("0"), "reserved": Decimal("0"), "available": Decimal("0")}
            for fy in all_fiscal_years
        }

        # Convert to list and add display fields
        allocations_list: List[Dict[str, Any]] = []
        for proj_id, data in project_data.items():
            grand_total_budget += data["total_budget"]
            grand_total_allocated += data["total_allocated"]
            grand_total_reserved += data["total_reserved"]
            grand_total_available += data["total_available"]

            # Accumulate per-FY totals from each project's years
            for fy, year_data in data["years"].items():
                if fy in fy_totals:
                    fy_totals[fy]["budget"] += Decimal(str(year_data["budget"]))
                    fy_totals[fy]["allocated"] += Decimal(str(year_data["allocated"]))
                    fy_totals[fy]["reserved"] += Decimal(str(year_data["reserved"]))
                    fy_totals[fy]["available"] += Decimal(str(year_data["available"]))

            allocations_list.append({
                "id": data["id"],
                "department_id": data["department_id"],
                "department_name": data["department_name"],
                "project_no": data["project_no"],
                "project_name": data["project_name"],
                "budget_type": data["budget_type"],
                "currency": data["currency"],
                # Aggregated totals
                "total_budget": float(data["total_budget"]),
                "total_allocated": float(data["total_allocated"]),
                "total_reserved": float(data["total_reserved"]),
                "total_available": float(data["total_available"]),
                "total_budget_display": _format_lacs(data["total_budget"]),
                "total_allocated_display": _format_lacs(data["total_allocated"]),
                "total_reserved_display": _format_lacs(data["total_reserved"]),
                "total_available_display": _format_lacs(data["total_available"]),
                # Per-year breakdown
                "years": data["years"],
            })

        # Build per-FY summary with display values (+ AOP-linked vs non-project split)
        summary_by_fiscal_year: Dict[int, Dict[str, Any]] = {}
        for fy, totals in fy_totals.items():
            aop = fy_aop_totals.get(fy) or _fy_bucket()
            non = fy_non_totals.get(fy) or _fy_bucket()
            summary_by_fiscal_year[fy] = {
                "total_budget": float(totals["budget"]),
                "total_allocated": float(totals["allocated"]),
                "total_reserved": float(totals["reserved"]),
                "total_available": float(totals["available"]),
                "total_budget_display": _format_lacs(totals["budget"]),
                "total_allocated_display": _format_lacs(totals["allocated"]),
                "total_reserved_display": _format_lacs(totals["reserved"]),
                "total_available_display": _format_lacs(totals["available"]),
                "total_budget_aop_projects": float(aop["budget"]),
                "total_allocated_aop_projects": float(aop["allocated"]),
                "total_reserved_aop_projects": float(aop["reserved"]),
                "total_available_aop_projects": float(aop["available"]),
                "total_budget_aop_projects_display": _format_lacs(aop["budget"]),
                "total_allocated_aop_projects_display": _format_lacs(aop["allocated"]),
                "total_reserved_aop_projects_display": _format_lacs(aop["reserved"]),
                "total_available_aop_projects_display": _format_lacs(aop["available"]),
                "total_budget_non_project": float(non["budget"]),
                "total_allocated_non_project": float(non["allocated"]),
                "total_reserved_non_project": float(non["reserved"]),
                "total_available_non_project": float(non["available"]),
                "total_budget_non_project_display": _format_lacs(non["budget"]),
                "total_allocated_non_project_display": _format_lacs(non["allocated"]),
                "total_reserved_non_project_display": _format_lacs(non["reserved"]),
                "total_available_non_project_display": _format_lacs(non["available"]),
            }

        # Sort
        if sort_by in ("project_no", "project_name", "department_name"):
            allocations_list.sort(
                key=lambda x: x.get(sort_by) or "",
                reverse=(sort_order == "desc")
            )
        elif sort_by in ("total_budget", "total_allocated", "total_reserved", "total_available"):
            allocations_list.sort(
                key=lambda x: x.get(sort_by, 0),
                reverse=(sort_order == "desc")
            )

        # Paginate
        total_count = len(allocations_list)
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated = allocations_list[start_idx:end_idx]

        return ServiceResult.success_result(
            message=f"Retrieved {len(paginated)} budget allocations (aggregated across all years)",
            data={
                "allocations": paginated,
                "total_count": total_count,
                "fiscal_years": sorted(all_fiscal_years),
                "summary": {
                    # INR CapEx: numeric amounts are stored in lakhs (see BudgetAllocation entity).
                    "amount_unit": "LACS",
                    # All years aggregated
                    "total_budget": float(grand_total_budget),
                    "total_allocated": float(grand_total_allocated),
                    "total_reserved": float(grand_total_reserved),
                    "total_available": float(grand_total_available),
                    "total_budget_display": _format_lacs(grand_total_budget),
                    "total_allocated_display": _format_lacs(grand_total_allocated),
                    "total_reserved_display": _format_lacs(grand_total_reserved),
                    "total_available_display": _format_lacs(grand_total_available),
                    # Split: rows linked to an AOP project vs department / playbook-only pool
                    "total_budget_aop_projects": float(grand_aop_budget),
                    "total_allocated_aop_projects": float(grand_aop_allocated),
                    "total_reserved_aop_projects": float(grand_aop_reserved),
                    "total_available_aop_projects": float(grand_aop_available),
                    "total_budget_aop_projects_display": _format_lacs(grand_aop_budget),
                    "total_allocated_aop_projects_display": _format_lacs(grand_aop_allocated),
                    "total_reserved_aop_projects_display": _format_lacs(grand_aop_reserved),
                    "total_available_aop_projects_display": _format_lacs(grand_aop_available),
                    "total_budget_non_project": float(grand_non_budget),
                    "total_allocated_non_project": float(grand_non_allocated),
                    "total_reserved_non_project": float(grand_non_reserved),
                    "total_available_non_project": float(grand_non_available),
                    "total_budget_non_project_display": _format_lacs(grand_non_budget),
                    "total_allocated_non_project_display": _format_lacs(grand_non_allocated),
                    "total_reserved_non_project_display": _format_lacs(grand_non_reserved),
                    "total_available_non_project_display": _format_lacs(grand_non_available),
                    # Per-FY breakdown for summary cards
                    "by_fiscal_year": summary_by_fiscal_year,
                },
            },
        )

    def _build_single_year_response(
        self,
        allocations: List,
        page: int,
        page_size: int,
    ) -> ServiceResult:
        """Build response for single fiscal year (legacy behavior)."""
        # Calculate summary from ALL matching allocations
        total_budget = Decimal("0")
        total_allocated = Decimal("0")
        total_reserved = Decimal("0")
        total_available = Decimal("0")
        aop_budget = Decimal("0")
        aop_allocated = Decimal("0")
        aop_reserved = Decimal("0")
        aop_available = Decimal("0")
        non_budget = Decimal("0")
        non_allocated = Decimal("0")
        non_reserved = Decimal("0")
        non_available = Decimal("0")

        for allocation in allocations:
            total_budget += allocation.total_budget
            total_allocated += allocation.allocated_amount
            total_reserved += allocation.reserved
            total_available += allocation.available_budget
            if allocation.aop_project_id is not None:
                aop_budget += allocation.total_budget
                aop_allocated += allocation.allocated_amount
                aop_reserved += allocation.reserved
                aop_available += allocation.available_budget
            else:
                non_budget += allocation.total_budget
                non_allocated += allocation.allocated_amount
                non_reserved += allocation.reserved
                non_available += allocation.available_budget

        # Paginate
        total_count = len(allocations)
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated = allocations[start_idx:end_idx]

        allocations_data: List[Dict[str, Any]] = []
        for allocation in paginated:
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
                    "total_display": _format_lacs(allocation.total_budget, allocation.currency or "INR"),
                    "allocated_display": _format_lacs(allocation.allocated_amount, allocation.currency or "INR"),
                    "reserved_display": _format_lacs(allocation.reserved, allocation.currency or "INR"),
                    "available_display": _format_lacs(allocation.available_budget, allocation.currency or "INR"),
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

        fy = allocations[0].fiscal_year if allocations else None
        summary_by_fiscal_year: Dict[int, Dict[str, Any]] = {}
        if fy is not None:
            summary_by_fiscal_year[fy] = {
                "total_budget": float(total_budget),
                "total_allocated": float(total_allocated),
                "total_reserved": float(total_reserved),
                "total_available": float(total_available),
                "total_budget_display": _format_lacs(total_budget),
                "total_allocated_display": _format_lacs(total_allocated),
                "total_reserved_display": _format_lacs(total_reserved),
                "total_available_display": _format_lacs(total_available),
                "total_budget_aop_projects": float(aop_budget),
                "total_allocated_aop_projects": float(aop_allocated),
                "total_reserved_aop_projects": float(aop_reserved),
                "total_available_aop_projects": float(aop_available),
                "total_budget_aop_projects_display": _format_lacs(aop_budget),
                "total_allocated_aop_projects_display": _format_lacs(aop_allocated),
                "total_reserved_aop_projects_display": _format_lacs(aop_reserved),
                "total_available_aop_projects_display": _format_lacs(aop_available),
                "total_budget_non_project": float(non_budget),
                "total_allocated_non_project": float(non_allocated),
                "total_reserved_non_project": float(non_reserved),
                "total_available_non_project": float(non_available),
                "total_budget_non_project_display": _format_lacs(non_budget),
                "total_allocated_non_project_display": _format_lacs(non_allocated),
                "total_reserved_non_project_display": _format_lacs(non_reserved),
                "total_available_non_project_display": _format_lacs(non_available),
            }

        return ServiceResult.success_result(
            message=f"Retrieved {len(allocations_data)} budget allocations",
            data={
                "allocations": allocations_data,
                "total_count": total_count,
                "summary": {
                    "amount_unit": "LACS",
                    "total_budget": float(total_budget),
                    "total_allocated": float(total_allocated),
                    "total_reserved": float(total_reserved),
                    "total_available": float(total_available),
                    "total_budget_display": _format_lacs(total_budget),
                    "total_allocated_display": _format_lacs(total_allocated),
                    "total_reserved_display": _format_lacs(total_reserved),
                    "total_available_display": _format_lacs(total_available),
                    "total_budget_aop_projects": float(aop_budget),
                    "total_allocated_aop_projects": float(aop_allocated),
                    "total_reserved_aop_projects": float(aop_reserved),
                    "total_available_aop_projects": float(aop_available),
                    "total_budget_aop_projects_display": _format_lacs(aop_budget),
                    "total_allocated_aop_projects_display": _format_lacs(aop_allocated),
                    "total_reserved_aop_projects_display": _format_lacs(aop_reserved),
                    "total_available_aop_projects_display": _format_lacs(aop_available),
                    "total_budget_non_project": float(non_budget),
                    "total_allocated_non_project": float(non_allocated),
                    "total_reserved_non_project": float(non_reserved),
                    "total_available_non_project": float(non_available),
                    "total_budget_non_project_display": _format_lacs(non_budget),
                    "total_allocated_non_project_display": _format_lacs(non_allocated),
                    "total_reserved_non_project_display": _format_lacs(non_reserved),
                    "total_available_non_project_display": _format_lacs(non_available),
                    "by_fiscal_year": summary_by_fiscal_year,
                },
            },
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
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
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
                department_id=department_id,
                department_ids=department_ids,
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
        aop_project_id: Optional[UUID] = None,
    ) -> ServiceResult:
        try:
            # Use AOPProjectYear as source of truth for budgeted projects
            # Available = planned - allocated - reserved (excludes actuals)
            if aop_project_id:
                # Check budget for specific project
                available_budget = await self._calculate_project_budget_from_aop(
                    aop_project_id=aop_project_id,
                    fiscal_year=fiscal_year,
                )
            else:
                # Check budget across all projects in department
                available_budget = await self._calculate_department_budget_from_aop(
                    department_id=department_id,
                    fiscal_year=fiscal_year,
                )

            shortfall = max(Decimal("0"), amount - available_budget)
            has_sufficient = shortfall == 0

            required_display = _format_lacs(amount)
            available_display = _format_lacs(available_budget)
            shortfall_display = _format_lacs(shortfall)

            return ServiceResult.success_result(
                message="Budget check completed",
                data={
                    "has_sufficient": has_sufficient,
                    "required": float(amount),
                    "required_display": required_display,
                    "available": float(available_budget),
                    "available_display": available_display,
                    "shortfall": float(shortfall),
                    "shortfall_display": shortfall_display,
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
                filter_kwargs["department_id"] = department_id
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

    async def find_aop_project_year(
        self,
        aop_project_id: UUID,
        fiscal_year: int,
    ) -> ServiceResult:
        """
        Find AOPProjectYear by project ID and fiscal year.

        This is the source of truth for budgeted proposals.

        Args:
            aop_project_id: AOP Project ID
            fiscal_year: Fiscal year

        Returns:
            ServiceResult with AOPProjectYear data or error
        """
        try:
            aop_year = await self._aop_year_repo.find_by_project_and_year(
                project_id=aop_project_id,
                fiscal_year=fiscal_year,
            )

            if not aop_year:
                return ServiceResult.not_found_result(
                    message=f"AOPProjectYear not found for project {aop_project_id} and fiscal year {fiscal_year}",
                    data={
                        "aop_project_id": str(aop_project_id),
                        "fiscal_year": fiscal_year,
                    }
                )

            return ServiceResult.success_result(
                message="AOPProjectYear retrieved successfully",
                data={
                    "id": str(aop_year.id),
                    "project_id": str(aop_year.project_id),
                    "fiscal_year": aop_year.fiscal_year,
                    "planned": float(aop_year.planned or 0),
                    "allocated_amount": float(aop_year.allocated_amount or 0),
                    "reserved_amount": float(aop_year.reserved_amount or 0),
                    "available_amount": float(aop_year.available_amount),
                    "actuals_till_date": float(aop_year.actuals_till_date or 0),
                    "estimate": float(aop_year.estimate or 0),
                }
            )

        except Exception as exc:
            logger.error(f"Failed to find AOPProjectYear: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to find AOPProjectYear: {exc}",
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
        Returns value in lacs (display unit).
        """
        available_budget_abs = await self._aop_year_repo.sum_available_budget(
            department_id=department_id,
            fiscal_year=fiscal_year,
        )
        return to_display(Decimal(str(available_budget_abs)), "LACS")

    async def _calculate_project_budget_from_aop(
        self,
        *,
        aop_project_id: UUID,
        fiscal_year: int,
    ) -> Decimal:
        """
        Calculate available budget for a specific project from AOPProjectYear (source of truth).
        Available = planned - allocated - reserved (excludes actuals).
        Returns value in lacs (display unit).
        """
        aop_year = await self._aop_year_repo.find_by_project_and_year(
            project_id=aop_project_id,
            fiscal_year=fiscal_year,
        )

        if not aop_year:
            return Decimal('0')

        return to_display(aop_year.available_amount, "LACS")

    async def get_project_budget_info(
        self,
        *,
        account_id: UUID,
        workspace_id: Optional[UUID],
        fiscal_year: Optional[int] = None,
        project_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
        restrict_to_department_ids: Optional[List[UUID]] = None,
        category: Optional[str] = None,
    ) -> ServiceResult:
        """
        Get budget information for project(s).

        Returns budget info for:
        - Single project if project_id is provided
        - Multiple projects if department_id or category is provided

        Uses AOPProjectYear as source of truth for current fiscal year data.
        Available = planned - allocated - reserved (excludes actuals).

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace UUID
            fiscal_year: Fiscal year (defaults to current fiscal year)
            project_id: Single project ID (for single project query)
            department_id: Department ID (for filtering multiple projects; wins over department_ids)
            department_ids: Scope to these departments when department_id is None (empty list = no rows)
            restrict_to_department_ids: When set (non-admin), single-project path requires project.department_id in this list
            category: Category filter (for filtering multiple projects)

        Returns:
            ServiceResult with budget info:
            - Single project: dict with project_id, total_budget, current_year data
            - Multiple projects: list of dicts
        """
        try:
            # Default to current fiscal year if not provided
            if fiscal_year is None:
                fiscal_year = get_current_fiscal_year()

            # Determine if single or multiple project query
            if project_id:
                # Single project query
                project = await self._aop_project_repo.find_by_id(
                    project_id=project_id,
                    account_id=account_id
                )

                if not project:
                    return ServiceResult.error_result(
                        message=f"Project {project_id} not found",
                        errors=["PROJECT_NOT_FOUND"]
                    )

                if restrict_to_department_ids is not None:
                    if (
                        project.department_id is None
                        or project.department_id not in restrict_to_department_ids
                    ):
                        return ServiceResult.error_result(
                            message=f"Project {project_id} not found",
                            errors=["PROJECT_NOT_FOUND"]
                        )

                # Check workspace filter if provided
                if workspace_id and project.workspace_id != workspace_id:
                    return ServiceResult.error_result(
                        message="Project not found in specified workspace",
                        errors=["PROJECT_NOT_FOUND"]
                    )

                budget_info = await self._build_project_budget_info(
                    project=project,
                    fiscal_year=fiscal_year
                )

                return ServiceResult.success_result(
                    message="Project budget info retrieved",
                    data=budget_info
                )

            else:
                # Multiple projects query - use repository list method (same dept precedence as list_projects)
                dept_ids_arg = department_ids if department_id is None else None
                projects = await self._aop_project_repo.list_by_account(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    dept_id=department_id,
                    dept_ids=dept_ids_arg,
                    project_type=category,  # category maps to project_type
                    limit=1000,  # Large limit for now
                    offset=0
                )

                budget_info_list = []
                for project in projects:
                    budget_info = await self._build_project_budget_info(
                        project=project,
                        fiscal_year=fiscal_year
                    )
                    budget_info_list.append(budget_info)

                return ServiceResult.success_result(
                    message=f"Retrieved budget info for {len(budget_info_list)} projects",
                    data=budget_info_list
                )

        except Exception as exc:
            logger.error("Failed to get project budget info", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get project budget info: {exc}",
                errors=["BUDGET_INFO_ERROR"]
            )

    async def _build_project_budget_info(
        self,
        project: Any,  # AOPProject entity
        fiscal_year: int
    ) -> Dict[str, Any]:
        """
        Build budget info dict for a single project.

        Args:
            project: AOPProject entity (with years loaded)
            fiscal_year: Fiscal year to get current year data for

        Returns:
            Dict with project budget information
        """
        # Calculate total budget from all years (AOPProjectYear stores absolute rupees)
        total_budget_abs = Decimal('0')
        if project.years:
            total_budget_abs = sum(
                Decimal(str(year.planned or 0))
                for year in project.years
            )
        total_budget_lacs = to_display(total_budget_abs, "LACS")

        current_year_data = None
        if project.years:
            current_year = next(
                (year for year in project.years if year.fiscal_year == fiscal_year),
                None
            )

            if current_year:
                planned_abs = Decimal(str(current_year.planned or 0))
                allocated_abs = Decimal(str(current_year.allocated_amount or 0))
                reserved_abs = Decimal(str(current_year.reserved_amount or 0))
                available_abs = planned_abs - allocated_abs - reserved_abs
                committed_abs = allocated_abs + reserved_abs

                planned = to_display(planned_abs, "LACS")
                allocated = to_display(allocated_abs, "LACS")
                reserved = to_display(reserved_abs, "LACS")
                available = to_display(available_abs, "LACS")
                committed = to_display(committed_abs, "LACS")

                current_year_data = {
                    "planned": float(planned),
                    "planned_display": _format_lacs(planned),
                    "available": float(available),
                    "available_display": _format_lacs(available),
                    "allocated": float(allocated),
                    "allocated_display": _format_lacs(allocated),
                    "reserved": float(reserved),
                    "reserved_display": _format_lacs(reserved),
                    "committed": float(committed),
                    "committed_display": _format_lacs(committed),
                }

        if not current_year_data:
            zero = _format_lacs(Decimal('0'))
            current_year_data = {
                "planned": 0.0,
                "planned_display": zero,
                "available": 0.0,
                "available_display": zero,
                "allocated": 0.0,
                "allocated_display": zero,
                "reserved": 0.0,
                "reserved_display": zero,
                "committed": 0.0,
                "committed_display": zero,
            }

        return {
            "project_id": str(project.id),
            "total_budget": float(total_budget_lacs),
            "total_budget_display": _format_lacs(total_budget_lacs),
            "current_fiscal_year": fiscal_year,
            "current_year": current_year_data
        }
