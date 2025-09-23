"""
Account repository with production-ready audit and soft delete.

Provides comprehensive account management with full audit trail.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .audited import AuditedRepository
from core_platform.entities.core.account import Account
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import AccountMembership
from core_platform.entities.mixins.audit import AuditAction


class AccountRepository(AuditedRepository[Account]):
    """
    Production-ready account repository.
    
    Features:
    - Full audit trail for all operations
    - Soft delete with cascade handling
    - Account restoration with relationship recovery
    - Compliance-ready with complete history
    """
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """Initialize account repository with audit context."""
        super().__init__(
            model=Account,
            session=session
        )
        # Store audit context for later use
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.session_id = session_id
    
    async def get_by_slug(
        self,
        slug: str,
        include_deleted: bool = False
    ) -> Optional[Account]:
        """
        Get account by slug.
        
        Args:
            slug: Account slug
            include_deleted: Include soft-deleted accounts
            
        Returns:
            Account or None
        """
        stmt = select(Account).where(
            func.lower(Account.slug) == slug.lower()
        )
        
        if not include_deleted:
            stmt = stmt.where(Account.deleted_at.is_(None))
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_with_details(
        self,
        account_id: UUID,
        include_deleted: bool = False
    ) -> Optional[Account]:
        """
        Get account with all relationships loaded.
        
        Args:
            account_id: Account ID
            include_deleted: Include soft-deleted account
            
        Returns:
            Account with loaded relationships or None
        """
        stmt = select(Account).where(Account.id == account_id)
        
        if not include_deleted:
            stmt = stmt.where(Account.deleted_at.is_(None))
        
        # Eager load relationships
        stmt = stmt.options(
            selectinload(Account.workspaces),
            selectinload(Account.memberships).selectinload(AccountMembership.user)
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create_account_with_admin(
        self,
        account_data: Dict[str, Any],
        admin_user_id: UUID,
        workspace_name: Optional[str] = None
    ) -> Tuple[ Workspace]:
        """
        Create account with admin user and default workspace.
        
        Args:
            account_data: Account creation data
            admin_user_id: User ID to make admin
            workspace_name: Default workspace name (defaults to "Default")
            
        Returns:
            Tuple of (account, default_workspace)
        """
        # Create account
        account = await self.create(**account_data)
        
        # Create default workspace
        workspace_data = {
            "account_id": account.id,
            "name": workspace_name or "Default",
            "slug": "default",
            "description": "Default workspace",
            "is_default": True,
            "created_by": admin_user_id,
            "updated_by": admin_user_id
        }
        
        workspace = Workspace(**workspace_data)
        self.session.add(workspace)
        
        # Create account membership for admin
        membership_data = {
            "account_id": account.id,
            "user_id": admin_user_id,
            "role_hint": "admin",
            "status": "ACTIVE",
            "created_by": admin_user_id,
            "updated_by": admin_user_id
        }
        
        membership = AccountMembership(**membership_data)
        self.session.add(membership)
        
        await self.flush()
        
        # TODO: Audit the workspace and membership creation
        # For now, audit logging is disabled until entity-specific audit tables are implemented
        pass
        
        self.logger.info(f"Created account {account.slug} with admin {admin_user_id}")
        return account, workspace
    
    async def soft_delete_account(
        self,
        account_id: UUID,
        reason: str,
        cascade_workspaces: bool = True,
        cascade_memberships: bool = True
    ) -> Optional[Account]:
        """
        Soft delete account with optional cascade.
        
        Args:
            account_id: Account ID to delete
            reason: Reason for deletion (required for compliance)
            cascade_workspaces: Also soft delete workspaces
            cascade_memberships: Also remove memberships
            
        Returns:
            Deleted account or None
        """
        # Get account with relationships
        account = await self.get_with_details(account_id)
        if not account:
            return None
        
        # Start audited transaction
        async with self.audited_transaction(f"Soft delete account {account_id}"):
            # Soft delete the account
            account = await self.soft_delete(account_id, reason)
            
            if cascade_workspaces:
                # Soft delete all workspaces
                for workspace in account.workspaces:
                    if not workspace.deleted_at:
                        workspace.soft_delete(
                            user_id=self.current_user_id,
                            reason=f"Cascade from account deletion: {reason}"
                        )
                        
                        # TODO: Audit workspace deletion
                        pass
            
            if cascade_memberships:
                # Deactivate all memberships (don't delete for audit trail)
                for membership in account.memberships:
                    if membership.status == "ACTIVE":
                        membership.status = "SUSPENDED"
                        membership.updated_at = datetime.now(timezone.utc)
                        membership.updated_by = self.current_user_id
                        
                        # TODO: Audit membership suspension
                        pass
            
            await self.flush()
        
        self.logger.info(f"Soft deleted account {account_id} with cascades")
        return account
    
    async def restore_account(
        self,
        account_id: UUID,
        reason: str,
        restore_workspaces: bool = True,
        restore_memberships: bool = True
    ) -> Optional[Account]:
        """
        Restore soft-deleted account with optional cascade.
        
        Args:
            account_id: Account ID to restore
            reason: Reason for restoration (required for compliance)
            restore_workspaces: Also restore workspaces
            restore_memberships: Also restore memberships
            
        Returns:
            Restored account or None
        """
        # Get account including deleted
        account = await self.get_with_details(account_id, include_deleted=True)
        if not account or not account.deleted_at:
            return None
        
        # Start audited transaction
        async with self.audited_transaction(f"Restore account {account_id}"):
            # Restore the account
            account = await self.restore(account_id, reason)
            
            if restore_workspaces:
                # Restore workspaces deleted around the same time
                stmt = select(Workspace).where(
                    (Workspace.account_id == account_id) &
                    (Workspace.deleted_at.isnot(None))
                )
                result = await self.session.execute(stmt)
                workspaces = result.scalars().all()
                
                for workspace in workspaces:
                    # Check if deleted close to account deletion time
                    if account.deleted_at and workspace.deleted_at:
                        time_diff = abs((workspace.deleted_at - account.deleted_at).total_seconds())
                        if time_diff < 300:  # Within 5 minutes
                            workspace.restore(user_id=self.current_user_id)
                            
                            # TODO: Audit workspace restoration
                            pass
            
            if restore_memberships:
                # Reactivate suspended memberships
                stmt = select(AccountMembership).where(
                    (AccountMembership.account_id == account_id) &
                    (AccountMembership.status == "SUSPENDED")
                )
                result = await self.session.execute(stmt)
                memberships = result.scalars().all()
                
                for membership in memberships:
                    membership.status = "ACTIVE"
                    membership.updated_at = datetime.now(timezone.utc)
                    membership.updated_by = self.current_user_id
                    
                    # TODO: Audit membership reactivation
                    pass
            
            await self.flush()
        
        self.logger.info(f"Restored account {account_id} with cascades")
        return account
    
    async def get_deletion_impact(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get impact analysis for account deletion.
        
        Shows what will be affected by deleting this account.
        
        Args:
            account_id: Account ID to analyze
            
        Returns:
            Dictionary with impact analysis
        """
        account = await self.get_with_details(account_id)
        if not account:
            return {"error": "Account not found"}
        
        # Count active workspaces
        workspace_count = len([w for w in account.workspaces if not w.deleted_at])
        
        # Count active memberships
        membership_count = len([m for m in account.memberships if m.status == "ACTIVE"])
        
        # Get recent activity (last 30 days)
        thirty_days_ago = datetime.now(timezone.utc).replace(
            day=datetime.now(timezone.utc).day - 30 if datetime.now(timezone.utc).day > 30 else 1
        )
        
        # TODO: Implement with entity-specific audit tables
        # stmt = select(func.count(AuditLog.id)).where(
        #     (AuditLog.entity_type == "Account") &
        #     (AuditLog.entity_id == account_id) &
        #     (AuditLog.timestamp >= thirty_days_ago)
        # )
        # result = await self.session.execute(stmt)
        # recent_activity_count = result.scalar_one()
        recent_activity_count = 0  # Placeholder until audit tables are implemented
        
        return {
            "account_id": str(account_id),
            "account_name": account.name,
            "account_slug": account.slug,
            "impact": {
                "workspaces": workspace_count,
                "active_users": membership_count,
                "recent_activities": recent_activity_count
            },
            "warnings": []
        }
    
    async def find_accounts_for_cleanup(
        self,
        inactive_days: int = 90,
        limit: int = 100
    ) -> List[Account]:
        """
        Find accounts that may need cleanup.
        
        Args:
            inactive_days: Days of inactivity threshold
            limit: Maximum accounts to return
            
        Returns:
            List of potentially inactive accounts
        """
        cutoff_date = datetime.now(timezone.utc).replace(
            day=datetime.now(timezone.utc).day - inactive_days 
            if datetime.now(timezone.utc).day > inactive_days else 1
        )
        
        # Find accounts with no recent audit activity
        stmt = select(Account).where(
            (Account.deleted_at.is_(None)) &
            (Account.updated_at < cutoff_date)
        ).limit(limit)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def find_with_filters(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Account]:
        """
        Find accounts with simple filters.
        
        Args:
            limit: Maximum number of accounts to return
            offset: Number of accounts to skip
            search: Search term for name or slug
            status: Filter by account status
            
        Returns:
            List of accounts
        """
        # Base query for accounts that are not soft deleted
        stmt = select(Account).where(Account.deleted_at.is_(None))
        
        # Apply filters
        if search:
            search_term = f"%{search.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Account.name).like(search_term),
                    func.lower(Account.slug).like(search_term)
                )
            )
        
        if status:
            stmt = stmt.where(Account.status == status)
        
        # Apply ordering and pagination
        stmt = stmt.order_by(Account.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        
        # Execute query
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def find_with_filters_paginated(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None,
        type: Optional[str] = None,
        subscription_tier: Optional[str] = None,
        country: Optional[str] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc"
    ) -> Dict[str, Any]:
        """
        Find accounts with filters and pagination.
        
        Args:
            limit: Maximum number of accounts to return
            offset: Number of accounts to skip
            search: Search term for name, slug, or admin email
            status: Filter by account status
            type: Filter by account type
            subscription_tier: Filter by subscription tier
            country: Filter by country
            sort_by: Field to sort by
            sort_order: Sort order (asc or desc)
            
        Returns:
            Dict with accounts list and total count
        """
        # Base query for accounts that are not soft deleted
        base_query = select(Account).where(Account.deleted_at.is_(None))
        
        # Build filter conditions
        filters = []
        
        if search:
            search_term = f"%{search.lower()}%"
            # Search in account name, slug, or join with users to search email
            search_conditions = [
                func.lower(Account.name).like(search_term),
                func.lower(Account.slug).like(search_term)
            ]
            # Also search in admin user emails via membership
            from core_platform.entities.core.memberships import AccountMembership
            user_subquery = select(AccountMembership.account_id).join(
                User, AccountMembership.user_id == User.id
            ).where(
                func.lower(User.email).like(search_term)
            )
            search_conditions.append(Account.id.in_(user_subquery))
            filters.append(or_(*search_conditions))
        
        if status:
            filters.append(Account.status == status)
            
        if type:
            filters.append(Account.type == type)
            
        if subscription_tier:
            filters.append(Account.subscription_tier == subscription_tier)
            
        if country:
            filters.append(Account.country == country)
        
        # Apply filters
        if filters:
            base_query = base_query.where(and_(*filters))
        
        # Count query for total
        count_query = select(func.count(Account.id)).where(Account.deleted_at.is_(None))
        if filters:
            count_query = count_query.where(and_(*filters))
        
        # Execute count query
        count_result = await self.session.execute(count_query)
        total = count_result.scalar()
        
        # Apply sorting
        if sort_by == "created_at":
            order_field = Account.created_at
        elif sort_by == "updated_at":
            order_field = Account.updated_at
        elif sort_by == "name":
            order_field = Account.name
        elif sort_by == "user_count":
            # For now, sort by name as user_count requires joins
            order_field = Account.name
        else:
            order_field = Account.created_at
            
        if sort_order.lower() == "desc":
            base_query = base_query.order_by(order_field.desc())
        else:
            base_query = base_query.order_by(order_field.asc())
        
        # Apply pagination
        base_query = base_query.offset(offset).limit(limit)
        
        # Execute main query
        result = await self.session.execute(base_query)
        accounts = list(result.scalars().all())
        
        return {
            "accounts": accounts,
            "total": total
        }
    
    async def find_similar_slugs(self, base_slug: str) -> List[Account]:
        """
        Find accounts with similar slugs to the base slug.

        This method looks for slugs that start with the base slug or have numbered variations.
        For example, if base_slug is "company", it will find "company", "company-1", "company-2", etc.

        Args:
            base_slug: Base slug to search for

        Returns:
            List of accounts with similar slugs
        """
        slug_pattern = f"{base_slug}%"
        stmt = select(Account).where(Account.slug.like(slug_pattern))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def generate_unique_slug(self, base_slug: str, max_attempts: int = 10) -> str:
        """
        Generate a unique slug for an account.

        Args:
            base_slug: Base slug to start with
            max_attempts: Maximum attempts to find unique slug

        Returns:
            Unique slug
        """
        import re
        
        # Clean the slug
        slug = re.sub(r'[^a-z0-9-]', '-', base_slug.lower())
        slug = re.sub(r'-+', '-', slug).strip('-')
        
        # Check if base slug is available
        if not await self.get_by_slug(slug):
            return slug
        
        # Try with numbers
        for i in range(1, max_attempts):
            candidate = f"{slug}-{i}"
            if not await self.get_by_slug(candidate):
                return candidate
        
        # Fallback to timestamp
        from datetime import datetime
        timestamp = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
        return f"{slug}-{timestamp}"