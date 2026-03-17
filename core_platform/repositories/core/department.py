"""
Department Repository - Data access layer for department entities
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID

from sqlalchemy import select, and_, or_, func, false
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.core.department import Department
from core_platform.entities.core.user import User
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.search import build_tokenized_search


class DepartmentRepository(BaseRepository[Department]):
    """Repository for department data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(Department, session)

    async def get_by_id(self, department_id: UUID) -> Optional[Department]:
        """
        Get department by ID with relationships.

        Args:
            department_id: Department ID

        Returns:
            Department if found, None otherwise
        """
        stmt = select(Department).where(
            and_(
                Department.id == department_id,
                Department.deleted_at.is_(None)
            )
        ).options(
            selectinload(Department.parent),
            selectinload(Department.manager),
            selectinload(Department.children)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_code(self, account_id: UUID, code: str) -> Optional[Department]:
        """
        Get department by code within an account.

        Args:
            account_id: Account ID
            code: Department code

        Returns:
            Department if found, None otherwise
        """
        stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.code == code,
                Department.deleted_at.is_(None)
            )
        ).options(
            selectinload(Department.parent),
            selectinload(Department.manager)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_account_with_pagination(
        self,
        account_id: UUID,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
        parent_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None
    ) -> Tuple[List[Department], int, int]:
        """
        Get departments by account with pagination.

        Args:
            account_id: Account ID
            page: Page number (1-based)
            page_size: Items per page
            search: Search by name or code
            is_active: Filter by active status
            parent_id: Filter by parent department
            department_id: Filter by specific department ID
            department_ids: Filter to these department IDs (e.g. user's accessible departments)

        Returns:
            Tuple of (departments, total_count, total_pages)
        """
        page = max(1, page)
        page_size = max(1, page_size)

        # Build base query
        base_stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.deleted_at.is_(None)
            )
        )

        # Add filters
        if is_active is not None:
            base_stmt = base_stmt.where(Department.is_active == is_active)

        if parent_id is not None:
            base_stmt = base_stmt.where(Department.parent_id == parent_id)

        if department_id is not None:
            base_stmt = base_stmt.where(Department.id == department_id)

        if department_ids is not None:
            if len(department_ids) == 0:
                base_stmt = base_stmt.where(false())  # no access => zero rows
            else:
                base_stmt = base_stmt.where(Department.id.in_(department_ids))

        if search:
            search_filter = build_tokenized_search(
                search_term=search,
                columns=[Department.name, Department.code, Department.description],
                match_all=True
            )
            if search_filter is not None:
                base_stmt = base_stmt.where(search_filter)

        # Get total count
        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        total_result = await self.session.execute(count_stmt)
        total_count = total_result.scalar()

        # Calculate total pages
        total_pages = (total_count + page_size - 1) // page_size

        # Get paginated results with relationships
        data_stmt = base_stmt.options(
            selectinload(Department.parent),
            selectinload(Department.manager),
            selectinload(Department.children),
            selectinload(Department.memberships)
        ).order_by(
            Department.parent_id.nulls_first(),  # Root departments first
            Department.name
        ).offset((page - 1) * page_size).limit(page_size)

        result = await self.session.execute(data_stmt)
        departments = list(result.scalars().all())

        return departments, total_count, total_pages

    async def get_department_hierarchy(
        self, account_id: UUID, department_ids: Optional[List[UUID]] = None
    ) -> List[Department]:
        """
        Get all departments for an account in hierarchical order.

        Args:
            account_id: Account ID
            department_ids: If set, only return these departments (for non-admin filtering)

        Returns:
            List of departments ordered hierarchically
        """
        stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.deleted_at.is_(None)
            )
        )
        if department_ids is not None:
            if len(department_ids) == 0:
                stmt = stmt.where(false())
            else:
                stmt = stmt.where(Department.id.in_(department_ids))
        stmt = stmt.options(
            selectinload(Department.parent),
            selectinload(Department.manager),
            selectinload(Department.children)
        ).order_by(
            Department.parent_id.nulls_first(),
            Department.name
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_root_departments(self, account_id: UUID) -> List[Department]:
        """
        Get root departments (no parent) for an account.

        Args:
            account_id: Account ID

        Returns:
            List of root departments
        """
        stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.parent_id.is_(None),
                Department.deleted_at.is_(None)
            )
        ).options(
            selectinload(Department.manager),
            selectinload(Department.children)
        ).order_by(Department.name)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_children_departments(self, parent_id: UUID) -> List[Department]:
        """
        Get child departments of a parent department.

        Args:
            parent_id: Parent department ID

        Returns:
            List of child departments
        """
        stmt = select(Department).where(
            and_(
                Department.parent_id == parent_id,
                Department.deleted_at.is_(None)
            )
        ).options(
            selectinload(Department.manager),
            selectinload(Department.children)
        ).order_by(Department.name)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def exists_by_code(self, account_id: UUID, code: str, exclude_id: Optional[UUID] = None) -> bool:
        """
        Check if a department code exists within an account.

        Args:
            account_id: Account ID
            code: Department code
            exclude_id: Department ID to exclude from check (for updates)

        Returns:
            True if code exists, False otherwise
        """
        stmt = select(func.count(Department.id)).where(
            and_(
                Department.account_id == account_id,
                Department.code == code,
                Department.deleted_at.is_(None)
            )
        )

        if exclude_id:
            stmt = stmt.where(Department.id != exclude_id)

        result = await self.session.execute(stmt)
        return result.scalar() > 0

    async def get_by_manager(self, manager_id: UUID) -> List[Department]:
        """
        Get departments managed by a specific user.

        Args:
            manager_id: Manager user ID

        Returns:
            List of departments managed by the user
        """
        stmt = select(Department).where(
            and_(
                Department.manager_id == manager_id,
                Department.deleted_at.is_(None)
            )
        ).options(
            selectinload(Department.parent),
            selectinload(Department.manager)
        ).order_by(Department.name)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_department(
        self,
        account_id: UUID,
        code: str,
        name: str,
        description: Optional[str] = None,
        parent_id: Optional[UUID] = None,
        manager_id: Optional[UUID] = None,
        cost_center: Optional[str] = None,
        annual_budget: Optional[str] = None,
        currency: str = "USD",
        email: Optional[str] = None,
        phone: Optional[str] = None,
        location: Optional[str] = None,
        meta_data: Optional[str] = None,
        created_by: Optional[UUID] = None
    ) -> Department:
        """
        Create a new department.

        Args:
            account_id: Account ID
            code: Department code (unique within account)
            name: Department name
            description: Optional description
            parent_id: Optional parent department ID
            manager_id: Optional manager user ID
            cost_center: Optional cost center code
            annual_budget: Optional annual budget
            currency: Currency code (default: USD)
            email: Optional department email
            phone: Optional department phone
            location: Optional department location
            meta_data: Optional metadata JSON string
            created_by: User who created the department

        Returns:
            Created department
        """
        # Check if code already exists
        if await self.exists_by_code(account_id, code):
            raise ValueError(f"Department with code '{code}' already exists in this account")

        department = Department(
            account_id=account_id,
            code=code,
            name=name,
            description=description,
            parent_id=parent_id,
            manager_id=manager_id,
            cost_center=cost_center,
            annual_budget=annual_budget,
            currency=currency,
            is_active=True,
            email=email,
            phone=phone,
            location=location,
            meta_data=meta_data,
            created_by=created_by
        )

        self.session.add(department)
        await self.session.flush()
        await self.session.refresh(department)

        # Reload with relationships to avoid lazy loading issues
        return await self.get_by_id(department.id)

    async def update_department(
        self,
        department_id: UUID,
        **updates
    ) -> Optional[Department]:
        """
        Update a department.

        Args:
            department_id: Department ID
            **updates: Fields to update

        Returns:
            Updated department if found, None otherwise
        """
        # Define allowed update fields (exclude system fields)
        ALLOWED_UPDATE_FIELDS = {
            'code', 'name', 'description', 'parent_id', 'manager_id',
            'cost_center', 'annual_budget', 'currency', 'is_active',
            'email', 'phone', 'location', 'meta_data', 'updated_by'
        }

        department = await self.get_by_id(department_id)
        if not department:
            return None

        # Filter and update only allowed fields
        from datetime import datetime, timezone
        for field, value in updates.items():
            if field in ALLOWED_UPDATE_FIELDS and hasattr(department, field):
                setattr(department, field, value)

        # Always update the updated_at timestamp
        department.updated_at = datetime.now(timezone.utc)

        await self.session.flush()
        await self.session.refresh(department)

        # Reload with relationships to avoid lazy loading issues
        return await self.get_by_id(department.id)

    async def soft_delete_department(self, department_id: UUID, deleted_by: Optional[UUID] = None) -> bool:
        """
        Soft delete a department.

        Args:
            department_id: Department ID
            deleted_by: User who deleted the department

        Returns:
            True if deleted successfully, False if not found
        """
        department = await self.get_by_id(department_id)
        if not department:
            return False

        # Check if department has children
        children = await self.get_children_departments(department_id)
        if children:
            raise ValueError("Cannot delete department that has child departments")

        # Soft delete
        from datetime import datetime, timezone
        department.deleted_at = datetime.now(timezone.utc)
        department.deleted_by = deleted_by

        await self.session.flush()

        return True