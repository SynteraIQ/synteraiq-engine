from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select, and_, func, exists, update, delete
from sqlalchemy.orm import selectinload

from ..base_repository import BaseRepository
from core_platform.entities.core.memberships import AccountMembership
from core_platform.entities.enums import MembershipStatus  # ACTIVE / INVITED / SUSPENDED


class AccountMembershipRepository(BaseRepository[AccountMembership]):
    """Repo for account-level memberships (has single UUID id via BaseEntity)."""

    def __init__(self, session):
        super().__init__(AccountMembership, session)

    # ---------- Lookups ----------

    async def get(self, account_id: UUID, user_id: UUID) -> Optional[AccountMembership]:
        stmt = (
            select(AccountMembership)
            .where(and_(AccountMembership.account_id == account_id, AccountMembership.user_id == user_id))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def exists(self, account_id: UUID, user_id: UUID) -> bool:
        stmt = select(
            exists().where(and_(AccountMembership.account_id == account_id, AccountMembership.user_id == user_id))
        )
        res = await self.session.execute(stmt)
        return bool(res.scalar_one())

    async def get_by_username(self, account_id: UUID, username: str) -> Optional[AccountMembership]:
        stmt = (
            select(AccountMembership)
            .where(
                and_(
                    AccountMembership.account_id == account_id,
                    func.lower(AccountMembership.username)
                    == func.lower(func.cast(username, AccountMembership.username.type)),
                )
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    # ---------- Lists / Counts ----------

    async def list_users(self, account_id: UUID, offset: int = 0, limit: int = 50) -> List[AccountMembership]:
        stmt = (
            select(AccountMembership)
            .where(AccountMembership.account_id == account_id)
            .order_by(AccountMembership.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_accounts_for_user(self, user_id: UUID) -> List[AccountMembership]:
        stmt = select(AccountMembership).where(AccountMembership.user_id == user_id)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())
    
    async def get_user_membership(self, user_id: UUID) -> Optional[AccountMembership]:
        """Get the first (primary) account membership for a user."""
        stmt = (
            select(AccountMembership)
            .where(AccountMembership.user_id == user_id)
            .order_by(AccountMembership.created_at.asc())
            .limit(1)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def count_users(self, account_id: UUID, active_only: bool = False) -> int:
        from sqlalchemy import select, func
        cond = [AccountMembership.account_id == account_id]
        if active_only:
            cond.append(
                AccountMembership.status
                == (MembershipStatus.ACTIVE.value if hasattr(MembershipStatus, "value") else "ACTIVE")
            )
        stmt = select(func.count(AccountMembership.user_id)).where(and_(*cond))
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    # ---------- Mutations ----------

    async def upsert(
        self,
        account_id: UUID,
        user_id: UUID,
        *,
        status: str | MembershipStatus = "active",
        username: str | None = None,
        display_name_override: str | None = None,
        role_hint: str | None = None,
        meta: Dict[str, Any]| None = None,
    ) -> AccountMembership:
        """Create membership if missing, else update provided fields."""
        row = await self.get(account_id, user_id)
        status_val = status.value if hasattr(status, "value") else status
        if row:
            patch = {
                "status": status_val,
            }
            if username is not None:
                patch["username"] = username
            if display_name_override is not None:
                patch["display_name_override"] = display_name_override
            if role_hint is not None:
                patch["role_hint"] = role_hint
            if meta is not None:
                patch["attributes"] = meta  # Map meta to attributes field
            return await self.update_by_id(row.id, **patch)

        # create new
        return await self.create(
            account_id=account_id,
            user_id=user_id,
            username=username,
            display_name_override=display_name_override,
            role_hint=role_hint,
            status=status_val,
            attributes=meta or {},  # Map meta to attributes field
        )

    async def remove(self, account_id: UUID, user_id: UUID) -> bool:
        """Hard-delete membership row."""
        from sqlalchemy import delete
        stmt = delete(AccountMembership).where(
            and_(AccountMembership.account_id == account_id, AccountMembership.user_id == user_id)
        )
        res = await self.session.execute(stmt)
        await self.flush()
        return bool(res.rowcount)
