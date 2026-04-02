from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select, and_, exists, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.memberships import DepartmentMembership


class DepartmentMembershipRepository:
    """
    Repository for department memberships.
    NOTE: composite PK (department_id, user_id), no 'id' column, so we do not inherit BaseRepository.
    Manages many-to-many relationship between users and departments.
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    # ---------- Lookups ----------

    async def get(self, department_id: UUID, user_id: UUID) -> Optional[DepartmentMembership]:
        """Get a specific department membership."""
        stmt = select(DepartmentMembership).where(
            and_(DepartmentMembership.department_id == department_id, DepartmentMembership.user_id == user_id)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def exists(self, department_id: UUID, user_id: UUID) -> bool:
        """Check if a department membership exists."""
        stmt = select(
            exists().where(
                and_(DepartmentMembership.department_id == department_id, DepartmentMembership.user_id == user_id)
            )
        )
        res = await self.session.execute(stmt)
        return bool(res.scalar_one())

    # ---------- Lists / Counts ----------

    async def list_users(
        self,
        department_id: UUID,
        active_only: bool = False,
        include_user_details: bool = False,
    ) -> List[DepartmentMembership]:
        """List all users in a department."""
        from sqlalchemy.orm import selectinload

        stmt = select(DepartmentMembership).where(DepartmentMembership.department_id == department_id)

        if active_only:
            stmt = stmt.where(DepartmentMembership.status == 'active')

        if include_user_details:
            stmt = stmt.options(selectinload(DepartmentMembership.user))

        stmt = stmt.order_by(DepartmentMembership.created_at.desc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_departments_for_user(self, user_id: UUID, active_only: bool = False) -> List[DepartmentMembership]:
        """List all departments for a user."""
        stmt = select(DepartmentMembership).where(DepartmentMembership.user_id == user_id)

        if active_only:
            stmt = stmt.where(DepartmentMembership.status == 'active')

        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_departments_with_details(self, user_id: UUID, active_only: bool = True) -> List[tuple[DepartmentMembership, Any]]:
        """
        Get departments for a user with full department details.

        Returns tuples of (DepartmentMembership, Department).

        Args:
            user_id: User UUID
            active_only: Only return active memberships

        Returns:
            List of (DepartmentMembership, Department) tuples
        """
        from core_platform.entities.core.department import Department
        from sqlalchemy.orm import joinedload

        stmt = select(DepartmentMembership, Department).join(
            Department, DepartmentMembership.department_id == Department.id
        ).where(DepartmentMembership.user_id == user_id)

        if active_only:
            stmt = stmt.where(DepartmentMembership.status == 'active')

        res = await self.session.execute(stmt)
        return list(res.all())

    async def list_users_by_role(self, department_id: UUID, role: str) -> List[DepartmentMembership]:
        """List all users in a department with a specific role."""
        stmt = (
            select(DepartmentMembership)
            .where(
                and_(
                    DepartmentMembership.department_id == department_id,
                    DepartmentMembership.role == role,
                    DepartmentMembership.status == 'active'
                )
            )
            .order_by(DepartmentMembership.created_at.desc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def count_users(self, department_id: UUID, active_only: bool = True) -> int:
        """Count users in a department."""
        cond = [DepartmentMembership.department_id == department_id]
        if active_only:
            cond.append(DepartmentMembership.status == 'active')
        stmt = select(func.count(DepartmentMembership.user_id)).where(and_(*cond))
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    async def count_departments_for_user(self, user_id: UUID, active_only: bool = True) -> int:
        """Count departments for a user."""
        cond = [DepartmentMembership.user_id == user_id]
        if active_only:
            cond.append(DepartmentMembership.status == 'active')
        stmt = select(func.count(DepartmentMembership.department_id)).where(and_(*cond))
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    # ---------- Mutations ----------

    async def add(
        self,
        department_id: UUID,
        user_id: UUID,
        *,
        role: str = 'member',
        status: str = 'active',
        meta: Dict[str, Any] | None = None,
        created_by: Optional[UUID] = None,
    ) -> DepartmentMembership:
        """Add a user to a department or update existing membership."""
        row = await self.get(department_id, user_id)

        if row:
            # Update existing membership
            values = {"status": status, "role": role}
            if meta is not None:
                values["attributes"] = meta
            if created_by is not None:
                values["updated_by"] = created_by

            await self.session.execute(
                update(DepartmentMembership)
                .where(
                    and_(
                        DepartmentMembership.department_id == department_id,
                        DepartmentMembership.user_id == user_id
                    )
                )
                .values(**values)
            )
            await self.session.flush()
            return await self.get(department_id, user_id)

        # Create new membership
        row = DepartmentMembership(
            department_id=department_id,
            user_id=user_id,
            role=role,
            status=status,
            attributes=meta or {},
            created_by=created_by,
            updated_by=created_by,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def create(
        self,
        department_id: UUID,
        user_id: UUID,
        role: str = 'member',
        status: str = 'active',
        created_by: Optional[UUID] = None,
        **kwargs
    ) -> DepartmentMembership:
        """Create a new department membership (alias for add)."""
        return await self.add(
            department_id=department_id,
            user_id=user_id,
            role=role,
            status=status,
            created_by=created_by,
            meta=kwargs.get('meta', {})
        )

    async def remove(self, department_id: UUID, user_id: UUID, *, hard: bool = False) -> bool:
        """Remove a user from a department (soft or hard delete)."""
        if hard:
            # Hard delete - remove the row completely
            stmt = delete(DepartmentMembership).where(
                and_(
                    DepartmentMembership.department_id == department_id,
                    DepartmentMembership.user_id == user_id
                )
            )
            res = await self.session.execute(stmt)
            await self.session.flush()
            return bool(res.rowcount)

        # Soft delete - set status to inactive
        stmt = (
            update(DepartmentMembership)
            .where(
                and_(
                    DepartmentMembership.department_id == department_id,
                    DepartmentMembership.user_id == user_id
                )
            )
            .values(status='inactive')
        )
        res = await self.session.execute(stmt)
        await self.session.flush()
        return bool(res.rowcount)

    async def set_status(self, department_id: UUID, user_id: UUID, status: str) -> bool:
        """Update the status of a department membership."""
        stmt = (
            update(DepartmentMembership)
            .where(
                and_(
                    DepartmentMembership.department_id == department_id,
                    DepartmentMembership.user_id == user_id
                )
            )
            .values(status=status)
        )
        res = await self.session.execute(stmt)
        await self.session.flush()
        return bool(res.rowcount)

    async def set_role(self, department_id: UUID, user_id: UUID, role: str) -> bool:
        """Update the role of a user in a department."""
        stmt = (
            update(DepartmentMembership)
            .where(
                and_(
                    DepartmentMembership.department_id == department_id,
                    DepartmentMembership.user_id == user_id
                )
            )
            .values(role=role)
        )
        res = await self.session.execute(stmt)
        await self.session.flush()
        return bool(res.rowcount)

    async def add_user_to_department(
        self,
        department_id: UUID,
        user_id: UUID,
        role: str = 'member',
        created_by: Optional[UUID] = None
    ) -> DepartmentMembership:
        """Helper method to add user to department with default settings."""
        return await self.add(
            department_id=department_id,
            user_id=user_id,
            role=role,
            status='active',
            created_by=created_by
        )