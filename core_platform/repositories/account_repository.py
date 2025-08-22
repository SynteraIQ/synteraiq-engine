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

from .audited_repository import AuditedRepository
from ..entities.account import Account
from ..entities.user import User
from ..entities.workspace import Workspace
from ..entities.memberships import AccountMembership
from ..entities.audit_mixins import AuditAction
from ..entities.audit_log import AuditLog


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
            session=session,
            audit_enabled=True,  # Always audit accounts
            current_user_id=current_user_id,
            request_id=request_id,
            session_id=session_id
        )
    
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
    ) -> Tuple[Account, Workspace]:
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
        
        # Audit the workspace and membership creation
        if self.audit_enabled:
            # Audit workspace creation
            workspace_audit = AuditLog(
                entity_type="Workspace",
                entity_id=workspace.id,
                action=AuditAction.CREATE,
                user_id=admin_user_id,
                new_values={"name": workspace.name, "account_id": str(account.id)},
                request_id=self.request_id,
                session_id=self.session_id,
                timestamp=datetime.now(timezone.utc)
            )
            self.session.add(workspace_audit)
            
            # Audit membership creation
            membership_audit = AuditLog(
                entity_type="AccountMembership",
                entity_id=membership.id,
                action=AuditAction.CREATE,
                user_id=admin_user_id,
                new_values={"account_id": str(account.id), "user_id": str(admin_user_id)},
                request_id=self.request_id,
                session_id=self.session_id,
                timestamp=datetime.now(timezone.utc)
            )
            self.session.add(membership_audit)
        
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
                        
                        # Audit workspace deletion
                        if self.audit_enabled:
                            workspace_audit = AuditLog(
                                entity_type="Workspace",
                                entity_id=workspace.id,
                                action=AuditAction.DELETE,
                                user_id=self.current_user_id,
                                reason=f"Cascade from account deletion",
                                request_id=self.request_id,
                                session_id=self.session_id,
                                timestamp=datetime.now(timezone.utc)
                            )
                            self.session.add(workspace_audit)
            
            if cascade_memberships:
                # Deactivate all memberships (don't delete for audit trail)
                for membership in account.memberships:
                    if membership.status == "ACTIVE":
                        membership.status = "SUSPENDED"
                        membership.updated_at = datetime.now(timezone.utc)
                        membership.updated_by = self.current_user_id
                        
                        # Audit membership suspension
                        if self.audit_enabled:
                            membership_audit = AuditLog(
                                entity_type="AccountMembership",
                                entity_id=membership.id,
                                action=AuditAction.UPDATE,
                                user_id=self.current_user_id,
                                old_values={"status": "ACTIVE"},
                                new_values={"status": "SUSPENDED"},
                                reason=f"Account deletion: {reason}",
                                request_id=self.request_id,
                                session_id=self.session_id,
                                timestamp=datetime.now(timezone.utc)
                            )
                            self.session.add(membership_audit)
            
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
                            
                            # Audit workspace restoration
                            if self.audit_enabled:
                                workspace_audit = AuditLog(
                                    entity_type="Workspace",
                                    entity_id=workspace.id,
                                    action=AuditAction.RESTORE,
                                    user_id=self.current_user_id,
                                    reason=f"Cascade from account restoration",
                                    request_id=self.request_id,
                                    session_id=self.session_id,
                                    timestamp=datetime.now(timezone.utc)
                                )
                                self.session.add(workspace_audit)
            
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
                    
                    # Audit membership reactivation
                    if self.audit_enabled:
                        membership_audit = AuditLog(
                            entity_type="AccountMembership",
                            entity_id=membership.id,
                            action=AuditAction.UPDATE,
                            user_id=self.current_user_id,
                            old_values={"status": "SUSPENDED"},
                            new_values={"status": "ACTIVE"},
                            reason=f"Account restoration: {reason}",
                            request_id=self.request_id,
                            session_id=self.session_id,
                            timestamp=datetime.now(timezone.utc)
                        )
                        self.session.add(membership_audit)
            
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
        
        stmt = select(func.count(AuditLog.id)).where(
            (AuditLog.entity_type == "Account") &
            (AuditLog.entity_id == account_id) &
            (AuditLog.timestamp >= thirty_days_ago)
        )
        result = await self.session.execute(stmt)
        recent_activity_count = result.scalar_one()
        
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