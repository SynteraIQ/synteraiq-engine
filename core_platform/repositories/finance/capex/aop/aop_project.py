"""
AOP Project Repository

Data access layer for AOP Project entities.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal

from sqlalchemy import select, and_, update, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.finance.capex import AOPProject, AOPProjectYear
from core_platform.utils.search import build_tokenized_search
from core_platform.entities.core.department import Department
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.department_query import department_scope_clause

class AOPProjectRepository(BaseRepository[AOPProject]):
    """Repository for AOP Project data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(AOPProject, session)

    # create method inherited from BaseRepository

    async def find_by_id(
        self,
        project_id: UUID,
        account_id: Optional[UUID] = None
    ) -> Optional[AOPProject]:
        """
        Fetch project by ID with optional account filter.

        Args:
            project_id: Project UUID
            account_id: Optional account UUID for filtering

        Returns:
            AOPProject if found, None otherwise
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.id == project_id
            )
        ).options(
            selectinload(AOPProject.years),
            selectinload(AOPProject.department_entity)
        )

        if account_id:
            stmt = stmt.where(AOPProject.account_id == account_id)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_project_no(
        self,
        project_no: str,
        account_id: UUID
    ) -> Optional[AOPProject]:
        """
        Fetch project by project number within an account.

        Args:
            project_no: Project number
            account_id: Account UUID

        Returns:
            AOPProject if found, None otherwise
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.project_no == project_no,
                AOPProject.account_id == account_id
            )
        ).options(selectinload(AOPProject.years))

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # bulk_create method inherited from BaseRepository

    async def bulk_create_projects(self, projects: List[AOPProject]) -> List[AOPProject]:
        """
        Insert multiple projects at once.

        Args:
            projects: List of AOPProject entities to insert

        Returns:
            List of created AOPProject entities
        """
        if not projects:
            return []

        # Add all projects to session
        for project in projects:
            self.session.add(project)

        # Flush to get generated IDs (commit handled by service layer @transactional)
        await self.session.flush()

        # Refresh all projects to get generated fields
        for project in projects:
            await self.session.refresh(project)

        return projects

    async def list_by_account(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,  # NEW: Playbook filter
        dept_id: Optional[UUID] = None,
        dept_ids: Optional[List[UUID]] = None,
        department: Optional[str] = None,
        status: Optional[str] = None,
        project_type: Optional[str] = None,
        priority: Optional[str] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        fiscal_year: Optional[int] = None,
        unbudgeted_only: bool = False,
        exclude_zero_planned: bool = False,  # When True, exclude projects with planned=0 for fiscal_year (e.g. proposal dropdown)
        budget_type: Optional[str] = None,  # 'budgeted' | 'unbudgeted' for explicit filter
        search: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
        sort_by: Optional[str] = "created_at",
        sort_order: Optional[str] = "asc"
    ) -> List[AOPProject]:
        """
        List all projects for an account with filters including budget range.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace UUID filter
            dept_id: Optional department UUID filter
            department: Optional department name filter
            status: Optional status filter
            project_type: Optional project type filter
            min_budget: Optional minimum total budget filter
            max_budget: Optional maximum total budget filter
            search: Optional search term for name/description
            limit: Maximum results
            offset: Result offset

        Returns:
            List of AOPProject entities
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id
            )
        ).options(
            selectinload(AOPProject.years),
            selectinload(AOPProject.department_entity)
        )

        # Workspace filtering
        if workspace_id:
            stmt = stmt.where(AOPProject.workspace_id == workspace_id)

        # Playbook filtering
        if playbook_id:
            stmt = stmt.where(AOPProject.playbook_id == playbook_id)

        # Department filtering by UUID ([] = no accessible departments → zero rows)
        dept_clause = department_scope_clause(AOPProject.department_id, dept_id, dept_ids)
        if dept_clause is not None:
            stmt = stmt.where(dept_clause)

        if status:
            stmt = stmt.where(AOPProject.status == status)

        if project_type:
            stmt = stmt.where(AOPProject.type == project_type)

        if priority:
            stmt = stmt.where(AOPProject.priority == priority)

        # Search functionality - tokenized multi-word search
        if search:
            # Join with Department table for department name/code search
            stmt = stmt.outerjoin(Department, AOPProject.department_id == Department.id)

            search_filter = build_tokenized_search(
                search_term=search,
                columns=[
                    AOPProject.name,
                    AOPProject.description,
                    AOPProject.project_no,
                    Department.name,
                    Department.code
                ],
                match_all=True
            )
            if search_filter is not None:
                stmt = stmt.where(search_filter)

        # Fiscal year filter - LEFT JOIN so projects with no AOPProjectYear row for this FY are included
        if fiscal_year is not None:
            stmt = stmt.outerjoin(
                AOPProjectYear,
                and_(
                    AOPProject.id == AOPProjectYear.project_id,
                    AOPProjectYear.fiscal_year == fiscal_year
                )
            )
            if exclude_zero_planned:
                stmt = stmt.where(AOPProjectYear.planned > 0)
            stmt = stmt.distinct()

        # Unbudgeted-only: filter by project budget_type (for unbudgeted proposal dropdown)
        if unbudgeted_only:
            stmt = stmt.where(AOPProject.budget_type == 'unbudgeted')

        # Budget type filter (budgeted | unbudgeted) - applies at project level
        if budget_type is not None and budget_type in ('budgeted', 'unbudgeted'):
            stmt = stmt.where(AOPProject.budget_type == budget_type)

        # Budget filter requires joining with years and calculating sum
        if min_budget is not None or max_budget is not None:
            # Subquery to calculate total budget per project
            budget_subq = (
                select(
                    AOPProjectYear.project_id,
                    func.sum(AOPProjectYear.planned).label('total_budget')
                )
                .group_by(AOPProjectYear.project_id)
                .subquery()
            )

            stmt = stmt.join(
                budget_subq,
                AOPProject.id == budget_subq.c.project_id
            )

            if min_budget is not None:
                stmt = stmt.where(budget_subq.c.total_budget >= min_budget)

            if max_budget is not None:
                stmt = stmt.where(budget_subq.c.total_budget <= max_budget)

        # Apply sorting (default: created_at ASC for insertion order matching spreadsheet)
        sort_field = sort_by or "created_at"
        sort_direction = sort_order or "asc"

        # Map sort field to actual column
        sort_mapping = {
            "created_at": AOPProject.created_at,
            "updated_at": AOPProject.updated_at,
            "name": AOPProject.name,
            "project_no": AOPProject.project_no,
            "status": AOPProject.status,
            "type": AOPProject.type,
            "priority": AOPProject.priority,
            "fiscal_year": AOPProject.fiscal_year,
        }

        sort_column = sort_mapping.get(sort_field, AOPProject.created_at)

        if sort_direction.lower() == "desc":
            stmt = stmt.order_by(sort_column.desc())
        else:
            stmt = stmt.order_by(sort_column.asc())

        stmt = stmt.limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def soft_delete(self, project_id: UUID, user_id: UUID) -> bool:
        """
        Soft delete a project by setting deleted_at and deleted_by.

        Args:
            project_id: Project UUID
            user_id: User performing deletion

        Returns:
            True if deleted, False if not found
        """
        from datetime import datetime

        stmt = (
            update(AOPProject)
            .where(AOPProject.id == project_id)
            .values(
                deleted_at=datetime.utcnow(),
                deleted_by=user_id,
                updated_at=datetime.utcnow(),
                updated_by=user_id
            )
        )
        result = await self.session.execute(stmt)
        return result.rowcount > 0

    async def get_filter_metadata(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> Dict[str, Any]:
        """
        Get metadata for filtering projects including available departments, statuses, types, natures, priorities.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace UUID for filtering

        Returns:
            Dictionary with filter options and counts
        """
        # Base filter for account and workspace
        base_filter = [AOPProject.account_id == account_id]
        if workspace_id:
            base_filter.append(AOPProject.workspace_id == workspace_id)

        # Get distinct departments with code and name (join with Department table)
        dept_stmt = (
            select(Department.code, Department.name, func.count(AOPProject.id).label('count'))
            .select_from(
                AOPProject.__table__.join(Department.__table__, AOPProject.department_id == Department.id)
            )
            .where(and_(*base_filter, AOPProject.department_id.is_not(None)))
            .group_by(Department.code, Department.name)
        )
        dept_result = await self.session.execute(dept_stmt)
        departments = []
        for row in dept_result.all():
            code = row.code or ""
            name = row.name or ""
            departments.append({
                "code": code,
                "name": name,
                "count": row.count
            })

        # Get distinct statuses with counts
        status_stmt = (
            select(AOPProject.status, func.count(AOPProject.id).label('count'))
            .where(and_(*base_filter, AOPProject.status.is_not(None)))
            .group_by(AOPProject.status)
        )
        status_result = await self.session.execute(status_stmt)
        statuses = [
            {"value": row.status, "label": row.status, "count": row.count}
            for row in status_result.all()
        ]

        # Get distinct types with counts
        type_stmt = (
            select(AOPProject.type, func.count(AOPProject.id).label('count'))
            .where(and_(*base_filter, AOPProject.type.is_not(None)))
            .group_by(AOPProject.type)
        )
        type_result = await self.session.execute(type_stmt)
        types = [
            {"value": row.type, "label": row.type, "count": row.count}
            for row in type_result.all()
        ]

        # Get distinct natures with counts
        nature_stmt = (
            select(AOPProject.nature, func.count(AOPProject.id).label('count'))
            .where(and_(*base_filter, AOPProject.nature.is_not(None), AOPProject.nature != ''))
            .group_by(AOPProject.nature)
        )
        nature_result = await self.session.execute(nature_stmt)
        natures = [
            {"value": row.nature, "label": row.nature, "count": row.count}
            for row in nature_result.all()
        ]

        # Get distinct priorities with counts
        priority_stmt = (
            select(AOPProject.priority, func.count(AOPProject.id).label('count'))
            .where(and_(*base_filter, AOPProject.priority.is_not(None)))
            .group_by(AOPProject.priority)
        )
        priority_result = await self.session.execute(priority_stmt)
        priorities = [
            {"value": row.priority, "label": row.priority, "count": row.count}
            for row in priority_result.all()
        ]

        # Get budget range (min/max) from year allocations
        budget_stmt = (
            select(
                func.min(AOPProjectYear.planned).label('min_budget'),
                func.max(AOPProjectYear.planned).label('max_budget')
            )
            .select_from(
                AOPProject.__table__.join(AOPProjectYear.__table__)
            )
            .where(and_(*base_filter, AOPProjectYear.planned.is_not(None)))
        )
        budget_result = await self.session.execute(budget_stmt)
        budget_row = budget_result.first()

        # Get distinct fiscal years
        fiscal_year_stmt = (
            select(AOPProjectYear.fiscal_year)
            .select_from(
                AOPProject.__table__.join(AOPProjectYear.__table__)
            )
            .where(and_(*base_filter, AOPProjectYear.fiscal_year.is_not(None)))
            .distinct()
        )
        fiscal_year_result = await self.session.execute(fiscal_year_stmt)
        fiscal_years = sorted([row.fiscal_year for row in fiscal_year_result.all() if row.fiscal_year])

        # Determine current fiscal year from database (single source of truth)
        # Use the backend's fiscal year calculation, but only if it exists in database
        # Otherwise fall back to the max fiscal year in database
        from core_platform.utils.fiscal_year import get_current_fiscal_year
        calculated_current_fy = get_current_fiscal_year()
        if fiscal_years:
            if calculated_current_fy in fiscal_years:
                current_fiscal_year = calculated_current_fy
            else:
                # Fall back to max fiscal year in database
                current_fiscal_year = max(fiscal_years)
        else:
            current_fiscal_year = calculated_current_fy

        # Get summary statistics
        total_projects_stmt = select(func.count(AOPProject.id)).where(and_(*base_filter))
        total_result = await self.session.execute(total_projects_stmt)
        total_projects = total_result.scalar() or 0

        total_budget_stmt = (
            select(func.sum(AOPProjectYear.planned))
            .select_from(
                AOPProject.__table__.join(AOPProjectYear.__table__)
            )
            .where(and_(*base_filter, AOPProjectYear.planned.is_not(None)))
        )
        total_budget_result = await self.session.execute(total_budget_stmt)
        total_budget = float(total_budget_result.scalar() or 0)

        return {
            "departments": sorted(departments, key=lambda d: (d.get("code", ""), d.get("name", ""))),
            "statuses": statuses,
            "types": types,
            "natures": natures,
            "priorities": priorities,
            "budget_range": {
                "min": float(budget_row.min_budget) if budget_row and budget_row.min_budget else 0.0,
                "max": float(budget_row.max_budget) if budget_row and budget_row.max_budget else 0.0
            },
            "fiscal_years": fiscal_years,
            "current_fiscal_year": current_fiscal_year,
            "current_fiscal_year_display": f"FY{current_fiscal_year}",
            "time_ranges": [],  # Empty for now - can be added later
            "summary": {
                "total_projects": total_projects,
                "total_planned": total_budget,
                "total_actuals": 0.0,  # Can be calculated if needed
                "total_balance": 0.0,  # Can be calculated if needed
                "avg_completion_rate": 0.0,  # Can be calculated if needed
                "projects_by_status": {}  # Can be calculated if needed
            }
        }

    async def get_latest_version(self, account_id: UUID) -> int:
        """
        Fetch highest version number for an account.

        Args:
            account_id: Account UUID

        Returns:
            Highest version number, or 0 if no projects exist
        """
        stmt = select(func.max(AOPProject.version)).where(
            and_(
                AOPProject.account_id == account_id
            )
        )

        result = await self.session.execute(stmt)
        max_version = result.scalar()

        return max_version or 0

    async def update(
        self,
        project_id: UUID,
        data: Dict[str, Any]
    ) -> Optional[AOPProject]:
        """
        Update project fields.

        Args:
            project_id: Project UUID
            data: Dict[str, Any]ionary of fields to update

        Returns:
            Updated AOPProject if found, None otherwise
        """
        # Remove None values and system fields
        update_data = {
            k: v for k, v in data.items()
            if v is not None and k not in ['id', 'created_at', 'updated_at', 'deleted_at']
        }

        if not update_data:
            return await self.find_by_id(project_id)

        stmt = (
            update(AOPProject)
            .where(
                and_(
                    AOPProject.id == project_id
                )
            )
            .values(**update_data)
            .returning(AOPProject)
        )

        result = await self.session.execute(stmt)
        # Commit handled by service layer @transactional

        # Fetch with relationships
        return await self.find_by_id(project_id)

    async def delete(self, project_id: UUID) -> bool:
        """
        Soft delete a project.

        Args:
            project_id: Project UUID

        Returns:
            True if deleted, False if not found
        """
        from datetime import datetime, timezone

        stmt = (
            update(AOPProject)
            .where(
                and_(
                    AOPProject.id == project_id
                )
            )
            .values(deleted_at=datetime.now(timezone.utc))
        )

        result = await self.session.execute(stmt)
        # Commit handled by service layer @transactional

        return result.rowcount > 0

    async def count_by_account(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        dept_id: Optional[UUID] = None,
        dept_ids: Optional[List[UUID]] = None,
        status: Optional[str] = None,
        project_type: Optional[str] = None,
        priority: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        unbudgeted_only: bool = False,
        exclude_zero_planned: bool = False
    ) -> int:
        """
        Count projects for an account.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            dept_id: Optional department filter
            status: Optional status filter
            fiscal_year: Optional fiscal year (requires join with AOPProjectYear)
            unbudgeted_only: If True, count only projects with budget_type=unbudgeted
            exclude_zero_planned: If True and fiscal_year set, count only projects with planned > 0 for that FY

        Returns:
            Count of projects
        """
        from sqlalchemy import func

        stmt = select(func.count(AOPProject.id.distinct())).select_from(AOPProject).where(
            and_(
                AOPProject.account_id == account_id
            )
        )

        if workspace_id:
            stmt = stmt.where(AOPProject.workspace_id == workspace_id)

        dept_clause = department_scope_clause(AOPProject.department_id, dept_id, dept_ids)
        if dept_clause is not None:
            stmt = stmt.where(dept_clause)

        if status:
            stmt = stmt.where(AOPProject.status == status)

        if project_type:
            stmt = stmt.where(AOPProject.type == project_type)

        if priority:
            stmt = stmt.where(AOPProject.priority == priority)

        if fiscal_year is not None:
            stmt = stmt.join(
                AOPProjectYear,
                AOPProject.id == AOPProjectYear.project_id
            ).where(AOPProjectYear.fiscal_year == fiscal_year)
            if exclude_zero_planned:
                stmt = stmt.where(AOPProjectYear.planned > 0)
        if unbudgeted_only:
            stmt = stmt.where(AOPProject.budget_type == 'unbudgeted')

        result = await self.session.execute(stmt)
        return result.scalar() or 0
