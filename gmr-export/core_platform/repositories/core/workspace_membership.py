from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select, and_, exists, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.entities.enums import MembershipStatus  # ACTIVE / INVITED / SUSPENDED


class WorkspaceMembershipRepository:
    """
    Repo for workspace memberships.
    NOTE: composite PK (workspace_id, user_id), no 'id' column, so we do not inherit BaseRepository.
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    # ---------- Lookups ----------

    async def get(self, workspace_id: UUID, user_id: UUID) -> Optional[WorkspaceMembership]:
        stmt = select(WorkspaceMembership).where(
            and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def exists(self, workspace_id: UUID, user_id: UUID) -> bool:
        stmt = select(
            exists().where(
                and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id)
            )
        )
        res = await self.session.execute(stmt)
        return bool(res.scalar_one())

    # ---------- Lists / Counts ----------

    async def list_users(self, workspace_id: UUID) -> List[WorkspaceMembership]:
        stmt = (
            select(WorkspaceMembership)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(WorkspaceMembership.created_at.desc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_workspaces_for_user(self, user_id: UUID) -> List[WorkspaceMembership]:
        stmt = select(WorkspaceMembership).where(WorkspaceMembership.user_id == user_id)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def count_users(self, workspace_id: UUID, active_only: bool = True) -> int:
        cond = [WorkspaceMembership.workspace_id == workspace_id]
        if active_only:
            cond.append(
                WorkspaceMembership.status
                == (MembershipStatus.ACTIVE.value if hasattr(MembershipStatus, "ACTIVE") else "ACTIVE")
            )
        stmt = select(func.count(WorkspaceMembership.user_id)).where(and_(*cond))
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    # ---------- Mutations ----------

    async def add(
        self,
        workspace_id: UUID,
        user_id: UUID,
        *,
        status: str | MembershipStatus = "active",
        meta: Dict[str, Any]| None = None,
        created_by: Optional[UUID] = None,
    ) -> WorkspaceMembership:
        row = await self.get(workspace_id, user_id)
        status_val = status.value if hasattr(status, "value") else status
        status_db = (status_val or "active").lower()
        if row:
            # revive/update
            values = {"status": status_db}
            if meta is not None:
                values["attributes"] = meta  # Fixed: use 'attributes' not 'meta'
            await self.session.execute(
                update(WorkspaceMembership)
                .where(
                    and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id)
                )
                .values(**values)
            )
            await self.session.flush()
            return await self.get(workspace_id, user_id)

        # create new
        row = WorkspaceMembership(
            workspace_id=workspace_id,
            user_id=user_id,
            status=status_db,
            attributes=meta or {},  # Fixed: use 'attributes' not 'meta'
            created_by=created_by,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def add_user_to_workspace(
        self,
        *,
        workspace_id: UUID,
        user_id: UUID,
        role: str = "member",
        created_by: Optional[UUID] = None,
    ) -> WorkspaceMembership:
        """
        Convenience helper to add a user to a workspace with defaults,
        mirroring department repository ergonomics.
        """
        meta: Dict[str, Any] = {"role": role} if role else {}
        return await self.add(
            workspace_id=workspace_id,
            user_id=user_id,
            status="active",
            meta=meta,
            created_by=created_by,
        )

    async def remove(self, workspace_id: UUID, user_id: UUID, *, hard: bool = False) -> bool:
        """Soft remove (status=SUSPENDED) or hard delete the row."""
        if hard:
            stmt = delete(WorkspaceMembership).where(
                and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id)
            )
            res = await self.session.execute(stmt)
            await self.session.flush()
            return bool(res.rowcount)

        # soft => set status to SUSPENDED
        suspended = MembershipStatus.SUSPENDED.value if hasattr(MembershipStatus, "SUSPENDED") else "SUSPENDED"
        suspended = (suspended or "suspended").lower()
        stmt = (
            update(WorkspaceMembership)
            .where(and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id))
            .values(status=suspended)
        )
        res = await self.session.execute(stmt)
        await self.session.flush()
        return bool(res.rowcount)

    async def set_status(self, workspace_id: UUID, user_id: UUID, status: str | MembershipStatus) -> bool:
        status_val = status.value if hasattr(status, "value") else status
        status_db = (status_val or "active").lower()
        stmt = (
            update(WorkspaceMembership)
            .where(and_(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id))
            .values(status=status_db)
        )
        res = await self.session.execute(stmt)
        await self.session.flush()
        return bool(res.rowcount)

    async def count_members(self, workspace_id: UUID) -> int:
        """
        Count active members in a workspace.

        Args:
            workspace_id: Workspace ID

        Returns:
            Number of active members
        """
        from sqlalchemy import func, and_

        stmt = select(func.count(WorkspaceMembership.user_id)).where(
            and_(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == 'active'
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0
