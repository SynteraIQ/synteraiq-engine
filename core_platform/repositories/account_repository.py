# core_platform/repositories/account_repository.py

from __future__ import annotations
from typing import Optional, List, Tuple, Dict, Any
from uuid import UUID
from datetime import datetime, timezone
import time

from sqlalchemy import select, exists, or_, func
from sqlalchemy.orm import selectinload

from .base_repository import BaseRepository
from .cache_mixin import CacheMixin
from .monitoring import MonitoredRepository
from core_platform.entities.account import Account
from core_platform.entities.memberships import AccountMembership
from core_platform.entities.enums import AccountStatus, AccountType


class AccountRepository(BaseRepository[Account], CacheMixin, MonitoredRepository):
    """Repository for account data operations with caching and monitoring."""

    def __init__(self, session):
        BaseRepository.__init__(self, Account, session)
        CacheMixin.__init__(self, cache_ttl=300)  # 5 minute cache
        MonitoredRepository.__init__(self)
        self._model_name = "Account"  # For monitoring

    # ========== Unique Lookups ==========

    async def get_by_slug(self, slug: str, use_cache: bool = True) -> Optional[Account]:
        """Get account by slug (case-insensitive) with optional caching."""
        # Check cache
        cache_key = self._make_cache_key("get_by_slug", slug)
        if use_cache:
            cached = self._get_cached(cache_key)
            if cached is not None:
                return cached
        
        # Track query time
        start_time = time.time()
        
        stmt = (
            select(Account)
            .where(
                func.lower(Account.slug) == func.lower(func.cast(slug, Account.slug.type))
            )
        )
        res = await self.session.execute(stmt)
        result = res.scalar_one_or_none()
        
        # Track metrics
        self._track_query_time("get_by_slug", start_time)
        
        # Cache result
        if use_cache and result:
            self._set_cached(cache_key, result)
        
        return result

    async def exists_by_slug(self, slug: str) -> bool:
        """Check if an account with slug exists (case-insensitive)."""
        start_time = time.time()
        
        stmt = select(
            exists().where(
                func.lower(Account.slug) == func.lower(func.cast(slug, Account.slug.type))
            )
        )
        res = await self.session.execute(stmt)
        result = bool(res.scalar_one())
        
        # Track metrics
        self._track_query_time("exists_by_slug", start_time)
        return result

    async def list_for_user(self, user_id: UUID) -> List[Account]:
        """List accounts a user belongs to (via account memberships)."""
        # Check cache
        cache_key = self._make_cache_key("list_for_user", user_id)
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached
        
        start_time = time.time()
        
        stmt = (
            select(Account)
            .join(AccountMembership, AccountMembership.account_id == Account.id)
            .where(
                AccountMembership.user_id == user_id,
            )
            .options(
                selectinload(Account.workspaces),
                selectinload(Account.memberships),
            )
        )
        res = await self.session.execute(stmt)
        result = list(res.scalars().all())
        
        # Track metrics
        self._track_query_time("list_for_user", start_time)
        
        # Cache result
        if result:
            self._set_cached(cache_key, result)
        
        return result

    # ========== Account Search ==========

    async def search_accounts(
        self,
        search: Optional[str] = None,
        status: Optional[AccountStatus] = None,
        type: Optional[AccountType] = None,
        created_after: Optional[datetime] = None,
        created_before: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
        order_by: str = "created_at",
        order_desc: bool = True,
    ) -> Tuple[List[Account], int, int]:
        """
        Search accounts with filters & pagination.
        Returns (items, total, pages).
        """
        start_time = time.time()
        
        page = max(1, page)
        page_size = max(1, page_size)

        base = select(Account)
        count = select(func.count(Account.id))

        # Text search
        if search:
            like = f"%{search}%"
            cond = or_(
                Account.name.ilike(like),
                Account.slug.ilike(like),
                Account.display_name.ilike(like),
                Account.primary_email.ilike(like),
            )
            base = base.where(cond)
            count = count.where(cond)

        # Filters
        if status:
            base = base.where(Account.status == status)
            count = count.where(Account.status == status)
        if type:
            base = base.where(Account.type == type)
            count = count.where(Account.type == type)
        if created_after:
            base = base.where(Account.created_at >= created_after)
            count = count.where(Account.created_at >= created_after)
        if created_before:
            base = base.where(Account.created_at <= created_before)
            count = count.where(Account.created_at <= created_before)

        # Count
        total = int((await self.session.execute(count)).scalar_one() or 0)

        # Order
        if hasattr(Account, order_by):
            col = getattr(Account, order_by)
            base = base.order_by(col.desc() if order_desc else col.asc())

        # Page
        base = base.offset((page - 1) * page_size).limit(page_size)

        items = list((await self.session.execute(base)).scalars().all())
        pages = (total + page_size - 1) // page_size
        
        # Track metrics
        self._track_query_time("search_accounts", start_time)
        
        return items, total, pages
    
    async def get_health_check(self) -> Dict[str, Any]:
        """Get repository health check data for monitoring."""
        # Get basic counts
        total_accounts = await self.count()
        active_accounts = await self.count(status=AccountStatus.ACTIVE)
        
        # Get cache stats
        cache_stats = self.get_cache_stats()
        
        # Get monitor stats
        monitor_stats = self.monitor.get_stats()
        
        return {
            "repository": "AccountRepository",
            "total_accounts": total_accounts,
            "active_accounts": active_accounts,
            "cache": cache_stats,
            "performance": monitor_stats
        }

    # ========== Slug Generation ==========

    async def generate_unique_slug(self, base_slug: str, max_attempts: int = 10) -> str:
        """
        Generate a unique slug based on base_slug.
        Respects case-insensitive uniqueness.
        """
        import re, random, string

        slug = re.sub(r"[^a-z0-9-]", "", (base_slug or "").lower())
        slug = re.sub(r"-{2,}", "-", slug).strip("-") or "account"

        if not await self.exists_by_slug(slug):
            return slug

        # numeric suffixes
        for i in range(1, max_attempts + 1):
            candidate = f"{slug}-{i}"
            if not await self.exists_by_slug(candidate):
                return candidate

        # random suffix
        for _ in range(max_attempts):
            suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
            candidate = f"{slug}-{suffix}"
            if not await self.exists_by_slug(candidate):
                return candidate

        # timestamp fallback (tz-aware)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"{slug}-{ts}"
    
    # ========== Cache Invalidation ==========
    
    async def create(self, **kwargs) -> Account:
        """Create account and invalidate relevant caches."""
        result = await super().create(**kwargs)
        # Invalidate list caches
        self._invalidate_cache("list_")
        self._invalidate_cache("search_")
        return result
    
    async def update(self, entity: Account, **kwargs) -> Account:
        """Update account and invalidate relevant caches."""
        result = await super().update(entity, **kwargs)
        # Invalidate specific account caches
        self._invalidate_cache(str(entity.id))
        self._invalidate_cache(entity.slug if hasattr(entity, 'slug') else "")
        # Invalidate list caches
        self._invalidate_cache("list_")
        self._invalidate_cache("search_")
        return result
    
    async def delete(self, entity: Account) -> bool:
        """Delete account and invalidate relevant caches."""
        result = await super().delete(entity)
        # Invalidate all caches for this account
        self._invalidate_cache(str(entity.id))
        self._invalidate_cache(entity.slug if hasattr(entity, 'slug') else "")
        self._invalidate_cache("list_")
        self._invalidate_cache("search_")
        return result
    
    async def soft_delete(self, entity: Account) -> Account:
        """Soft delete account and invalidate relevant caches."""
        result = await super().soft_delete(entity)
        # Invalidate all caches for this account
        self._invalidate_cache(str(entity.id))
        self._invalidate_cache(entity.slug if hasattr(entity, 'slug') else "")
        self._invalidate_cache("list_")
        self._invalidate_cache("search_")
        return result
    
    # ========== Bulk Operations ==========
    
    async def bulk_create(self, accounts_data: List[Dict[str, Any]]) -> List[Account]:
        """Bulk create accounts for efficiency."""
        from sqlalchemy import insert
        
        start_time = time.time()
        
        # Prepare data
        for data in accounts_data:
            if 'created_at' not in data:
                data['created_at'] = datetime.now(timezone.utc)
            if 'updated_at' not in data:
                data['updated_at'] = datetime.now(timezone.utc)
        
        # Bulk insert
        stmt = insert(Account).values(accounts_data).returning(Account)
        result = await self.session.execute(stmt)
        accounts = list(result.scalars().all())
        
        # Track metrics
        self._track_query_time(f"bulk_create_{len(accounts_data)}", start_time)
        
        # Invalidate caches
        self._invalidate_cache("list_")
        self._invalidate_cache("search_")
        
        return accounts
    
    async def bulk_update_status(self, account_ids: List[UUID], status: AccountStatus) -> int:
        """Bulk update account status."""
        from sqlalchemy import update
        
        start_time = time.time()
        
        stmt = (
            update(Account)
            .where(Account.id.in_(account_ids))
            .values(status=status, updated_at=datetime.now(timezone.utc))
        )
        result = await self.session.execute(stmt)
        
        # Track metrics
        self._track_query_time(f"bulk_update_status_{len(account_ids)}", start_time)
        
        # Invalidate caches for affected accounts
        for account_id in account_ids:
            self._invalidate_cache(str(account_id))
        self._invalidate_cache("list_")
        self._invalidate_cache("search_")
        
        return result.rowcount
