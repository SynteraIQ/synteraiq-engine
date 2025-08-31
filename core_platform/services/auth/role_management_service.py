"""
Role Management Service - Handles role CRUD operations

Manages roles, permissions assignments to roles, and role templates.
Part of the distributed authorization framework.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories import RoleRepository, PermissionRepository
from core_platform.entities.core.rbac import Role, Permission
from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException
)
from core_platform.utils.logging import get_logger, log_timing
from core_platform.utils.transaction import transactional

logger = get_logger(__name__)


class RoleManagementService(BaseService):
    """
    Service for managing roles and their permissions.
    
    Responsibilities:
    - Create, update, delete roles
    - Assign/remove permissions to/from roles
    - Manage role templates
    - Clone roles
    """
    
    # System roles that cannot be deleted
    SYSTEM_ROLES = ["super_admin", "admin", "viewer", "guest"]
    
    # Reserved role slugs
    RESERVED_SLUGS = ["root", "system", "superuser", "god"]
    
    def __init__(self, session: AsyncSession):
        """Initialize role management service."""
        super().__init__(session)
        self._role_repo = RoleRepository(self.session)
        self._perm_repo = PermissionRepository(self.session)
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "RoleManagementService"
    
    # ---------- Role CRUD Operations ----------
    
    @transactional()
    @log_timing("create_role")
    async def create_role(
        self,
        name: str,
        slug: str,
        account_id: UUID,
        description: Optional[str] = None,
        permission_keys: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        created_by: Optional[UUID] = None
    ) -> ServiceResult[Role]:
        """
        Create a new role with optional permissions.
        
        Args:
            name: Display name
            slug: Unique slug
            account_id: Account ID
            description: Role description
            permission_keys: List of permission keys
            metadata: Additional metadata
            created_by: User creating the role
            
        Returns:
            ServiceResult with created role
        """
        try:
            # Validate role data
            validation_result = self._validate_role_data(name, slug, description)
            if not validation_result.success:
                return validation_result
            
            # Check for reserved slugs
            if slug.lower() in self.RESERVED_SLUGS:
                return ServiceResult.error_result(
                    message=f"Role slug '{slug}' is reserved",
                    errors=["Cannot use reserved role slug"],
                    metadata={"slug": slug}
                )
            
            # Check for duplicate
            existing = await self._role_repo.get_by_slug(slug, account_id)
            if existing:
                return ServiceResult.error_result(
                    message=f"Role with slug '{slug}' already exists",
                    errors=["Duplicate role slug"],
                    metadata={"slug": slug, "existing_id": str(existing.id)}
                )
            
            # Validate and get permission IDs
            permission_ids = []
            if permission_keys:
                for key in permission_keys:
                    perm = await self._perm_repo.get_by_key(key, account_id=account_id)
                    if not perm:
                        # Try to create standard permission if it doesn't exist
                        perm = await self._create_permission_if_standard(key, account_id)
                        if not perm:
                            return ServiceResult.error_result(
                                message=f"Permission '{key}' not found",
                                errors=[f"Invalid permission: {key}"],
                                metadata={"permission_key": key}
                            )
                    permission_ids.append(perm.id)
            
            # Create role with permissions
            role = await self._role_repo.create_with_permissions(
                name=name,
                slug=slug,
                account_id=account_id,
                description=description,
                permission_ids=permission_ids,
                metadata=metadata
            )
            
            logger.info(
                f"Role created: {slug}",
                extra={
                    "role_id": str(role.id),
                    "account_id": str(account_id),
                    "permissions_count": len(permission_ids),
                    "created_by": str(created_by) if created_by else None
                }
            )
            
            return ServiceResult.success_result(
                message=f"Role '{name}' created successfully",
                data=role,
                metadata={
                    "role_id": str(role.id),
                    "permissions_assigned": len(permission_ids)
                }
            )
            
        except IntegrityError as e:
            logger.error(f"Database error creating role: {e}")
            return ServiceResult.error_result(
                message="Failed to create role due to database constraint",
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Error creating role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create role",
                errors=[str(e)]
            )
    
    @transactional()
    async def update_role(
        self,
        role_id: UUID,
        updates: Dict[str, Any],
        updated_by: Optional[UUID] = None
    ) -> ServiceResult[Role]:
        """
        Update role details.
        
        Args:
            role_id: Role ID
            updates: Fields to update
            updated_by: User updating the role
            
        Returns:
            ServiceResult with updated role
        """
        try:
            # Get existing role
            role = await self._role_repo.get_by_id(role_id)
            if not role:
                return ServiceResult.error_result(
                    message="Role not found",
                    errors=["Role does not exist"],
                    metadata={"role_id": str(role_id)}
                )
            
            # Check if system role
            if role.slug in self.SYSTEM_ROLES:
                return ServiceResult.error_result(
                    message="Cannot modify system role",
                    errors=["System roles are read-only"],
                    metadata={"role_slug": role.slug}
                )
            
            # Validate updates
            if "name" in updates:
                if not updates["name"] or len(updates["name"]) > 100:
                    return ServiceResult.error_result(
                        message="Invalid role name",
                        errors=["Name must be 1-100 characters"]
                    )
            
            if "slug" in updates:
                # Check if new slug is available
                if updates["slug"] != role.slug:
                    existing = await self._role_repo.get_by_slug(
                        updates["slug"], role.account_id
                    )
                    if existing:
                        return ServiceResult.error_result(
                            message="Slug already in use",
                            errors=[f"Role with slug '{updates['slug']}' exists"]
                        )
            
            # Update role
            for field, value in updates.items():
                if hasattr(role, field) and field not in ["id", "created_at", "account_id"]:
                    setattr(role, field, value)
            
            role.updated_at = datetime.utcnow()
            if updated_by:
                role.updated_by = updated_by
            
            await self.session.flush()
            
            return ServiceResult.success_result(
                message=f"Role '{role.name}' updated",
                data=role,
                metadata={"role_id": str(role_id), "fields_updated": list(updates.keys())}
            )
            
        except Exception as e:
            logger.error(f"Error updating role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update role",
                errors=[str(e)]
            )
    
    @transactional()
    async def delete_role(
        self,
        role_id: UUID,
        force: bool = False,
        deleted_by: Optional[UUID] = None
    ) -> ServiceResult[bool]:
        """
        Delete a role (soft delete by default).
        
        Args:
            role_id: Role ID
            force: Force hard delete
            deleted_by: User deleting the role
            
        Returns:
            ServiceResult with success status
        """
        try:
            # Get role
            role = await self._role_repo.get_by_id(role_id)
            if not role:
                return ServiceResult.error_result(
                    message="Role not found",
                    errors=["Role does not exist"],
                    metadata={"role_id": str(role_id)}
                )
            
            # Check if system role
            if role.slug in self.SYSTEM_ROLES:
                return ServiceResult.error_result(
                    message="Cannot delete system role",
                    errors=["System roles cannot be deleted"],
                    metadata={"role_slug": role.slug}
                )
            
            # Check if role has active users
            user_count = await self._role_repo.count_users_with_role(role_id)
            if user_count > 0 and not force:
                return ServiceResult.error_result(
                    message="Role has active users",
                    errors=[f"Role is assigned to {user_count} users"],
                    metadata={"user_count": user_count}
                )
            
            # Delete role
            if force:
                await self._role_repo.delete(role_id, hard_delete=True)
                message = f"Role '{role.name}' permanently deleted"
            else:
                role.deleted_at = datetime.utcnow()
                if deleted_by:
                    role.deleted_by = deleted_by
                await self.session.flush()
                message = f"Role '{role.name}' archived"
            
            logger.info(
                f"Role deleted: {role.slug}",
                extra={
                    "role_id": str(role_id),
                    "hard_delete": force,
                    "deleted_by": str(deleted_by) if deleted_by else None
                }
            )
            
            return ServiceResult.success_result(
                message=message,
                data=True,
                metadata={"role_id": str(role_id), "hard_delete": force}
            )
            
        except Exception as e:
            logger.error(f"Error deleting role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to delete role",
                errors=[str(e)]
            )
    
    # ---------- Permission Management ----------
    
    @transactional()
    async def add_permissions_to_role(
        self,
        role_id: UUID,
        permission_keys: List[str]
    ) -> ServiceResult[Role]:
        """
        Add permissions to a role.
        
        Args:
            role_id: Role ID
            permission_keys: Permission keys to add
            
        Returns:
            ServiceResult with updated role
        """
        try:
            # Get role
            role = await self._role_repo.get_by_id(role_id)
            if not role:
                return ServiceResult.error_result(
                    message="Role not found",
                    errors=["Role does not exist"],
                    metadata={"role_id": str(role_id)}
                )
            
            # Get permission IDs
            permission_ids = []
            for key in permission_keys:
                perm = await self._perm_repo.get_by_key(key, account_id=role.account_id)
                if not perm:
                    logger.warning(f"Permission '{key}' not found")
                    continue
                permission_ids.append(perm.id)
            
            # Add permissions
            added_count = await self._role_repo.add_permissions(role_id, permission_ids)
            
            # Reload role with permissions
            role = await self._role_repo.get_with_permissions(role_id)
            
            return ServiceResult.success_result(
                message=f"Added {added_count} permissions to role",
                data=role,
                metadata={
                    "role_id": str(role_id),
                    "permissions_added": added_count
                }
            )
            
        except Exception as e:
            logger.error(f"Error adding permissions to role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to add permissions",
                errors=[str(e)]
            )
    
    @transactional()
    async def remove_permissions_from_role(
        self,
        role_id: UUID,
        permission_keys: List[str]
    ) -> ServiceResult[Role]:
        """
        Remove permissions from a role.
        
        Args:
            role_id: Role ID
            permission_keys: Permission keys to remove
            
        Returns:
            ServiceResult with updated role
        """
        try:
            # Get role
            role = await self._role_repo.get_by_id(role_id)
            if not role:
                return ServiceResult.error_result(
                    message="Role not found",
                    errors=["Role does not exist"],
                    metadata={"role_id": str(role_id)}
                )
            
            # Get permission IDs
            permission_ids = []
            for key in permission_keys:
                perm = await self._perm_repo.get_by_key(key, account_id=role.account_id)
                if perm:
                    permission_ids.append(perm.id)
            
            # Remove permissions
            removed_count = await self._role_repo.remove_permissions(role_id, permission_ids)
            
            # Reload role
            role = await self._role_repo.get_with_permissions(role_id)
            
            return ServiceResult.success_result(
                message=f"Removed {removed_count} permissions from role",
                data=role,
                metadata={
                    "role_id": str(role_id),
                    "permissions_removed": removed_count
                }
            )
            
        except Exception as e:
            logger.error(f"Error removing permissions from role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to remove permissions",
                errors=[str(e)]
            )
    
    # ---------- Role Queries ----------
    
    async def get_role(
        self,
        role_id: Optional[UUID] = None,
        slug: Optional[str] = None,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[Optional[Role]]:
        """
        Get role by ID or slug.
        
        Args:
            role_id: Role ID
            slug: Role slug
            account_id: Account ID (required for slug lookup)
            
        Returns:
            ServiceResult with role
        """
        try:
            if role_id:
                role = await self._role_repo.get_with_permissions(role_id)
            elif slug and account_id:
                role = await self._role_repo.get_by_slug(slug, account_id)
            else:
                return ServiceResult.error_result(
                    message="Invalid parameters",
                    errors=["Provide role_id or (slug and account_id)"]
                )
            
            if not role:
                return ServiceResult.success_result(
                    message="Role not found",
                    data=None,
                    metadata={"role_id": str(role_id) if role_id else slug}
                )
            
            return ServiceResult.success_result(
                message="Role retrieved",
                data=role,
                metadata={"role_id": str(role.id)}
            )
            
        except Exception as e:
            logger.error(f"Error getting role: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get role",
                errors=[str(e)]
            )
    
    async def list_roles(
        self,
        account_id: UUID,
        include_system: bool = True,
        include_deleted: bool = False
    ) -> ServiceResult[List[Role]]:
        """
        List all roles for an account.
        
        Args:
            account_id: Account ID
            include_system: Include system roles
            include_deleted: Include soft-deleted roles
            
        Returns:
            ServiceResult with list of roles
        """
        try:
            roles = await self._role_repo.find_by_account(
                account_id,
                include_deleted=include_deleted
            )
            
            if not include_system:
                roles = [r for r in roles if r.slug not in self.SYSTEM_ROLES]
            
            return ServiceResult.success_result(
                message=f"Found {len(roles)} roles",
                data=roles,
                metadata={"account_id": str(account_id), "count": len(roles)}
            )
            
        except Exception as e:
            logger.error(f"Error listing roles: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list roles",
                errors=[str(e)]
            )
    
    # ---------- Helper Methods ----------
    
    def _validate_role_data(
        self,
        name: str,
        slug: str,
        description: Optional[str] = None
    ) -> ServiceResult[bool]:
        """Validate role data."""
        errors = []
        
        if not name or len(name.strip()) == 0:
            errors.append("Role name is required")
        elif len(name) > 100:
            errors.append("Role name too long (max 100 characters)")
        
        if not slug or len(slug.strip()) == 0:
            errors.append("Role slug is required")
        elif not slug.replace('_', '').replace('-', '').isalnum():
            errors.append("Slug must contain only letters, numbers, underscores, and hyphens")
        elif len(slug) > 50:
            errors.append("Role slug too long (max 50 characters)")
        
        if description and len(description) > 500:
            errors.append("Description too long (max 500 characters)")
        
        if errors:
            return ServiceResult.error_result(
                message="Invalid role data",
                errors=errors
            )
        
        return ServiceResult.success_result(
            message="Role data valid",
            data=True
        )
    
    async def _create_permission_if_standard(
        self,
        permission_key: str,
        account_id: UUID
    ) -> Optional[Permission]:
        """Create standard permission if it doesn't exist."""
        # List of standard permissions that can be auto-created
        standard_permissions = [
            "proposal.create", "proposal.read", "proposal.update", "proposal.delete",
            "proposal.approve", "proposal.submit", "proposal.export",
            "workflow.read", "workflow.manage", "workflow.approve",
            "user.read", "user.manage", "role.read", "role.manage"
        ]
        
        if permission_key in standard_permissions:
            try:
                return await self._perm_repo.create(
                    key=permission_key,
                    description=f"Standard permission: {permission_key}",
                    account_id=account_id
                )
            except:
                pass
        
        return None