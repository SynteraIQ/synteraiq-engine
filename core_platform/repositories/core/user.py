# core_platform/repositories/user_repository.py

from __future__ import annotations
from typing import Optional, List, Tuple
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, exists, and_, or_, func
from sqlalchemy.orm import selectinload

from ..base_repository import BaseRepository
from core_platform.entities.core.user import User
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
from core_platform.entities.enums import UserStatus


class UserRepository(BaseRepository[User]):
    """Repository for user data operations (users are global; memberships grant scope)."""

    def __init__(self, session):
        super().__init__(User, session)

    # ========== Unique Lookups ==========

    async def get_by_email(self, email: str) -> Optional[User]:
        """Get a user by email (case-insensitive)."""
        stmt = (
            select(User)
            .where(
                func.lower(User.email) == func.lower(func.cast(email, User.email.type))
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def exists_by_email(self, email: str, include_deleted: bool = False) -> bool:
        """Check if a user exists by email (case-insensitive)."""
        cond = func.lower(User.email) == func.lower(func.cast(email, User.email.type))
        if include_deleted:
            stmt = select(exists().where(cond))
        else:
            stmt = select(exists().where(cond))
        res = await self.session.execute(stmt)
        return bool(res.scalar_one())

    async def get_by_sso(self, provider: str, sso_id: str) -> Optional[User]:
        """Lookup a user by SSO identity."""
        stmt = (
            select(User)
            .where(
                and_(
                    User.sso_provider == provider,
                    User.sso_id == sso_id,
                )
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    # ========== Membership Scopes ==========

    async def list_for_account(self, account_id: UUID) -> List[User]:
        """All users that belong to an account (via AccountMembership)."""
        stmt = (
            select(User)
            .join(AccountMembership, AccountMembership.user_id == User.id)
            .where(
                AccountMembership.account_id == account_id
            )
            .options(selectinload(User.user_roles))  # optional: eager-load roles if defined
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_for_workspace(self, workspace_id: UUID) -> List[User]:
        """All users that belong to a workspace (via WorkspaceMembership)."""
        stmt = (
            select(User)
            .join(WorkspaceMembership, WorkspaceMembership.user_id == User.id)
            .where(
                WorkspaceMembership.workspace_id == workspace_id
            )
            .options(selectinload(User.user_roles))  # optional
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    # ========== Search & Pagination ==========

    async def search_users(
        self,
        search: Optional[str] = None,
        status: Optional[UserStatus] = None,
        created_after: Optional[datetime] = None,
        created_before: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
        order_by: str = "created_at",
        order_desc: bool = True,
    ) -> Tuple[List[User], int, int]:
        """
        Search users with filters & pagination.
        Returns (items, total, pages).
        """
        page = max(1, page)
        page_size = max(1, page_size)

        base = select(User)
        count = select(func.count(User.id))

        # Text search (email, display_name, first/last)
        if search:
            like = f"%{search}%"
            cond = or_(
                User.email.ilike(like),
                User.display_name.ilike(like),
                User.first_name.ilike(like),
                User.last_name.ilike(like),
            )
            base = base.where(cond)
            count = count.where(cond)

        # Filters
        if status:
            base = base.where(User.status == status)
            count = count.where(User.status == status)
        if created_after:
            base = base.where(User.created_at >= created_after)
            count = count.where(User.created_at >= created_after)
        if created_before:
            base = base.where(User.created_at <= created_before)
            count = count.where(User.created_at <= created_before)

        # Count
        total = int((await self.session.execute(count)).scalar_one() or 0)

        # Order
        if hasattr(User, order_by):
            col = getattr(User, order_by)
            base = base.order_by(col.desc() if order_desc else col.asc())

        # Page
        base = base.offset((page - 1) * page_size).limit(page_size)

        items = list((await self.session.execute(base)).scalars().all())
        pages = (total + page_size - 1) // page_size
        return items, total, pages

    # ========== Health Check ==========
    
    async def get_health_check(self) -> dict:
        """Get repository health check data for monitoring."""
        from typing import Dict, Any
        
        # Get basic counts
        total_users = await self.count()
        active_users = await self.count(status=UserStatus.ACTIVE)
        
        # Get cache stats if available
        cache_stats = self.get_cache_stats() if hasattr(self, 'get_cache_stats') else {}
        
        return {
            "repository": "UserRepository",
            "total_records": total_users,
            "active_records": active_users,
            "cache": cache_stats
        }

    # ========== Utilities ==========

    async def suggest_unique_username(self, base: str, max_attempts: int = 25) -> str:
        """
        Create a URL/handle-safe username suggestion that doesn't collide (case-insensitive).
        Prefers base, then base-1, base-2, ..., then random suffix.
        """
        import re, random, string

        slug = re.sub(r"[^a-z0-9._-]", "", (base or "").lower())
        slug = re.sub(r"[-._]{2,}", "-", slug).strip("-._") or "user"

        if not await self._username_exists(slug):
            return slug

        for i in range(1, max_attempts + 1):
            candidate = f"{slug}-{i}"
            if not await self._username_exists(candidate):
                return candidate

        # random suffix fallback
        for _ in range(10):
            suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
            candidate = f"{slug}-{suffix}"
            if not await self._username_exists(candidate):
                return candidate

        # last resort: timestamp
        from datetime import datetime, timezone
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"{slug}-{ts}"

    async def _username_exists(self, username: str) -> bool:
        """Case-insensitive username existence check (if your model has username)."""
        if not self._has_attr("username"):
            return False
        stmt = select(
            exists().where(
                func.lower(User.username) == func.lower(func.cast(username, User.username.type))
            )
        )
        res = await self.session.execute(stmt)
        return bool(res.scalar_one())
