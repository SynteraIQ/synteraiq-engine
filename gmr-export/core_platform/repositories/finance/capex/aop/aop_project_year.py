"""
AOP Project Year Repository

Data access layer for AOP Project Year entities.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy import select, and_, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from core_platform.entities.finance.capex import AOPProjectYear
from core_platform.repositories.base_repository import BaseRepository

class AOPProjectYearRepository(BaseRepository[AOPProjectYear]):
    """Repository for AOP Project Year data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(AOPProjectYear, session)

    # create method inherited from BaseRepository

    # bulk_create method inherited from BaseRepository

    async def find_by_id(self, year_id: UUID) -> Optional[AOPProjectYear]:
        """
        Fetch year record by ID.

        Args:
            year_id: Year record UUID

        Returns:
            AOPProjectYear if found, None otherwise
        """
        stmt = select(AOPProjectYear).where(
            and_(
                AOPProjectYear.id == year_id
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_project_and_year(
        self,
        project_id: UUID,
        fiscal_year: int
    ) -> Optional[AOPProjectYear]:
        """
        Fetch a single year row for a project.

        Args:
            project_id: Project UUID
            fiscal_year: Fiscal year (e.g., 2025)

        Returns:
            AOPProjectYear if found, None otherwise
        """
        stmt = select(AOPProjectYear).where(
            and_(
                AOPProjectYear.project_id == project_id,
                AOPProjectYear.fiscal_year == fiscal_year
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_project(
        self,
        project_id: UUID
    ) -> List[AOPProjectYear]:
        """
        All year allocations for a project.

        Args:
            project_id: Project UUID

        Returns:
            List of AOPProjectYear entities ordered by fiscal year
        """
        stmt = select(AOPProjectYear).where(
            and_(
                AOPProjectYear.project_id == project_id
            )
        ).order_by(AOPProjectYear.fiscal_year)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self,
        year_id: UUID,
        data: Dict[str, Any]
    ) -> Optional[AOPProjectYear]:
        """
        Update year data.

        Args:
            year_id: Year record UUID
            data: Dict[str, Any]ionary of fields to update

        Returns:
            Updated AOPProjectYear if found, None otherwise
        """
        # Remove None values and system fields
        update_data = {
            k: v for k, v in data.items()
            if v is not None and k not in ['id', 'created_at', 'updated_at', 'deleted_at', 'project_id']
        }

        if not update_data:
            return await self.find_by_id(year_id)

        stmt = (
            update(AOPProjectYear)
            .where(
                and_(
                    AOPProjectYear.id == year_id
                )
            )
            .values(**update_data)
        )

        result = await self.session.execute(stmt)
        await self.session.flush()

        if result.rowcount > 0:
            return await self.find_by_id(year_id)
        return None

    async def delete_by_project(self, project_id: UUID) -> int:
        """
        Delete all year allocations for a project.

        Args:
            project_id: Project UUID

        Returns:
            Number of rows deleted
        """
        stmt = delete(AOPProjectYear).where(AOPProjectYear.project_id == project_id)
        result = await self.session.execute(stmt)
        return result.rowcount

    async def bulk_upsert(
        self,
        project_id: UUID,
        year_data: List[Dict[str, Any]],
        account_id: Optional[UUID] = None
    ) -> List[AOPProjectYear]:
        """
        Bulk upsert multiple years for a project.

        This will insert new records or update existing ones based on
        project_id and fiscal_year combination.

        Args:
            project_id: Project UUID
            year_data: List of year data dictionaries

        Returns:
            List of upserted AOPProjectYear entities
        """
        if not year_data:
            return []

        # Prepare data with project_id
        from uuid import uuid4
        from datetime import datetime, timezone

        # Get account_id from parameter or first year data
        if not account_id:
            account_id = year_data[0].get('account_id') if year_data else None

        values = []
        for data in year_data:
            record = {
                'id': data.get('id') or uuid4(),
                'account_id': account_id,  # Required field from parameter
                'project_id': project_id,
                'fiscal_year': data['fiscal_year'],
                'planned': data.get('planned', 0),
                'actuals_till_date': data.get('actuals_till_date', 0),
                'estimate': data.get('estimate', 0),
                'likely': data.get('likely', 0),
                'approved': data.get('approved', 0),
                # Allocated/reserved come from Excel/manual (source of truth) - Phase 2
                'allocated_amount': data.get('allocated_amount', data.get('approved', 0)),  # From Excel "Previously Approved" or manual
                'reserved_amount': data.get('reserved_amount', 0),  # From Excel if column exists, or manual
                'upload_unit': data.get('upload_unit', 'L'),  # Default to Lakhs
                'created_at': datetime.now(timezone.utc),
                'updated_at': datetime.now(timezone.utc)
            }
            values.append(record)

        # Use PostgreSQL's INSERT ... ON CONFLICT
        stmt = insert(AOPProjectYear).values(values)

        # On conflict, update all fields except id, project_id, fiscal_year
        update_dict = {
            'planned': stmt.excluded.planned,
            'actuals_till_date': stmt.excluded.actuals_till_date,
            'estimate': stmt.excluded.estimate,
            'likely': stmt.excluded.likely,
            'approved': stmt.excluded.approved,
            # Allocated/reserved come from Excel/manual (source of truth) - Phase 2
            'allocated_amount': stmt.excluded.allocated_amount,
            'reserved_amount': stmt.excluded.reserved_amount,
            'upload_unit': stmt.excluded.upload_unit,
            'updated_at': stmt.excluded.updated_at
        }

        stmt = stmt.on_conflict_do_update(
            constraint='uq_project_year',
            set_=update_dict
        )

        await self.session.execute(stmt)
        await self.session.commit()

        # Return updated list
        return await self.list_by_project(project_id)

    async def delete_by_project(self, project_id: UUID) -> int:
        """
        Delete all year records for a project.

        Args:
            project_id: Project UUID

        Returns:
            Number of records deleted
        """
        from datetime import datetime, timezone

        stmt = (
            update(AOPProjectYear)
            .where(
                and_(
                    AOPProjectYear.project_id == project_id
                )
            )
            .values(deleted_at=datetime.now(timezone.utc))
        )

        result = await self.session.execute(stmt)
        await self.session.commit()

        return result.rowcount

    async def sum_planned_budget(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> float:
        """
        Calculate total planned budget for a department in a fiscal year.

        Args:
            department_id: Department ID
            fiscal_year: Fiscal year

        Returns:
            Total planned budget amount
        """
        from sqlalchemy import func
        from core_platform.entities.finance.capex import AOPProject

        stmt = (
            select(func.coalesce(func.sum(AOPProjectYear.planned), 0))
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProjectYear.fiscal_year == fiscal_year,
                    AOPProject.department_id == department_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
        )

        result = await self.session.execute(stmt)
        total = result.scalar()

        return float(total) if total else 0.0

    async def sum_available_budget(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> float:
        """
        Calculate total available budget for a department in a fiscal year.
        Available = planned - allocated_amount - reserved_amount

        This is the source of truth for budget availability checks.
        Note: actuals_till_date is excluded - actual spending does not block new allocations.

        Args:
            department_id: Department ID
            fiscal_year: Fiscal year

        Returns:
            Total available budget amount
        """
        from sqlalchemy import func
        from core_platform.entities.finance.capex import AOPProject

        stmt = (
            select(
                func.coalesce(
                    func.sum(
                        AOPProjectYear.planned
                        - func.coalesce(AOPProjectYear.allocated_amount, 0)
                        - func.coalesce(AOPProjectYear.reserved_amount, 0)
                    ),
                    0
                )
            )
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProjectYear.fiscal_year == fiscal_year,
                    AOPProject.department_id == department_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
        )

        result = await self.session.execute(stmt)
        total = result.scalar()

        return float(total) if total else 0.0
