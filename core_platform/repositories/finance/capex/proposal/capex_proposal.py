"""
CapEx Proposal Repository

Data access layer for CapEx proposals.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.finance.capex import CapExProposal
from core_platform.entities.core.department import Department
from core_platform.constants import PROPOSAL_STATUS_PENDING_APPROVAL
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.search import build_tokenized_search
from core_platform.utils.department_query import department_scope_clause

class CapExProposalRepository(BaseRepository[CapExProposal]):
    """
    Repository for CapEx proposal data operations.

    Handles CRUD operations and complex queries for CapEx proposals.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(CapExProposal, session)

    # create method inherited from BaseRepository

    async def find_by_id(
        self,
        proposal_id: UUID,
        account_id: Optional[UUID] = None
    ) -> Optional[CapExProposal]:
        """
        Find proposal by ID with optional account filter.

        Args:
            proposal_id: Proposal UUID
            account_id: Optional account UUID for security filtering

        Returns:
            CapExProposal if found, None otherwise
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.id == proposal_id
            )
        ).options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.submitter),
            selectinload(CapExProposal.department)
        )

        if account_id:
            stmt = stmt.where(CapExProposal.account_id == account_id)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_ids(
        self,
        proposal_ids: List[UUID],
        account_id: Optional[UUID] = None
    ) -> List[CapExProposal]:
        """
        Batch fetch proposals by IDs.

        Args:
            proposal_ids: List of proposal UUIDs
            account_id: Optional account UUID for security filtering

        Returns:
            List of CapExProposal entities
        """
        if not proposal_ids:
            return []

        stmt = select(CapExProposal).where(
            CapExProposal.id.in_(proposal_ids)
        ).options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.submitter),
            selectinload(CapExProposal.department)
        )

        if account_id:
            stmt = stmt.where(CapExProposal.account_id == account_id)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_proposal(
        self,
        proposal_id: UUID,
        update_data: Dict[str, Any]
    ) -> Optional[CapExProposal]:
        """
        Update a CapEx proposal.

        Args:
            proposal_id: Proposal UUID
            update_data: Dictionary of fields to update

        Returns:
            Updated proposal if found
        """
        return await super().update_by_id(proposal_id, **update_data)

    async def delete(self, proposal_id: UUID) -> bool:
        """
        Soft delete a CapEx proposal.

        Args:
            proposal_id: Proposal UUID

        Returns:
            True if deleted, False if not found
        """
        return await super().delete_by_id(proposal_id, soft=True)

    async def find_by_workflow_run_id(
        self,
        workflow_run_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Find proposal by workflow run ID.

        Args:
            workflow_run_id: Workflow run UUID

        Returns:
            CapExProposal if found, None otherwise
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.workflow_run_id == workflow_run_id,
                CapExProposal.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_proposal_no(
        self,
        proposal_no: str,
        account_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Find proposal by proposal number within an account.

        Args:
            proposal_no: Proposal number
            account_id: Account UUID

        Returns:
            CapExProposal if found, None otherwise
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.proposal_no == proposal_no,
                CapExProposal.account_id == account_id
            )
        ).options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.submitter)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_account(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        created_by: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
        aop_project_id: Optional[UUID] = None,
        submitted_by: Optional[UUID] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        search_term: Optional[str] = None,
        search_fields: Optional[List[str]] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 100,
        offset: int = 0
    ) -> List[CapExProposal]:
        """
        List proposals for an account with optional filters.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            status: Optional status filter
            category: Optional category filter
            priority: Optional priority filter
            created_by: Optional creator filter
            aop_project_id: Optional AOP project filter
            submitted_by: Optional submitter filter
            min_budget: Minimum budget in base currency
            max_budget: Maximum budget in base currency
            from_date: From submission date
            to_date: To submission date
            search_term: Optional search term
            search_fields: Fields to search in (default: name, description, proposal_no)
            limit: Maximum results
            offset: Result offset

        Returns:
            List of CapExProposal entities
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.deleted_at.is_(None)
            )
        )

        # Apply workspace filter
        if workspace_id is not None:
            stmt = stmt.where(CapExProposal.workspace_id == workspace_id)

        # Apply search filter - tokenized multi-word search
        if search_term:
            # Join with Department table for department name/code search
            stmt = stmt.outerjoin(Department, CapExProposal.department_id == Department.id)

            if not search_fields:
                search_fields = ['name', 'description', 'proposal_no']

            # Build list of columns to search (from proposal)
            columns = [
                getattr(CapExProposal, field)
                for field in search_fields
                if hasattr(CapExProposal, field)
            ]

            # Add department columns to search
            columns.extend([
                Department.name,
                Department.code
            ])

            if columns:
                search_filter = build_tokenized_search(
                    search_term=search_term,
                    columns=columns,
                    match_all=True
                )
                if search_filter is not None:
                    stmt = stmt.where(search_filter)

        # Apply filters
        if status:
            stmt = stmt.where(CapExProposal.status == status)

        if category:
            stmt = stmt.where(CapExProposal.category == category)

        if priority:
            stmt = stmt.where(CapExProposal.priority == priority)

        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)

        dept_clause = department_scope_clause(
            CapExProposal.department_id, department_id, department_ids
        )
        if dept_clause is not None:
            stmt = stmt.where(dept_clause)

        if aop_project_id:
            stmt = stmt.where(CapExProposal.aop_project_id == aop_project_id)

        if submitted_by:
            stmt = stmt.where(CapExProposal.submitted_by == submitted_by)

        if min_budget is not None:
            stmt = stmt.where(CapExProposal.amount >= min_budget)

        if max_budget is not None:
            stmt = stmt.where(CapExProposal.amount <= max_budget)

        if from_date:
            stmt = stmt.where(CapExProposal.created_at >= from_date)

        if to_date:
            stmt = stmt.where(CapExProposal.created_at <= to_date)

        # Dynamic sorting
        if hasattr(CapExProposal, sort_by):
            sort_column = getattr(CapExProposal, sort_by)
            if sort_order.lower() == "asc":
                stmt = stmt.order_by(sort_column.asc())
            else:
                stmt = stmt.order_by(sort_column.desc())
        else:
            # Default sorting
            stmt = stmt.order_by(CapExProposal.created_at.desc())

        # Apply pagination
        stmt = stmt.limit(limit).offset(offset)

        # Include relationships (eager loading for performance)
        from core_platform.entities.finance.capex import AOPProject
        stmt = stmt.options(
            joinedload(CapExProposal.department),
            joinedload(CapExProposal.aop_project).joinedload(AOPProject.department_entity),
            joinedload(CapExProposal.submitter),
            selectinload(CapExProposal.attachments)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())  # Use unique() due to joinedload

    async def count_by_account(
        self,
        account_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None
    ) -> int:
        """
        Count proposals for an account with optional filters.

        Args:
            account_id: Account UUID
            status: Optional status filter
            category: Optional category filter
            department_id: Optional single department UUID filter
            department_ids: Optional list of department UUIDs (OR filter)

        Returns:
            Count of proposals
        """
        stmt = select(func.count(CapExProposal.id)).where(
            and_(
                CapExProposal.account_id == account_id
            )
        )

        if status:
            stmt = stmt.where(CapExProposal.status == status)

        if category:
            stmt = stmt.where(CapExProposal.category == category)

        dept_clause = department_scope_clause(
            CapExProposal.department_id, department_id, department_ids
        )
        if dept_clause is not None:
            stmt = stmt.where(dept_clause)

        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def get_filter_metadata(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
    ) -> Dict[str, Any]:
        """
        Get metadata for filtering proposals including available departments, statuses, priorities, categories, cross_util_types.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace UUID for filtering
            department_ids: When not None, scope all aggregates to these departments (empty list yields empty-ish metadata)

        Returns:
            Dictionary with filter options and counts
        """
        # Base filter for account and workspace
        base_filter = [CapExProposal.account_id == account_id]
        if workspace_id:
            base_filter.append(CapExProposal.workspace_id == workspace_id)

        dept_clause = department_scope_clause(
            CapExProposal.department_id, None, department_ids
        )
        if dept_clause is not None:
            base_filter.append(dept_clause)

        # Get distinct departments with code and name (join with Department table)
        dept_stmt = (
            select(Department.code, Department.name, func.count(CapExProposal.id).label('count'))
            .select_from(
                CapExProposal.__table__.join(Department.__table__, CapExProposal.department_id == Department.id)
            )
            .where(and_(*base_filter, CapExProposal.department_id.is_not(None)))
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
            select(CapExProposal.status, func.count(CapExProposal.id).label('count'))
            .where(and_(*base_filter, CapExProposal.status.is_not(None)))
            .group_by(CapExProposal.status)
        )
        status_result = await self.session.execute(status_stmt)
        statuses = [
            {"value": row.status, "label": row.status, "count": row.count}
            for row in status_result.all()
        ]

        # Get distinct priorities with counts
        priority_stmt = (
            select(CapExProposal.priority, func.count(CapExProposal.id).label('count'))
            .where(and_(*base_filter, CapExProposal.priority.is_not(None)))
            .group_by(CapExProposal.priority)
        )
        priority_result = await self.session.execute(priority_stmt)
        priorities = [
            {"value": row.priority, "label": row.priority, "count": row.count}
            for row in priority_result.all()
        ]

        # Get distinct categories with counts
        category_stmt = (
            select(CapExProposal.category, func.count(CapExProposal.id).label('count'))
            .where(and_(*base_filter, CapExProposal.category.is_not(None)))
            .group_by(CapExProposal.category)
        )
        category_result = await self.session.execute(category_stmt)
        categories = [
            {"value": row.category, "label": row.category, "count": row.count}
            for row in category_result.all()
        ]

        # Get distinct cross_util_types with counts (excluding 'none')
        cross_util_stmt = (
            select(CapExProposal.cross_util_type, func.count(CapExProposal.id).label('count'))
            .where(and_(*base_filter, CapExProposal.cross_util_type.is_not(None), CapExProposal.cross_util_type != 'none'))
            .group_by(CapExProposal.cross_util_type)
        )
        cross_util_result = await self.session.execute(cross_util_stmt)
        cross_util_types = [
            {"value": row.cross_util_type, "label": row.cross_util_type, "count": row.count}
            for row in cross_util_result.all()
        ]

        # Get amount range (min/max)
        amount_stmt = (
            select(
                func.min(CapExProposal.amount).label('min_amount'),
                func.max(CapExProposal.amount).label('max_amount')
            )
            .where(and_(*base_filter, CapExProposal.amount.is_not(None)))
        )
        amount_result = await self.session.execute(amount_stmt)
        amount_row = amount_result.first()

        # Get summary statistics
        total_proposals_stmt = select(func.count(CapExProposal.id)).where(and_(*base_filter))
        total_result = await self.session.execute(total_proposals_stmt)
        total_proposals = total_result.scalar() or 0

        total_amount_stmt = (
            select(func.sum(CapExProposal.amount))
            .where(and_(*base_filter, CapExProposal.amount.is_not(None)))
        )
        total_amount_result = await self.session.execute(total_amount_stmt)
        total_amount = float(total_amount_result.scalar() or 0)

        return {
            "departments": sorted(departments, key=lambda d: (d.get("code", ""), d.get("name", ""))),
            "statuses": statuses,
            "priorities": priorities,
            "categories": categories,
            "cross_util_types": cross_util_types,
            "amount_range": {
                "min": float(amount_row.min_amount) if amount_row and amount_row.min_amount else 0.0,
                "max": float(amount_row.max_amount) if amount_row and amount_row.max_amount else 0.0
            },
            "time_ranges": [],  # Empty for now - can be added later
            "summary": {
                "total_proposals": total_proposals,
                "total_amount": total_amount,
                "avg_amount": float(total_amount / total_proposals) if total_proposals > 0 else 0.0,
                "proposals_by_status": {s["value"]: s["count"] for s in statuses}
            }
        }

    async def count_by_pattern(
        self,
        pattern: str,
        department_id: Optional[UUID] = None
    ) -> int:
        """
        Count proposals matching a proposal_no pattern.

        Args:
            pattern: SQL LIKE pattern (e.g., "AR-2025-%")
            department_id: Optional department filter

        Returns:
            Count of matching proposals
        """
        stmt = select(func.count(CapExProposal.id)).where(
            CapExProposal.proposal_no.like(pattern)
        )

        if department_id:
            stmt = stmt.where(CapExProposal.department_id == department_id)

        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def get_total_budget_by_status(
        self,
        account_id: UUID,
        status: str
    ) -> Decimal:
        """
        Get total budget for proposals with specific status.
        Uses amount for multi-currency consistency.

        Args:
            account_id: Account UUID
            status: Proposal status

        Returns:
            Total budget in base currency
        """
        stmt = select(
            func.sum(CapExProposal.amount)
        ).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.status == status
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar() or Decimal("0")

    async def get_proposals_by_aop_project(
        self,
        aop_project_id: UUID,
        account_id: UUID
    ) -> List[CapExProposal]:
        """
        Get all proposals linked to a specific AOP project.

        Args:
            aop_project_id: AOP project UUID
            account_id: Account UUID for security

        Returns:
            List of CapExProposal entities
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.aop_project_id == aop_project_id,
                CapExProposal.account_id == account_id
            )
        ).options(
            selectinload(CapExProposal.submitter)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_pending_approvals(
        self,
        account_id: UUID,
        approver_id: Optional[UUID] = None
    ) -> List[CapExProposal]:
        """
        Get proposals pending approval.

        Args:
            account_id: Account UUID
            approver_id: Optional approver filter

        Returns:
            List of proposals pending approval
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.status == PROPOSAL_STATUS_PENDING_APPROVAL
            )
        ).options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.submitter)
        )

        # TODO: Add approver filter based on workflow rules

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_statistics(
        self,
        account_id: UUID,
    ) -> Dict[str, Any]:
        """
        Get statistics for proposals in an account.

        Args:
            account_id: Account UUID

        Returns:
            Dictionary with statistics
        """
        base_condition = and_(
            CapExProposal.account_id == account_id
        )

        # Count by status
        status_stmt = select(
            CapExProposal.status,
            func.count(CapExProposal.id),
            func.sum(CapExProposal.amount)
        ).where(base_condition).group_by(CapExProposal.status)

        status_result = await self.session.execute(status_stmt)

        by_status = {}
        total_budget_by_status = {}
        for status, count, budget in status_result:
            # Status is now a string field, not an enum
            by_status[status] = count
            total_budget_by_status[status] = float(budget or 0)

        # Count by category
        category_stmt = select(
            CapExProposal.category,
            func.count(CapExProposal.id),
            func.sum(CapExProposal.amount)
        ).where(base_condition).group_by(CapExProposal.category)

        category_result = await self.session.execute(category_stmt)

        by_category = {}
        total_budget_by_category = {}
        for category, count, budget in category_result:
            by_category[category.value] = count
            total_budget_by_category[category.value] = float(budget or 0)

        # Total budget
        total_stmt = select(
            func.count(CapExProposal.id),
            func.sum(CapExProposal.amount)
        ).where(base_condition)

        total_result = await self.session.execute(total_stmt)
        total_count, total_budget = total_result.one()

        return {
            'total_proposals': total_count or 0,
            'total_budget_requested': float(total_budget or 0),
            'by_status': by_status,
            'total_budget_by_status': total_budget_by_status,
            'by_category': by_category,
            'total_budget_by_category': total_budget_by_category
        }

    async def generate_proposal_no(
        self,
        account_id: UUID,
        prefix: str = "CPX"
    ) -> str:
        """
        Generate a unique proposal number for the account.

        Args:
            account_id: Account UUID
            prefix: Prefix for proposal number

        Returns:
            Unique proposal number
        """
        from datetime import datetime
        import random
        import string

        max_attempts = 10
        for _ in range(max_attempts):
            year = datetime.now().year
            month = datetime.now().month
            random_suffix = ''.join(
                random.choices(string.ascii_uppercase + string.digits, k=5)
            )

            proposal_no = f"{prefix}-{year:04d}-{month:02d}-{random_suffix}"

            # Check if exists
            existing = await self.find_by_proposal_no(proposal_no, account_id)
            if not existing:
                return proposal_no

        raise ValueError("Could not generate unique proposal number after 10 attempts")

    async def get_by_id_with_access(
        self,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Get proposal with access control verification.

        Args:
            proposal_id: Proposal ID
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation

        Returns:
            CapExProposal if found and accessible, None otherwise
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.id == proposal_id,
                CapExProposal.account_id == account_id,
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.deleted_at.is_(None)
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_aop_project(
        self,
        aop_project_id: UUID,
        account_id: Optional[UUID] = None
    ) -> List[CapExProposal]:
        """
        Find all proposals linked to an AOP project.

        Args:
            aop_project_id: AOP Project UUID
            account_id: Optional account filter

        Returns:
            List of CapExProposal entities
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.aop_project_id == aop_project_id,
                CapExProposal.deleted_at.is_(None)
            )
        ).options(selectinload(CapExProposal.department))

        if account_id:
            stmt = stmt.where(CapExProposal.account_id == account_id)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_stuck_proposals(
        self,
        max_results: int = 100
    ) -> List[CapExProposal]:
        """
        Find proposals stuck with expired lock_timeout.

        Used by WorkflowRecoveryService for automatic recovery.

        NOTE: With new architecture, proposals go straight to 'pending_approval'
        in same transaction, so this should rarely find anything. Kept for
        edge cases where Temporal crashes after DB commit.

        Criteria:
        - is_locked = True
        - lock_timeout < now (timeout expired)
        - lock_timeout IS NOT NULL (if null, workflow is healthy)
        - deleted_at is NULL

        Args:
            max_results: Maximum number of stuck proposals to return

        Returns:
            List of stuck CapExProposal entities
        """
        now = datetime.now()

        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.is_locked == True,
                CapExProposal.lock_timeout.isnot(None),  # Has timeout set
                CapExProposal.lock_timeout < now,  # Timeout expired
                CapExProposal.deleted_at.is_(None)
            )
        ).options(
            selectinload(CapExProposal.department)
        ).limit(max_results)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())
