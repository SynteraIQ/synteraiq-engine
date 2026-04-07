"""
Budget Allocation Repository

Data access layer for budget allocations.
"""

from typing import List, Optional, Tuple, Dict, Any
from uuid import UUID
from datetime import datetime
from decimal import Decimal
import logging
from sqlalchemy import select, func, and_, or_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError, IntegrityError

from core_platform.repositories.base_repository import BaseRepository
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.core.department import Department
from core_platform.utils.search import build_tokenized_search
from core_platform.utils.department_query import department_scope_clause

logger = logging.getLogger(__name__)


class BudgetAllocationRepository(BaseRepository[BudgetAllocation]):
    """Repository for budget allocation operations."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(BudgetAllocation, session)

    async def get_by_fiscal_year(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        department_id: Optional[UUID] = None,
        budget_type: Optional[str] = None
    ) -> List[BudgetAllocation]:
        """Get budget allocations for a fiscal year."""
        try:
            logger.debug(f"Getting budget allocations for FY {fiscal_year}, account {account_id}")

            stmt = select(BudgetAllocation).where(
                BudgetAllocation.account_id == account_id,
                BudgetAllocation.workspace_id == workspace_id,
                BudgetAllocation.fiscal_year == fiscal_year,
                BudgetAllocation.is_active == True
            )

            if department_id:
                stmt = stmt.where(BudgetAllocation.department_id == department_id)
                logger.debug(f"Filtering by department: {department_id}")

            if budget_type:
                stmt = stmt.where(BudgetAllocation.budget_type == budget_type)
                logger.debug(f"Filtering by budget type: {budget_type}")

            # Eager load relationships to avoid lazy loading in async context
            stmt = stmt.options(
                selectinload(BudgetAllocation.department),
                selectinload(BudgetAllocation.aop_project)
            )

            result = await self.session.execute(stmt)
            allocations = list(result.scalars().all())
            logger.info(f"Found {len(allocations)} budget allocations for FY {fiscal_year}")
            return allocations
        except SQLAlchemyError as e:
            logger.error(f"Database error in get_by_fiscal_year: {str(e)}", exc_info=True)
            raise
        except Exception as e:
            logger.error(f"Unexpected error in get_by_fiscal_year: {str(e)}", exc_info=True)
            raise

    async def get_department_allocations(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int
    ) -> List[Dict[str, Any]]:
        """Get budget allocations grouped by department."""
        try:
            logger.debug(f"Getting department allocations for FY {fiscal_year}")

            stmt = select(
            Department.id,
            Department.name,
            func.sum(BudgetAllocation.total_budget).label("total_budget"),
            func.sum(BudgetAllocation.allocated_amount).label("allocated"),
            func.sum(BudgetAllocation.committed_amount).label("committed"),
            func.sum(BudgetAllocation.spent_amount).label("spent")
        ).join(
            Department, BudgetAllocation.department_id == Department.id
        ).where(
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.is_active == True
        ).group_by(Department.id, Department.name)

            result = await self.session.execute(stmt)

            departments = []
            for row in result.all():
                departments.append({
                    "id": str(row.id),
                    "name": row.name,
                    "total_budget": float(row.total_budget or 0),
                    "allocated_amount": float(row.allocated or 0),
                    "committed_amount": float(row.committed or 0),
                    "spent_amount": float(row.spent or 0),
                    "available": float((row.total_budget or 0) - (row.allocated or 0)),
                    "utilization": float(
                        ((row.spent or 0) / row.total_budget * 100)
                        if row.total_budget and row.total_budget > 0 else 0
                    )
                })

            logger.info(f"Retrieved budget data for {len(departments)} departments")
            return departments
        except SQLAlchemyError as e:
            logger.error(f"Database error in get_department_allocations: {str(e)}", exc_info=True)
            raise
        except Exception as e:
            logger.error(f"Unexpected error in get_department_allocations: {str(e)}", exc_info=True)
            raise

    async def get_category_allocations(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int
    ) -> List[Dict[str, Any]]:
        """Get budget allocations grouped by category."""

        stmt = select(
            BudgetAllocation.category,
            func.sum(BudgetAllocation.total_budget).label("total_budget"),
            func.sum(BudgetAllocation.allocated_amount).label("allocated"),
            func.sum(BudgetAllocation.committed_amount).label("committed"),
            func.sum(BudgetAllocation.spent_amount).label("spent")
        ).where(
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.is_active == True,
            BudgetAllocation.category.isnot(None)
        ).group_by(BudgetAllocation.category)

        result = await self.session.execute(stmt)

        categories = []
        for row in result.all():
            categories.append({
                "category": row.category,
                "total_budget": float(row.total_budget or 0),
                "allocated_amount": float(row.allocated or 0),
                "committed_amount": float(row.committed or 0),
                "spent_amount": float(row.spent or 0),
                "available": float((row.total_budget or 0) - (row.allocated or 0))
            })

        return categories

    async def get_total_budget(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        budget_type: Optional[str] = None
    ) -> Dict[str, float]:
        """Get total budget summary."""

        stmt = select(
            func.sum(BudgetAllocation.total_budget).label("total"),
            func.sum(BudgetAllocation.allocated_amount).label("allocated"),
            func.sum(BudgetAllocation.committed_amount).label("committed"),
            func.sum(BudgetAllocation.spent_amount).label("spent")
        ).where(
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.is_active == True
        )

        if budget_type:
            stmt = stmt.where(BudgetAllocation.budget_type == budget_type)

        result = await self.session.execute(stmt)
        row = result.one()

        return {
            "total_budget": float(row.total or 0),
            "allocated_amount": float(row.allocated or 0),
            "committed_amount": float(row.committed or 0),
            "spent_amount": float(row.spent or 0),
            "available_budget": float((row.total or 0) - (row.allocated or 0))
        }

    async def update_spent_amount(
        self,
        account_id: UUID,
        workspace_id: UUID,
        department_id: UUID,
        fiscal_year: int,
        category: str,
        amount: Decimal,
        operation: str = "add"  # add or subtract
    ) -> bool:
        """Update spent amount for a budget allocation."""

        stmt = select(BudgetAllocation).where(
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.department_id == department_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.category == category,
            BudgetAllocation.is_active == True,
            BudgetAllocation.is_locked == False
        )

        result = await self.session.execute(stmt)
        allocation = result.scalar_one_or_none()

        if not allocation:
            return False

        if operation == "add":
            allocation.spent_amount += amount
            # Also update committed if spending
            if allocation.committed_amount < allocation.spent_amount:
                allocation.committed_amount = allocation.spent_amount
        else:
            allocation.spent_amount = max(Decimal("0"), allocation.spent_amount - amount)

        await self.session.commit()
        return True

    async def update_committed_amount(
        self,
        account_id: UUID,
        workspace_id: UUID,
        department_id: UUID,
        fiscal_year: int,
        category: str,
        amount: Decimal,
        operation: str = "add"
    ) -> bool:
        """Update committed amount for a budget allocation."""

        stmt = select(BudgetAllocation).where(
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.department_id == department_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.category == category,
            BudgetAllocation.is_active == True,
            BudgetAllocation.is_locked == False
        )

        result = await self.session.execute(stmt)
        allocation = result.scalar_one_or_none()

        if not allocation:
            return False

        if operation == "add":
            allocation.committed_amount += amount
            # Also update allocated if committing
            if allocation.allocated_amount < allocation.committed_amount:
                allocation.allocated_amount = allocation.committed_amount
        else:
            allocation.committed_amount = max(
                allocation.spent_amount,  # Can't uncommit below spent
                allocation.committed_amount - amount
            )

        await self.session.commit()
        return True

    async def create_default_allocations(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        total_budget: Decimal = Decimal("50000000"),
        created_by: UUID = None
    ) -> List[BudgetAllocation]:
        """Create default budget allocations for a fiscal year."""

        # Check if allocations already exist
        existing = await self.get_by_fiscal_year(
            account_id, workspace_id, fiscal_year
        )

        if existing:
            return existing

        # Get departments
        dept_stmt = select(Department).where(
            Department.account_id == account_id,
            Department.is_active == True
        )
        dept_result = await self.session.execute(dept_stmt)
        departments = list(dept_result.scalars().all())

        if not departments:
            # Create single allocation without department (using "Other" to match standard categories)
            allocation = BudgetAllocation(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                budget_type="capex",
                category="Other",
                total_budget=total_budget,
                allocated_amount=Decimal("0"),
                currency="INR",
                created_by=created_by,
                updated_by=created_by
            )
            self.session.add(allocation)
            await self.session.commit()
            return [allocation]

        # Create allocations for each department
        allocations = []
        dept_budget = total_budget / len(departments)

        categories = ["IT", "Infrastructure", "Equipment", "Software", "Other"]
        category_budget = dept_budget / len(categories)

        for dept in departments:
            for category in categories:
                allocation = BudgetAllocation(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    department_id=dept.id,
                    fiscal_year=fiscal_year,
                    budget_type="capex",
                    category=category,
                    total_budget=category_budget,
                    allocated_amount=Decimal("0"),
                    currency="INR",
                    created_by=created_by,
                    updated_by=created_by
                )
                allocations.append(allocation)
                self.session.add(allocation)

        await self.session.commit()
        return allocations

    async def check_budget_availability(
        self,
        account_id: UUID,
        workspace_id: UUID,
        department_id: UUID,
        fiscal_year: int,
        category: str,
        amount: Decimal
    ) -> Tuple[bool, Optional[str]]:
        """Check if budget is available for allocation."""

        stmt = select(BudgetAllocation).where(
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.department_id == department_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.category == category,
            BudgetAllocation.is_active == True
        )

        result = await self.session.execute(stmt)
        allocation = result.scalar_one_or_none()

        if not allocation:
            return False, "No budget allocation found"

        if allocation.is_locked:
            return False, "Budget is locked"

        available = allocation.total_budget - allocation.committed_amount

        if amount > available:
            return False, f"Insufficient budget. Available: {available}"

        if allocation.approval_required_above and amount > allocation.approval_required_above:
            return True, "Approval required for this amount"

        return True, None

    # ============================================================================
    # Polymorphic Entity Support (for Cross-Utilization)
    # ============================================================================

    async def find_by_entity(
        self,
        entity_type: str,
        entity_id: UUID
    ) -> Optional[BudgetAllocation]:
        """
        Find budget allocation for a specific entity.

        Args:
            entity_type: Type of entity (e.g., 'Department', 'AOPProject')
            entity_id: ID of entity

        Returns:
            BudgetAllocation if found, None otherwise
        """
        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.entity_type == entity_type,
                BudgetAllocation.entity_id == entity_id,
                BudgetAllocation.is_active == True
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_aop_project_and_year(
        self,
        aop_project_id: UUID,
        fiscal_year: int
    ) -> Optional[BudgetAllocation]:
        """
        Find budget allocation for a specific AOP project and fiscal year.
        If multiple rows exist (e.g. legacy duplicates), returns the first to avoid MultipleResultsFound.

        Args:
            aop_project_id: AOP Project UUID
            fiscal_year: Fiscal year

        Returns:
            BudgetAllocation if found, None otherwise
        """
        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.aop_project_id == aop_project_id,
                BudgetAllocation.fiscal_year == fiscal_year,
                BudgetAllocation.is_active == True
            )
        ).limit(1)

        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def find_by_natural_key(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        department_id: Optional[UUID],
        category: str,
        budget_type: str,
    ) -> Optional[BudgetAllocation]:
        """
        Find budget allocation by the unique constraint natural key.
        Used to avoid duplicate key violations when creating project-level allocations.
        If multiple rows exist (e.g. legacy duplicates), returns the first to avoid MultipleResultsFound.
        """
        filters = [
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.category == category,
            BudgetAllocation.budget_type == budget_type,
            BudgetAllocation.is_active == True,
        ]
        if department_id is None:
            filters.append(BudgetAllocation.department_id.is_(None))
        else:
            filters.append(BudgetAllocation.department_id == department_id)
        stmt = select(BudgetAllocation).where(and_(*filters)).limit(1)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def find_by_proposal_context(
        self,
        account_id: UUID,
        fiscal_year: int,
        department_id: Optional[UUID] = None,
        aop_project_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None
    ) -> Optional[BudgetAllocation]:
        """
        Find budget allocation matching proposal context with proper NULL handling.

        This method correctly handles NULL values in SQL (uses IS NULL instead of = NULL).
        Used when looking up allocations for budget operations on proposals.

        Args:
            account_id: Account ID (required)
            fiscal_year: Fiscal year (required)
            department_id: Department ID (can be None)
            aop_project_id: AOP project ID (can be None for unbudgeted proposals)
            workspace_id: Workspace ID (can be None)
            playbook_id: Playbook ID (accepted but not used in filter - BudgetAllocation
                        doesn't have playbook_id field. For playbook budgets, use entity_type/entity_id)

        Returns:
            BudgetAllocation if found, None otherwise
        """
        filters = [
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.is_active == True,
        ]

        # Handle department_id with proper NULL check
        if department_id:
            filters.append(BudgetAllocation.department_id == department_id)
        else:
            filters.append(BudgetAllocation.department_id.is_(None))

        # Handle aop_project_id with proper NULL check
        if aop_project_id:
            filters.append(BudgetAllocation.aop_project_id == aop_project_id)
        else:
            filters.append(BudgetAllocation.aop_project_id.is_(None))

        # Handle workspace_id with proper NULL check
        if workspace_id:
            filters.append(BudgetAllocation.workspace_id == workspace_id)
        else:
            filters.append(BudgetAllocation.workspace_id.is_(None))

        # Note: BudgetAllocation doesn't have playbook_id field
        # For playbook-based budgets, use entity_type='Playbook' and entity_id=playbook_id
        # But for proposal context lookup, we match by aop_project_id/department_id/workspace_id
        # playbook_id parameter is accepted but not used in the filter

        # Apply soft delete filter
        stmt = select(BudgetAllocation).where(and_(*filters))
        stmt = self._apply_soft_delete_filter(stmt)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_all_by_aop_project(
        self,
        aop_project_id: UUID
    ) -> List[BudgetAllocation]:
        """
        Find all budget allocations for an AOP project (all years).

        Args:
            aop_project_id: AOP Project UUID

        Returns:
            List of BudgetAllocation entities
        """
        stmt = select(BudgetAllocation).where(
            BudgetAllocation.aop_project_id == aop_project_id
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_aop_projects_batch(
        self,
        aop_project_ids: List[UUID],
        fiscal_year: Optional[int] = None
    ) -> Dict[UUID, BudgetAllocation]:
        """
        Batch fetch budget allocations for multiple AOP projects.

        Prevents N+1 query problems when loading budget data for proposals list.

        Args:
            aop_project_ids: List of AOP project IDs
            fiscal_year: Optional fiscal year filter

        Returns:
            Dict mapping aop_project_id to BudgetAllocation
        """
        if not aop_project_ids:
            return {}

        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.aop_project_id.in_(aop_project_ids),
                BudgetAllocation.is_active == True
            )
        )

        if fiscal_year:
            stmt = stmt.where(BudgetAllocation.fiscal_year == fiscal_year)

        stmt = stmt.options(
            selectinload(BudgetAllocation.aop_project),
            selectinload(BudgetAllocation.department)
        )

        result = await self.session.execute(stmt)
        allocations = result.scalars().all()

        return {
            alloc.aop_project_id: alloc
            for alloc in allocations
            if alloc.aop_project_id
        }

    async def list_available_budgets(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        entity_type: Optional[str] = None,
        department_id: Optional[UUID] = None,
        min_available: Optional[Decimal] = None
    ) -> List[BudgetAllocation]:
        """
        List all available budgets for cross-utilization.

        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            fiscal_year: Fiscal year
            entity_type: Optional filter by entity type
            department_id: Optional filter by department
            min_available: Minimum available budget threshold

        Returns:
            List of BudgetAllocations with available budget
        """
        conditions = [
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.workspace_id == workspace_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.is_active == True,
            BudgetAllocation.is_locked == False
        ]

        if entity_type:
            conditions.append(BudgetAllocation.entity_type == entity_type)

        if department_id:
            conditions.append(BudgetAllocation.department_id == department_id)

        stmt = select(BudgetAllocation).where(and_(*conditions))
        stmt = stmt.options(
            selectinload(BudgetAllocation.department),
            selectinload(BudgetAllocation.aop_project)
        )

        result = await self.session.execute(stmt)
        budgets = list(result.scalars().all())

        # Filter by available budget (computed property)
        if min_available is not None:
            budgets = [b for b in budgets if b.available_budget >= min_available]
        else:
            # Only return budgets with some available amount
            budgets = [b for b in budgets if b.available_budget > 0]

        # Sort by available budget descending
        budgets.sort(key=lambda b: b.available_budget, reverse=True)

        return budgets

    async def create_entity_budget(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        entity_type: str,
        entity_id: UUID,
        total_budget: Decimal,
        budget_type: str = "capex",
        category: Optional[str] = None,
        department_id: Optional[UUID] = None,
        created_by: Optional[UUID] = None
    ) -> BudgetAllocation:
        """
        Create a budget allocation for any entity (polymorphic).

        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            fiscal_year: Fiscal year
            entity_type: Entity type (e.g., 'Department', 'AOPProject', 'CapExProposal')
            entity_id: Entity ID
            total_budget: Total budget amount
            budget_type: Budget type (capex, opex)
            category: Optional category
            department_id: Optional department (for filtering)
            created_by: User creating the budget

        Returns:
            Created BudgetAllocation
        """
        allocation = await self.create(
            account_id=account_id,
            workspace_id=workspace_id,
            department_id=department_id,
            fiscal_year=fiscal_year,
            budget_type=budget_type,
            category=category,
            entity_type=entity_type,
            entity_id=entity_id,
            total_budget=total_budget,
            allocated_amount=Decimal("0"),
            committed_amount=Decimal("0"),
            spent_amount=Decimal("0"),
            currency="INR",
            is_active=True,
            is_locked=False,
            created_by=created_by,
            updated_by=created_by
        )

        try:
            from core_platform.services.audit.entity_audit_writers import write_budget_allocation_audit
            await write_budget_allocation_audit(
                session=self.session,
                allocation=allocation,
                action="create",
                performed_by=created_by
            )
        except Exception as e:
            logger.warning("Entity audit write failed (budget still created): %s", e, exc_info=True)

        await self.session.commit()

        logger.info(
            f"✅ Created {entity_type} budget: ₹{total_budget:,.0f} "
            f"for entity {entity_id}"
        )

        return allocation

    async def get_department_available_budget(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> Decimal:
        """
        Get total available budget for a department.

        Args:
            department_id: Department UUID
            fiscal_year: Fiscal year

        Returns:
            Available budget amount
        """
        query = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.department_id == department_id,
                BudgetAllocation.fiscal_year == fiscal_year,
                BudgetAllocation.entity_type == "Department"
            )
        )

        result = await self.session.execute(query)
        budget = result.scalar_one_or_none()

        if not budget:
            return Decimal(0)

        # Available = Total - Allocated - Committed - Spent
        available = (
            budget.total_budget -
            budget.allocated_amount -
            budget.committed_amount -
            budget.spent_amount
        )

        return max(Decimal(0), available)

    async def deduct_from_project(
        self,
        project_id: UUID,
        amount: Decimal
    ):
        """
        Deduct budget from a project (for cross-util transfer).

        Args:
            project_id: AOPProject UUID
            amount: Amount to deduct
        """
        query = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.entity_type == "AOPProject",
                BudgetAllocation.entity_id == project_id
            )
        )

        result = await self.session.execute(query)
        budget = result.scalar_one_or_none()

        if not budget:
            raise ValueError(f"No budget found for project {project_id}")

        available = budget.total_budget - budget.allocated_amount - budget.committed_amount - budget.spent_amount

        if available < amount:
            raise ValueError(
                f"Insufficient budget in project {project_id}: "
                f"available=₹{available}, requested=₹{amount}"
            )

        # Deduct from total_budget (reduce available)
        budget.total_budget -= amount
        await self.session.commit()

        logger.info(f"✅ Deducted ₹{amount} from project {project_id}")

    async def add_to_department(
        self,
        department_id: UUID,
        amount: Decimal
    ):
        """
        Add budget to a department (for cross-util transfer).

        Args:
            department_id: Department UUID
            amount: Amount to add
        """
        query = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.entity_type == "Department",
                BudgetAllocation.entity_id == department_id
            )
        )

        result = await self.session.execute(query)
        budget = result.scalar_one_or_none()

        if not budget:
            raise ValueError(f"No budget found for department {department_id}")

        # Add to total_budget (increase available)
        budget.total_budget += amount
        await self.session.commit()

        logger.info(f"✅ Added ₹{amount} to department {department_id}")

    async def list_by_filters(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        budget_type: Optional[str] = None,
        is_active: Optional[bool] = None,
        aop_project_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[BudgetAllocation], int]:
        """
        List budget allocations with flexible filtering.

        Args:
            account_id: Account ID (required)
            workspace_id: Filter by workspace
            playbook_id: Filter by playbook
            entity_type: Filter by entity type
            entity_id: Filter by specific entity (polymorphic)
            fiscal_year: Filter by fiscal year
            budget_type: Filter by budget type
            is_active: Filter by active status
            aop_project_id: Filter by AOP project
            department_id: Filter by single department
            department_ids: Filter by multiple departments (consolidated view)
            search: Search by project_no, project_name, or department_name
            sort_by: Field to sort by
            sort_order: Sort direction ('asc' or 'desc')
            limit: Page size
            offset: Page offset

        Returns:
            Tuple of (allocations list, total count)
        """
        from core_platform.entities.finance.capex.aop_project import AOPProject

        # Build filters
        filters = [BudgetAllocation.account_id == account_id]

        if workspace_id:
            filters.append(BudgetAllocation.workspace_id == workspace_id)
        # Note: BudgetAllocation doesn't have playbook_id field
        # For playbook-based budgets, use entity_type='Playbook' and entity_id=playbook_id
        # playbook_id parameter is accepted but not used in the filter
        if entity_type:
            filters.append(BudgetAllocation.entity_type == entity_type)
        if entity_id:
            filters.append(BudgetAllocation.entity_id == entity_id)
        if fiscal_year:
            filters.append(BudgetAllocation.fiscal_year == fiscal_year)
        if budget_type:
            filters.append(BudgetAllocation.budget_type == budget_type)
        if is_active is not None:
            filters.append(BudgetAllocation.is_active == is_active)
        if aop_project_id:
            filters.append(BudgetAllocation.aop_project_id == aop_project_id)
        dept_clause = department_scope_clause(
            BudgetAllocation.department_id, department_id, department_ids
        )
        if dept_clause is not None:
            filters.append(dept_clause)

        # Build base query with outer joins for search
        stmt = select(BudgetAllocation).outerjoin(
            AOPProject, BudgetAllocation.aop_project_id == AOPProject.id
        ).outerjoin(
            Department, BudgetAllocation.department_id == Department.id
        ).where(and_(*filters))

        # Add search filter (searches project_no, project_name, department_name) - tokenized
        if search:
            search_filter = build_tokenized_search(
                search_term=search,
                columns=[AOPProject.project_no, AOPProject.name, Department.name],
                match_all=True
            )
            if search_filter is not None:
                stmt = stmt.where(search_filter)

        # Eager load relationships to avoid lazy loading in async context
        stmt = stmt.options(
            selectinload(BudgetAllocation.department),
            selectinload(BudgetAllocation.aop_project)
        )

        # Count total (must include search filter for accurate count)
        count_base = select(BudgetAllocation).outerjoin(
            AOPProject, BudgetAllocation.aop_project_id == AOPProject.id
        ).outerjoin(
            Department, BudgetAllocation.department_id == Department.id
        ).where(and_(*filters))

        if search:
            search_filter = build_tokenized_search(
                search_term=search,
                columns=[AOPProject.project_no, AOPProject.name, Department.name],
                match_all=True
            )
            if search_filter is not None:
                count_base = count_base.where(search_filter)

        count_stmt = select(func.count()).select_from(count_base.subquery())
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # Sorting
        if hasattr(BudgetAllocation, sort_by):
            sort_column = getattr(BudgetAllocation, sort_by)
            if sort_order.lower() == "asc":
                stmt = stmt.order_by(sort_column.asc())
            else:
                stmt = stmt.order_by(sort_column.desc())
        else:
            stmt = stmt.order_by(BudgetAllocation.created_at.desc())

        # Pagination
        stmt = stmt.limit(limit).offset(offset)

        # Execute
        result = await self.session.execute(stmt)
        allocations = list(result.scalars().all())

        return allocations, total

    async def get_by_id_with_details(
        self,
        allocation_id: UUID,
        account_id: UUID
    ) -> Optional[BudgetAllocation]:
        """
        Get a single budget allocation by ID with related data.

        Args:
            allocation_id: Allocation ID
            account_id: Account ID for security

        Returns:
            BudgetAllocation or None
        """
        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.id == allocation_id,
                BudgetAllocation.account_id == account_id
            )
        )

        # Eager load related data to avoid lazy loading in async context
        stmt = stmt.options(
            selectinload(BudgetAllocation.department),
            selectinload(BudgetAllocation.aop_project)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
