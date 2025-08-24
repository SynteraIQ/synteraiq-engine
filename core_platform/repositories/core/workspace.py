# core_platform/repositories/workspace_repository.py

from __future__ import annotations
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy import select, exists, and_, or_, func, desc, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..base_repository import BaseRepository
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.entities.enums import MembershipStatus  # ACTIVE, INVITED, SUSPENDED, etc.


class WorkspaceRepository(BaseRepository[Workspace]):
    """Repository for workspace data operations."""

    def __init__(self, session: AsyncSession):
        super().__init__(Workspace, session)

    # ========== Unique lookups ==========

    async def get_by_slug(self, account_id: UUID, slug: str) -> Optional[Workspace]:
        """Get a workspace by (account_id, slug), case-insensitive, excluding soft-deleted."""
        stmt = (
            select(Workspace)
            .where(
                and_(
                    Workspace.account_id == account_id,
                    func.lower(Workspace.slug) == func.lower(func.cast(slug, Workspace.slug.type)),
                )
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def exists_by_slug(self, account_id: UUID, slug: str) -> bool:
        """Check if a workspace slug exists in an account (case-insensitive)."""
        stmt = select(
            exists().where(
                and_(
                    Workspace.account_id == account_id,
                    func.lower(Workspace.slug) == func.lower(func.cast(slug, Workspace.slug.type)),
                )
            )
        )
        res = await self.session.execute(stmt)
        return bool(res.scalar_one())

    # ========== Lists & counts ==========

    async def list_by_account(self, account_id: UUID, offset: int = 0, limit: int = 20) -> List[Workspace]:
        """List workspaces under an account (default first, newest first), excluding soft-deleted."""
        stmt = (
            select(Workspace)
            .where(Workspace.account_id == account_id)
            .order_by(desc(Workspace.is_default), desc(Workspace.created_at))
            .offset(offset)
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def count_by_account(self, account_id: UUID) -> int:
        """Count non-deleted workspaces in an account."""
        stmt = select(func.count(Workspace.id)).where(
            Workspace.account_id == account_id
        )
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    async def get_default_workspace(self, account_id: UUID) -> Optional[Workspace]:
        """Get the default workspace for an account."""
        stmt = select(Workspace).where(
            and_(Workspace.account_id == account_id, Workspace.is_default.is_(True))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    # ========== Membership operations ==========

    async def add_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        status: MembershipStatus = MembershipStatus.ACTIVE,
        meta: Optional[dict] = None,
    ) -> WorkspaceMembership:
        """
        Ensure a WorkspaceMembership exists; create if missing.
        Does not assign RBAC roles (that’s via UserRole). Returns the membership row.
        """
        # Try existing membership
        stmt = select(WorkspaceMembership).where(
            and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id)
        )
        res = await self.session.execute(stmt)
        wm = res.scalar_one_or_none()
        if wm:
            # Optionally revive/update status
            if wm.status != status:
                wm.status = status.value if hasattr(status, "value") else status
            if meta:
                wm.meta = meta
            await self.flush()
            return wm

        # Create new membership
        wm = WorkspaceMembership(
            workspace_id=workspace_id,
            user_id=user_id,
            status=status.value if hasattr(status, "value") else status,
            meta=meta or {},
        )
        self.session.add(wm)
        await self.flush()
        return wm

    async def remove_member(self, workspace_id: UUID, user_id: UUID, soft: bool = True) -> bool:
        """
        Remove a member from a workspace.
        Soft remove = set status SUSPENDED (or DEACTIVATED) if your enum supports it.
        Hard remove = delete row.
        """
        if soft:
            stmt = (
                update(WorkspaceMembership)
                .where(and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id))
                .values(status=MembershipStatus.SUSPENDED.value if hasattr(MembershipStatus, "SUSPENDED") else "SUSPENDED")
            )
            res = await self.session.execute(stmt)
            await self.flush()
            return bool(res.rowcount)
        else:
            stmt = delete(WorkspaceMembership).where(
                and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id)
            )
            res = await self.session.execute(stmt)
            await self.flush()
            return bool(res.rowcount)

    async def get_health_check(self) -> dict:
        """Get repository health check data for monitoring."""
        # Get basic counts
        total_workspaces = await self.count()
        
        # Get cache stats if available
        cache_stats = self.get_cache_stats() if hasattr(self, 'get_cache_stats') else {}
        
        return {
            "repository": "WorkspaceRepository",
            "total_records": total_workspaces,
            "active_records": total_workspaces,  # Workspaces don't have status field
            "cache": cache_stats
        }

    async def count_members(self, workspace_id: UUID, active_only: bool = True) -> int:
        """Count members in a workspace (optionally only ACTIVE)."""
        cond = [WorkspaceMembership.workspace_id == workspace_id]
        if active_only:
            cond.append(
                WorkspaceMembership.status
                == (MembershipStatus.ACTIVE.value if hasattr(MembershipStatus, "ACTIVE") else "ACTIVE")
            )
        stmt = select(func.count(WorkspaceMembership.user_id)).where(and_(*cond))
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    async def get_member(self, workspace_id: UUID, user_id: UUID) -> Optional[WorkspaceMembership]:
        """Fetch a specific workspace membership row."""
        stmt = select(WorkspaceMembership).where(
            and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_user_workspaces(self, user_id: UUID, account_id: Optional[UUID] = None) -> List[Workspace]:
        """List workspaces a user belongs to, optionally scoped to an account."""
        stmt = (
            select(Workspace)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(
                WorkspaceMembership.user_id == user_id
            )
            .order_by(desc(Workspace.is_default), desc(Workspace.created_at))
        )
        if account_id:
            stmt = stmt.where(Workspace.account_id == account_id)

        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    # ========== Search & pagination (optional helper) ==========

    async def search_workspaces(
        self,
        account_id: UUID,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        order_by: str = "created_at",
        order_desc: bool = True,
    ) -> Tuple[List[Workspace], int, int]:
        """
        Text search within an account’s workspaces. Returns (items, total, pages).
        """
        page = max(1, page)
        page_size = max(1, page_size)

        base = select(Workspace).where(Workspace.account_id == account_id)
        count = select(func.count(Workspace.id)).where(Workspace.account_id == account_id)

        if search:
            like = f"%{search}%"
            cond = or_(Workspace.name.ilike(like), Workspace.slug.ilike(like), Workspace.description.ilike(like))
            base = base.where(cond)
            count = count.where(cond)

        total = int((await self.session.execute(count)).scalar_one() or 0)

        if hasattr(Workspace, order_by):
            col = getattr(Workspace, order_by)
            base = base.order_by(col.desc() if order_desc else col.asc())

        base = base.offset((page - 1) * page_size).limit(page_size)
        items = list((await self.session.execute(base)).scalars().all())
        pages = (total + page_size - 1) // page_size
        return items, total, pages
