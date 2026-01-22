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
    """Concrete adapter for AOP project-year operations.

    After budget tracking refactoring (migration 983538b9bdbf),
    reserved_amount and allocated_amount are computed from budget_allocations
    via database view. This adapter now only handles AOP import synchronization.
    """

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
