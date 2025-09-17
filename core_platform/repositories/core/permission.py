"""
Permission repository for RBAC management.

Provides permission management with hierarchical support.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy import select, exists, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..base_repository import BaseRepository
from core_platform.entities.core.rbac import Permission, RolePermission, Role


class PermissionRepository(BaseRepository[Permission]):
    """
    Repository for permission management.
    
    Features:
    - Hierarchical permission support (e.g., capex.*, capex.create)
    - Permission lookup and validation
    - Role-permission mapping queries
    - Soft delete support
    """
    
    def __init__(self, session: AsyncSession):
        """Initialize permission repository."""
        super().__init__(Permission, session)
    
    async def get_by_key(
        self,
        key: str,
        account_id: Optional[UUID] = None,
        include_deleted: bool = False
    ) -> Optional[Permission]:
        """
        Get permission by key.
        
        Args:
            key: Permission key (case-insensitive)
            account_id: Account ID to scope permission lookup
            include_deleted: Include soft-deleted permissions
            
        Returns:
            Permission or None
        """
        conditions = [func.lower(Permission.key) == key.lower()]
        
        if account_id:
            conditions.append(Permission.account_id == account_id)
            
        stmt = select(Permission).where(*conditions)
        
        if not include_deleted:
            stmt = self._apply_soft_delete_filter(stmt)
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create_permission(
        self,
        key: str,
        description: Optional[str] = None
    ) -> Permission:
        """
        Create a new permission.
        
        Args:
            key: Permission key (e.g., "capex.create")
            description: Permission description
            
        Returns:
            Created permission
        """
        # Check if already exists
        existing = await self.get_by_key(key)
        if existing:
            raise ValueError(f"Permission with key '{key}' already exists")
        
        permission = await self.create(
            key=key.lower(),  # Store lowercase for consistency
            description=description or f"Permission for {key}"
        )
        
        self.logger.info(f"Created permission: {key}")
        return permission
    
    async def get_by_prefix(
        self,
        prefix: str,
        include_exact: bool = True
    ) -> List[Permission]:
        """
        Get all permissions with a given prefix.
        
        Useful for hierarchical permissions (e.g., get all "capex.*" permissions).
        
        Args:
            prefix: Permission key prefix
            include_exact: Include exact match (not just prefix)
            
        Returns:
            List of matching permissions
        """
        pattern = f"{prefix.lower()}%"
        
        stmt = select(Permission).where(
            Permission.key.ilike(pattern)
        )
        
        if not include_exact:
            stmt = stmt.where(Permission.key != prefix.lower())
        
        stmt = self._apply_soft_delete_filter(stmt)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_roles_with_permission(
        self,
        permission_id: UUID
    ) -> List[Role]:
        """
        Get all roles that have a specific permission.
        
        Args:
            permission_id: Permission ID
            
        Returns:
            List of roles with this permission
        """
        stmt = (
            select(Role)
            .join(RolePermission)
            .where(RolePermission.permission_id == permission_id)
        )
        
        # Apply soft delete filter to roles
        if hasattr(Role, "deleted_at"):
            stmt = stmt.where(Role.deleted_at.is_(None))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def bulk_create_permissions(
        self,
        permissions_data: List[Dict[str, str]]
    ) -> List[Permission]:
        """
        Create multiple permissions at once.
        
        Args:
            permissions_data: List of dicts with 'key' and optional 'description'
            
        Returns:
            List of created permissions
        """
        created = []
        
        for perm_data in permissions_data:
            key = perm_data.get("key")
            if not key:
                continue
            
            # Check if already exists
            existing = await self.get_by_key(key)
            if existing:
                self.logger.debug(f"Permission {key} already exists, skipping")
                created.append(existing)
                continue
            
            permission = Permission(
                key=key.lower(),
                description=perm_data.get("description", f"Permission for {key}"),
                account_id=perm_data.get("account_id")
            )
            self.session.add(permission)
            created.append(permission)
        
        if created:
            await self.flush()
            self.logger.info(f"Created {len(created)} permissions")
        
        return created
    
    async def get_permission_hierarchy(
        self,
        root_key: str
    ) -> Dict[str, List[Permission]]:
        """
        Get permission hierarchy starting from a root key.
        
        For example, "capex" would return:
        {
            "capex": [<Permission: capex>],
            "capex.create": [<Permission: capex.create>],
            "capex.read": [<Permission: capex.read>],
            ...
        }
        
        Args:
            root_key: Root permission key
            
        Returns:
            Dictionary mapping keys to permissions
        """
        # Get all permissions starting with root
        permissions = await self.get_by_prefix(root_key)
        
        # Organize by hierarchy level
        hierarchy = {}
        
        for perm in permissions:
            parts = perm.key.split(".")
            for i in range(1, len(parts) + 1):
                partial_key = ".".join(parts[:i])
                if partial_key not in hierarchy:
                    hierarchy[partial_key] = []
                if perm.key == partial_key:
                    hierarchy[partial_key].append(perm)
        
        return hierarchy
    
    async def validate_permission_key(
        self,
        key: str
    ) -> bool:
        """
        Validate if a permission key follows the naming convention.
        
        Convention: lowercase, dot-separated, alphanumeric
        Examples: "capex.create", "workflow.approve", "admin.system.config"
        
        Args:
            key: Permission key to validate
            
        Returns:
            True if valid
        """
        import re
        
        # Pattern: lowercase letters, numbers, dots, underscores
        pattern = r"^[a-z0-9_]+(\.[a-z0-9_]+)*$"
        return bool(re.match(pattern, key.lower()))
    
    async def find_unused_permissions(self) -> List[Permission]:
        """
        Find permissions that are not assigned to any role.
        
        Useful for cleanup and auditing.
        
        Returns:
            List of unused permissions
        """
        # Subquery for permissions that ARE used
        used_subquery = select(RolePermission.permission_id).subquery()
        
        # Find permissions NOT in the used set
        stmt = select(Permission).where(
            Permission.id.notin_(select(used_subquery))
        )
        
        stmt = self._apply_soft_delete_filter(stmt)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_permission_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about permissions in the system.
        
        Returns:
            Dictionary with statistics
        """
        # Total permissions
        total_stmt = select(func.count(Permission.id))
        total_stmt = self._apply_soft_delete_filter(total_stmt)
        total_result = await self.session.execute(total_stmt)
        total = total_result.scalar_one()
        
        # Used permissions
        used_stmt = select(func.count(func.distinct(RolePermission.permission_id)))
        used_result = await self.session.execute(used_stmt)
        used = used_result.scalar_one()
        
        # Permissions by prefix
        prefix_stats = {}
        common_prefixes = ["capex", "workflow", "admin", "user", "account", "workspace"]
        
        for prefix in common_prefixes:
            prefix_perms = await self.get_by_prefix(prefix)
            if prefix_perms:
                prefix_stats[prefix] = len(prefix_perms)
        
        return {
            "total_permissions": total,
            "used_permissions": used,
            "unused_permissions": total - used,
            "usage_percentage": (used / total * 100) if total > 0 else 0,
            "by_prefix": prefix_stats
        }
    
    async def find_by_account(self, account_id: UUID) -> List[Permission]:
        """
        Find all permissions for an account.
        
        Args:
            account_id: Account ID
            
        Returns:
            List of permissions for the account
        """
        stmt = select(self.model).where(
            self.model.account_id == account_id
        ).order_by(self.model.key)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def create_standard_permissions(self) -> List[Permission]:
        """
        Create standard permissions for the system.
        
        Returns:
            List of created permissions
        """
        standard_permissions = [
            # System-level permissions
            {"key": "system.admin", "description": "Full system administration access"},
            {"key": "system.config", "description": "Manage system configuration"},
            {"key": "system.audit", "description": "View system audit logs"},
            
            # Account management
            {"key": "account.create", "description": "Create new accounts"},
            {"key": "account.read", "description": "View account information"},
            {"key": "account.update", "description": "Update account settings"},
            {"key": "account.delete", "description": "Delete accounts"},
            {"key": "account.admin", "description": "Full account administration"},
            
            # Department management
            {"key": "department.create", "description": "Create new departments"},
            {"key": "department.read", "description": "View department information"},
            {"key": "department.update", "description": "Update department information"},
            {"key": "department.delete", "description": "Delete departments"},
            {"key": "department.admin", "description": "Full department management"},
            
            # User management
            {"key": "user.create", "description": "Create new users"},
            {"key": "user.read", "description": "View user information"},
            {"key": "user.update", "description": "Update user profiles"},
            {"key": "user.delete", "description": "Delete users"},
            {"key": "user.admin", "description": "Full user management"},
            {"key": "user.roles.create", "description": "Assign roles to users"},
            {"key": "user.roles.read", "description": "View user roles"},
            {"key": "user.roles.update", "description": "Update user role assignments"},
            {"key": "user.roles.delete", "description": "Remove roles from users"},
            {"key": "user.activity.read", "description": "View user activity logs"},
            
            # Role management
            {"key": "role.create", "description": "Create custom roles"},
            {"key": "role.read", "description": "View role information"},
            {"key": "role.update", "description": "Modify role permissions"},
            {"key": "role.delete", "description": "Delete custom roles"},
            {"key": "role.assign", "description": "Assign roles to users"},
            {"key": "role.admin", "description": "Full role management"},
            
            # Workspace management
            {"key": "workspace.create", "description": "Create new workspaces"},
            {"key": "workspace.read", "description": "View workspace information"},
            {"key": "workspace.update", "description": "Update workspace settings"},
            {"key": "workspace.delete", "description": "Delete workspaces"},
            {"key": "workspace.admin", "description": "Full workspace administration"},
            {"key": "workspace.invite", "description": "Invite users to workspace"},
            {"key": "workspace.members.create", "description": "Add members to workspace"},
            {"key": "workspace.members.read", "description": "View workspace members"},
            {"key": "workspace.members.update", "description": "Update member roles in workspace"},
            {"key": "workspace.members.delete", "description": "Remove members from workspace"},
            {"key": "workspace.settings.read", "description": "View workspace settings"},
            {"key": "workspace.settings.update", "description": "Update workspace settings"},
            {"key": "workspace.activity.read", "description": "View workspace activity logs"},
            
            # Capital Expenditure - Proposals
            {"key": "capex.proposal.create", "description": "Create CapEx proposals"},
            {"key": "capex.proposal.read", "description": "View CapEx proposals"},
            {"key": "capex.proposal.read_assigned", "description": "View proposals assigned to user"},
            {"key": "capex.proposal.update", "description": "Edit CapEx proposals"},
            {"key": "capex.proposal.update_own", "description": "Edit own CapEx proposals"},
            {"key": "capex.proposal.submit", "description": "Submit CapEx proposals for approval"},
            {"key": "capex.proposal.delete", "description": "Delete CapEx proposals"},
            {"key": "capex.proposal.approve", "description": "Approve CapEx proposals"},
            {"key": "capex.proposal.reject", "description": "Reject CapEx proposals"},
            {"key": "capex.proposal.admin", "description": "Full proposal management"},
            
            # Capital Expenditure - General
            {"key": "capex.read", "description": "View CAPEX data and reports"},
            {"key": "capex.admin", "description": "Full CAPEX administration"},
            
            # Capital Expenditure - Projects
            {"key": "capex.project.create", "description": "Create CAPEX projects"},
            {"key": "capex.project.read", "description": "View CAPEX project details"},
            {"key": "capex.project.update", "description": "Update CAPEX project details"},
            {"key": "capex.project.upload", "description": "Upload AOP data"},
            {"key": "capex.project.delete", "description": "Delete AOP data"},
            {"key": "capex.project.admin", "description": "Full AOP management"},
            
            # Approval Management
            {"key": "capex.approval.create", "description": "Create approval requests"},
            {"key": "capex.approval.read", "description": "View approval requests"},
            {"key": "capex.approval.update", "description": "Update approval requests"},
            {"key": "capex.approval.delete", "description": "Delete approval requests"},
            {"key": "capex.approval.approve", "description": "Approve requests"},
            {"key": "capex.approval.reject", "description": "Reject requests"},
            {"key": "capex.approval.admin", "description": "Full approval management"},
            
            # Attachment Management
            {"key": "capex.attachment.create", "description": "Upload attachments"},
            {"key": "capex.attachment.read", "description": "View and download attachments"},
            {"key": "capex.attachment.update", "description": "Update attachment metadata"},
            {"key": "capex.attachment.delete", "description": "Delete attachments"},
            {"key": "capex.attachment.upload", "description": "Upload files and documents"},
            {"key": "capex.attachment.admin", "description": "Full attachment management"},
            
            # Workflow management
            {"key": "workflow.create", "description": "Create workflow definitions"},
            {"key": "workflow.read", "description": "View workflow definitions"},
            {"key": "workflow.execute", "description": "Start workflow instances"},
            {"key": "workflow.approve", "description": "Approve workflow steps"},
            {"key": "workflow.admin", "description": "Full workflow management"},
            
            # Knowledge management
            {"key": "knowledge.create", "description": "Create knowledge base articles"},
            {"key": "knowledge.read", "description": "View knowledge articles"},
            {"key": "knowledge.update", "description": "Edit knowledge articles"},
            {"key": "knowledge.delete", "description": "Remove knowledge articles"},
            {"key": "knowledge.publish", "description": "Publish articles to knowledge base"},
            {"key": "knowledge.review", "description": "Review and approve knowledge content"},
            {"key": "knowledge.admin", "description": "Full knowledge management"},
            
            # Membership permissions
            {"key": "membership.create", "description": "Add users to account or workspace"},
            {"key": "membership.read", "description": "View membership information"},
            {"key": "membership.update", "description": "Modify membership roles"},
            {"key": "membership.delete", "description": "Remove users from account or workspace"},
            {"key": "membership.admin", "description": "Full membership management"},
            
            # Budget permissions
            {"key": "budget.create", "description": "Create budget allocations"},
            {"key": "budget.read", "description": "View budget information"},
            {"key": "budget.update", "description": "Modify budget allocations"},
            {"key": "budget.delete", "description": "Remove budget allocations"},
            {"key": "budget.approve", "description": "Approve budget changes"},
            {"key": "budget.admin", "description": "Full budget management"},
            
            # Audit permissions
            {"key": "audit.read", "description": "View audit trail and logs"},
            {"key": "audit.export", "description": "Export audit logs and reports"},
            {"key": "audit.admin", "description": "Full audit management"},
            
            # Threshold permissions
            {"key": "threshold.create", "description": "Create approval thresholds"},
            {"key": "threshold.read", "description": "View approval thresholds"},
            {"key": "threshold.update", "description": "Modify approval thresholds"},
            {"key": "threshold.delete", "description": "Remove approval thresholds"},
            {"key": "threshold.admin", "description": "Full threshold management"},
            
            # Telemetry permissions
            {"key": "telemetry.read", "description": "View usage data and metrics"},
            {"key": "telemetry.export", "description": "Export usage metrics"},
            {"key": "telemetry.admin", "description": "Full telemetry access"},
        ]
        
        return await self.bulk_create_permissions(standard_permissions)