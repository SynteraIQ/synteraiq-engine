"""Adapters that provide port implementations for budget services."""

from __future__ import annotations

from decimal import Decimal
from typing import Optional, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from .interfaces import AOPProjectPort
from core_platform.repositories.finance.capex.aop import AOPProjectYearRepository
from core_platform.entities.finance.capex.aop_project import AOPProjectYear
from core_platform.exceptions import ResourceNotFoundException
from core_platform.utils.logging import get_logger


logger = get_logger(__name__)


class AOPProjectPortAdapter(AOPProjectPort):
    """Concrete adapter that mutates AOP project-year aggregates."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        year_repo: Optional[AOPProjectYearRepository] = None,
    ) -> None:
        self.session = session
        self.year_repo = year_repo or AOPProjectYearRepository(session)

    async def _get_project_year(self, project_id: UUID, fiscal_year: int) -> AOPProjectYear:
        project_year = await self.year_repo.find_by_project_and_year(
            project_id=project_id,
            fiscal_year=fiscal_year,
        )

        if not project_year:
            raise ResourceNotFoundException(
                f"AOP project {project_id} has no year record for FY {fiscal_year}"
            )

        return project_year

    @staticmethod
    def _clamp_non_negative(value: Decimal) -> Decimal:
        return value if value >= Decimal("0") else Decimal("0")

    async def adjust_reserved_amount(
        self,
        project_id: UUID,
        fiscal_year: int,
        delta: Decimal,
    ) -> AOPProjectYear:
        """
        DEPRECATED: This method is no longer needed after budget tracking refactoring.

        reserved_amount is now computed from budget_allocations table via the
        aop_project_years_with_budget database view. Direct updates to aop_project_years
        table are no longer required.

        Migration: 983538b9bdbf_add_budget_allocations_performance_indexes.py
        View: aop_project_years_with_budget
        Entity: AOPProjectYearView

        This method is kept for backwards compatibility during transition period.
        All callers have been removed in the budget tracking refactoring.
        """
        logger.warning(
            "adjust_reserved_amount() is DEPRECATED - reserved_amount is now computed from budget_allocations view",
            extra={
                "project_id": str(project_id),
                "fiscal_year": fiscal_year,
                "delta": str(delta),
            }
        )

        # NO-OP: reserved_amount is now computed, not stored
        # Return project year without modification
        project_year = await self._get_project_year(project_id, fiscal_year)
        return project_year

    async def adjust_allocated_amount(
        self,
        project_id: UUID,
        fiscal_year: int,
        delta: Decimal,
    ) -> AOPProjectYear:
        """
        DEPRECATED: This method is no longer needed after budget tracking refactoring.

        allocated_amount is now computed from budget_allocations table via the
        aop_project_years_with_budget database view. Direct updates to aop_project_years
        table are no longer required.

        Migration: 983538b9bdbf_add_budget_allocations_performance_indexes.py
        View: aop_project_years_with_budget
        Entity: AOPProjectYearView

        This method is kept for backwards compatibility during transition period.
        All callers have been removed in the budget tracking refactoring.
        """
        logger.warning(
            "adjust_allocated_amount() is DEPRECATED - allocated_amount is now computed from budget_allocations view",
            extra={
                "project_id": str(project_id),
                "fiscal_year": fiscal_year,
                "delta": str(delta),
            }
        )

        # NO-OP: allocated_amount is now computed, not stored
        # Return project year without modification
        project_year = await self._get_project_year(project_id, fiscal_year)
        return project_year

    async def refresh_from_import(
        self,
        project_id: UUID,
        fiscal_year: int,
        planned: Decimal,
        approved: Decimal,
        metadata: Optional[dict[str, Any]] = None,
    ) -> AOPProjectYear:
        project_year = await self._get_project_year(project_id, fiscal_year)

        project_year.planned = Decimal(str(planned))
        project_year.approved = Decimal(str(approved))

        if metadata:
            for key, value in metadata.items():
                setattr(project_year, key, value)

        logger.debug(
            "Refreshed AOP project year from import",
            extra={
                "project_id": str(project_id),
                "fiscal_year": fiscal_year,
                "planned": str(project_year.planned),
                "approved": str(project_year.approved),
            },
        )

        return project_year
