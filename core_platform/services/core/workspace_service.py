"""
Simple Workspace Service following clean logging patterns.

Handles workspace creation, management, and membership operations with
simple logging like auth_service and account_service.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.repositories import WorkspaceRepository
from core_platform.repositories import WorkspaceMembershipRepository
from core_platform.repositories import UserRepository
from core_platform.services.interfaces.service_protocols import ServiceResult

from core_platform.exceptions.business import (
    DuplicateResourceException,
    ValidationException,
    DatabaseException
)

from core_platform.utils.logging import get_logger
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

logger = get_logger(__name__)


class WorkspaceService(BaseService):
    """
    Simple workspace management service following clean architecture patterns.
    
    Features:
    - Workspace CRUD operations
    - Member management
    - Simple logging like auth_service
    """
    
    def __init__(self, session: Optional[AsyncSession] = None):
        super().__init__(session)
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkspaceService"
    
    # ========================================================================
    # Core Workspace Operations
    # ========================================================================
    
    async def create_workspace(
        self,
        *,
        account_id: UUID,
        name: str,
        slug: Optional[str] = None,
        description: Optional[str] = None,
        parent_workspace_id: Optional[UUID] = None,
        settings: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        owner_id: Optional[UUID] = None
    ) -> Workspace:
        """
        Create a new workspace.
        
        Args:
            account_id: Account this workspace belongs to
            name: Workspace name
            slug: URL-friendly identifier (auto-generated if not provided)
            description: Workspace description
            parent_workspace_id: Parent workspace for hierarchical structure
            settings: Workspace settings
            metadata: Additional metadata
            owner_id: Workspace owner (defaults to current user)
            
        Returns:
            Created workspace
            
        Raises:
            ValidationException: Invalid input
            DuplicateResourceException: Slug already exists
        """
        logger.info(f"Creating workspace: {name} for account: {account_id}")
        
        # Validate required fields
        if not name or not name.strip():
            logger.warning("Workspace creation failed: missing name")
            raise ValidationException("Workspace name is required")
        
        if not account_id:
            logger.warning("Workspace creation failed: missing account_id")
            raise ValidationException("Account ID is required")
        
        # Generate slug if not provided
        if not slug:
            import re
            slug = re.sub(r'[^a-z0-9-]', '-', name.lower().strip()).strip('-')
            if not slug:
                slug = 'workspace'
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            
            # Check for duplicate slug within account
            existing = await workspace_repo.get_by_slug(account_id, slug)
            if existing:
                logger.warning(f"Duplicate workspace slug: {slug} in account {account_id}")
                raise DuplicateResourceException(f"Workspace with slug '{slug}' already exists in this account")
            
            # Create workspace
            workspace = await workspace_repo.create(
                account_id=account_id,
                name=name,
                slug=slug,
                description=description,
                parent_workspace_id=parent_workspace_id,
                settings=settings or {},
                metadata=metadata or {},
                is_active=True
            )
            
            await self.session.commit()
            
            logger.info(f"Workspace created successfully: {workspace.id}")
            return workspace
            
        except IntegrityError as e:
            logger.error(f"Database integrity error creating workspace: {e}")
            await self.session.rollback()
            
            if "unique" in str(e).lower():
                raise DuplicateResourceException(f"Workspace slug '{slug}' already exists")
            else:
                raise DatabaseException(f"Database constraint violation: {str(e)}")
        
        except Exception as e:
            logger.error(f"Unexpected error creating workspace: {e}", exc_info=True)
            await self.session.rollback()
            raise DatabaseException(f"Failed to create workspace: {str(e)}")
    
    async def get_workspace(self, workspace_id: UUID) -> Optional[Workspace]:
        """
        Get workspace by ID.
        
        Args:
            workspace_id: Workspace UUID
            
        Returns:
            Workspace or None if not found
        """
        logger.debug(f"Getting workspace: {workspace_id}")
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)
            
            if workspace:
                logger.debug(f"Workspace found: {workspace.name}")
            else:
                logger.warning(f"Workspace not found: {workspace_id}")
            
            return workspace
            
        except Exception as e:
            logger.error(f"Error retrieving workspace {workspace_id}: {e}", exc_info=True)
            return None
    
    async def get_workspace_by_slug(self, account_id: UUID, slug: str) -> Optional[Workspace]:
        """
        Get workspace by slug within an account.
        
        Args:
            account_id: Account UUID
            slug: Workspace slug
            
        Returns:
            Workspace or None if not found
        """
        logger.debug(f"Getting workspace by slug: {slug} in account: {account_id}")
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            return await workspace_repo.get_by_slug(account_id, slug)
            
        except Exception as e:
            logger.error(f"Error retrieving workspace by slug {slug}: {e}", exc_info=True)
            return None
    
    
    async def list_workspaces_paginated(
        self,
        account_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List workspaces with pagination and filtering.
        
        Args:
            account_id: Account UUID
            limit: Maximum number of workspaces to return
            offset: Number of workspaces to skip
            search: Search term for name or description
            status: Filter by status
            
        Returns:
            Dict with items and total count
        """
        logger.debug(f"Listing workspaces with pagination for account: {account_id}")
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            
            # Get paginated results
            page = (offset // limit) + 1 if limit > 0 else 1
            result = await workspace_repo.find_by_account_with_pagination(
                account_id=account_id,
                page=page,
                page_size=limit,
                search=search,
                status=status
            )
            
            workspaces = result[0]  # items
            total = result[1]       # total count
            
            # Convert SQLAlchemy entities to dicts to avoid serialization issues
            # This is necessary because ServiceResult will be serialized by FastAPI
            serializable_workspaces = []
            for workspace in workspaces:
                workspace_dict = {
                    "id": workspace.id,
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "description": workspace.description,
                    "account_id": workspace.account_id,
                    "is_default": workspace.is_default,
                    "created_at": workspace.created_at,
                    "updated_at": workspace.updated_at
                }
                serializable_workspaces.append(workspace_dict)
            
            logger.info(f"Found {len(workspaces)} workspaces (total: {total}) for account {account_id}")
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Found {total} workspaces",
                data={
                    "items": serializable_workspaces,
                    "total": total
                }
            )
            
        except Exception as e:
            logger.error(f"Error listing workspaces with pagination for account {account_id}: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ERROR,
                message="Failed to list workspaces",
                data={"items": [], "total": 0},
                errors=[str(e)]
            )
    
    async def get_workspace_details(
        self,
        workspace_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[Workspace]]:
        """
        Get workspace details by ID with account scoping.
        
        Args:
            workspace_id: Workspace UUID
            account_id: Account UUID for security scoping
            
        Returns:
            ServiceResult with workspace details or None if not found
        """
        logger.debug(f"Getting workspace details: {workspace_id} for account: {account_id}")
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)
            
            if not workspace:
                logger.warning(f"Workspace not found: {workspace_id}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Workspace not found",
                    data=None,
                    errors=["NOT_FOUND"]
                )
            
            # Ensure workspace belongs to the account (security check)
            if workspace.account_id != account_id:
                logger.warning(f"Workspace {workspace_id} does not belong to account {account_id}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Workspace not found",
                    data=None,
                    errors=["NOT_FOUND"]
                )
            
            # Convert SQLAlchemy entity to dict to avoid serialization issues
            workspace_dict = {
                "id": workspace.id,
                "name": workspace.name,
                "slug": workspace.slug,
                "description": workspace.description,
                "account_id": workspace.account_id,
                "is_default": workspace.is_default,
                "created_at": workspace.created_at,
                "updated_at": workspace.updated_at
            }
            
            logger.debug(f"Workspace found: {workspace.name}")
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Workspace details retrieved successfully",
                data=workspace_dict
            )
            
        except Exception as e:
            logger.error(f"Error retrieving workspace {workspace_id}: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ERROR,
                message="Failed to retrieve workspace details",
                data=None,
                errors=[str(e)]
            )
    
    async def update_workspace(
        self,
        workspace_id: UUID,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[Workspace]:
        """
        Update workspace details.
        
        Args:
            workspace_id: Workspace to update
            name: New name
            description: New description
            settings: Updated settings (merged with existing)
            metadata: Updated metadata (merged with existing)
            
        Returns:
            Updated workspace or None if not found
        """
        logger.info(f"Updating workspace: {workspace_id}")
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)
            
            if not workspace:
                logger.warning(f"Workspace not found for update: {workspace_id}")
                return None
            
            # Prepare update data
            update_data = {}
            if name is not None:
                update_data["name"] = name
            if description is not None:
                update_data["description"] = description
            
            # Merge settings and metadata with existing
            if settings is not None:
                current_settings = workspace.settings or {}
                current_settings.update(settings)
                update_data["settings"] = current_settings
            
            if metadata is not None:
                current_metadata = workspace.metadata or {}
                current_metadata.update(metadata)
                update_data["metadata"] = current_metadata
            
            if update_data:
                updated_workspace = await workspace_repo.update_by_id(workspace_id, **update_data)
                await self.session.commit()
                
                logger.info(f"Workspace updated successfully: {workspace_id}")
                return updated_workspace
            
            return workspace
            
        except Exception as e:
            logger.error(f"Error updating workspace {workspace_id}: {e}", exc_info=True)
            await self.session.rollback()
            return None
    
    async def delete_workspace(
        self,
        workspace_id: UUID,
        *,
        soft_delete: bool = True,
        current_user_id: Optional[UUID] = None
    ) -> bool:
        """
        Delete workspace (soft delete by default).
        
        Args:
            workspace_id: Workspace to delete
            soft_delete: Whether to soft delete (default) or hard delete
            current_user_id: User performing deletion
            
        Returns:
            True if deleted successfully
        """
        logger.info(f"Deleting workspace: {workspace_id} (soft_delete={soft_delete})")
        
        try:
            workspace_repo = WorkspaceRepository(self.session)
            
            success = await workspace_repo.delete_by_id(workspace_id, soft=soft_delete)
            
            if success:
                await self.session.commit()
                logger.info(f"Workspace deleted successfully: {workspace_id}")
            else:
                logger.warning(f"Workspace not found for deletion: {workspace_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error deleting workspace {workspace_id}: {e}", exc_info=True)
            await self.session.rollback()
            return False
    
    # ========================================================================
    # Workspace Membership Operations
    # ========================================================================
    
    async def add_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID,
        role: str = "member",
        added_by: Optional[UUID] = None
    ) -> Optional[WorkspaceMembership]:
        """
        Add a user to a workspace.
        
        Args:
            workspace_id: Workspace UUID
            user_id: User UUID to add
            role: Member role (admin, member, viewer)
            added_by: User adding the member
            
        Returns:
            Created membership or None if failed
        """
        logger.info(f"Adding user {user_id} to workspace {workspace_id} as {role}")
        
        try:
            # Verify workspace exists
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace:
                logger.warning(f"Workspace not found: {workspace_id}")
                return None
            
            # Verify user exists
            user_repo = UserRepository(self.session)
            user = await user_repo.get_by_id(user_id)
            if not user:
                logger.warning(f"User not found: {user_id}")
                return None
            
            # Add membership
            membership_repo = WorkspaceMembershipRepository(self.session)
            membership = await membership_repo.create(
                workspace_id=workspace_id,
                user_id=user_id,
                status="active",
                attributes={
                    "role": role,
                    "added_by": str(added_by) if added_by else None
                }
            )
            
            await self.session.commit()
            
            logger.info(f"User added to workspace successfully: {membership.id}")
            return membership
            
        except IntegrityError as e:
            logger.warning(f"User {user_id} already member of workspace {workspace_id}")
            await self.session.rollback()
            return None
            
        except Exception as e:
            logger.error(f"Error adding member to workspace: {e}", exc_info=True)
            await self.session.rollback()
            return None
    
    async def remove_workspace_member(
        self,
        workspace_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Remove a user from a workspace.
        
        Args:
            workspace_id: Workspace UUID
            user_id: User UUID to remove
            
        Returns:
            True if removed successfully
        """
        logger.info(f"Removing user {user_id} from workspace {workspace_id}")
        
        try:
            membership_repo = WorkspaceMembershipRepository(self.session)
            success = await membership_repo.remove_member(workspace_id, user_id)
            
            if success:
                await self.session.commit()
                logger.info(f"User removed from workspace successfully")
            else:
                logger.warning(f"Membership not found for removal")
            
            return success
            
        except Exception as e:
            logger.error(f"Error removing member from workspace: {e}", exc_info=True)
            await self.session.rollback()
            return False
    
    async def get_workspace_members(
        self,
        workspace_id: UUID,
        *,
        role: Optional[str] = None,
        is_active: bool = True
    ) -> List[WorkspaceMembership]:
        """
        Get members of a workspace.
        
        Args:
            workspace_id: Workspace UUID
            role: Filter by role
            is_active: Filter by active status
            
        Returns:
            List of memberships
        """
        logger.debug(f"Getting members for workspace {workspace_id}")
        
        try:
            membership_repo = WorkspaceMembershipRepository(self.session)
            members = await membership_repo.find_by_workspace(
                workspace_id=workspace_id,
                role=role,
                is_active=is_active
            )
            
            logger.debug(f"Found {len(members)} members in workspace {workspace_id}")
            return members
            
        except Exception as e:
            logger.error(f"Error getting workspace members: {e}", exc_info=True)
            return []
    
    async def setup_workspace_with_rbac(
        self,
        *,
        account_id: UUID,
        owner_user_id: UUID,
        workspace_name: str,
        workspace_slug: Optional[str] = None,
        description: Optional[str] = None,
        is_default: bool = True,
        admin_emails: Optional[List[str]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Complete workspace setup including RBAC, roles, and permissions.
        
        This method:
        1. Creates the workspace
        2. Sets up baseline permissions for the account
        3. Creates roles (Account Owner, Workspace Admin, Member)
        4. Assigns the owner user as Account Owner
        5. Optionally assigns admin emails as Workspace Admins
        6. Returns comprehensive setup information
        
        Args:
            account_id: Account this workspace belongs to
            owner_user_id: User who will be the account owner
            workspace_name: Name of the workspace
            workspace_slug: Optional slug (auto-generated if not provided)
            description: Optional workspace description
            is_default: Whether this is the default workspace
            admin_emails: Optional list of admin emails to assign as workspace admins
            
        Returns:
            ServiceResult containing workspace, roles, and setup progress
        """
        logger.info(f"Setting up workspace '{workspace_name}' for account {account_id}")
        
        try:
            from core_platform.repositories import RoleRepository, PermissionRepository, UserRoleRepository, UserRepository
            from core_platform.constants import MEMBERSHIP_STATUS_ACTIVE
            
            progress = []
            
            # 1. Create the workspace
            workspace = await self.create_workspace(
                account_id=account_id,
                name=workspace_name,
                slug=workspace_slug,
                description=description or "Primary workspace",
                settings={"is_default": is_default}
            )
            progress.append({"step": "workspace_created", "status": "done", "workspace_id": str(workspace.id)})
            
            # 2. Set up repositories for RBAC
            role_repo = RoleRepository(self.session)
            perm_repo = PermissionRepository(self.session)
            user_repo = UserRepository(self.session)
            user_role_repo = UserRoleRepository(self.session)
            
            # 3. Seed baseline permissions (idempotent)
            perms = [
                {"key": "account.admin", "description": "Account administration", "account_id": account_id},
                {"key": "account.read", "account_id": account_id},
                {"key": "account.update", "account_id": account_id},
                {"key": "user.admin", "account_id": account_id},
                {"key": "user.create", "account_id": account_id},
                {"key": "user.read", "account_id": account_id},
                {"key": "user.update", "account_id": account_id},
                {"key": "workspace.admin", "account_id": account_id},
                {"key": "workspace.create", "account_id": account_id},
                {"key": "workspace.read", "account_id": account_id},
                {"key": "workspace.update", "account_id": account_id},
            ]
            await perm_repo.bulk_create_permissions(perms)
            progress.append({"step": "baseline_permissions_seeded", "status": "done", "count": len(perms)})
            
            # 4. Create roles helper
            async def _ensure_role(name: str, slug: str, keys: List[str]) -> UUID:
                try:
                    role = await role_repo.get_by_slug(account_id, slug)
                    if role:
                        logger.debug(f"Role {slug} already exists")
                        return role.id
                    
                    # Get permission IDs
                    perm_objects = []
                    for key in keys:
                        perm = await perm_repo.get_by_key(account_id, key)
                        if perm:
                            perm_objects.append(perm)
                    
                    role = await role_repo.create_role_with_permissions(
                        account_id=account_id,
                        name=name,
                        slug=slug,
                        description=f"Auto-created {name} role",
                        permissions=perm_objects
                    )
                    logger.info(f"Created role: {name} with {len(perm_objects)} permissions")
                    return role.id
                    
                except Exception as e:
                    logger.error(f"Failed to ensure role {slug}: {e}")
                    raise
            
            # 5. Create baseline roles
            owner_perms = [
                "account.admin", "account.read", "account.update",
                "user.admin", "user.create", "user.read", "user.update",
                "workspace.admin", "workspace.create", "workspace.read", "workspace.update",
            ]
            ws_admin_perms = [
                "workspace.admin", "workspace.create", "workspace.read", "workspace.update", "user.read"
            ]
            member_perms = ["workspace.read"]
            
            owner_role_id = await _ensure_role("Account Owner", "account_owner", owner_perms)
            ws_admin_role_id = await _ensure_role("Workspace Admin", "workspace_admin", ws_admin_perms)
            member_role_id = await _ensure_role("Member", "member", member_perms)
            progress.append({"step": "baseline_roles_seeded", "status": "done", "roles": ["account_owner","workspace_admin","member"]})
            
            # 6. Assign current user as account owner
            await user_role_repo.assign_role(user_id=owner_user_id, role_id=owner_role_id, account_id=account_id)
            progress.append({"step": "owner_assigned", "status": "done", "user_id": str(owner_user_id)})
            
            # 7. Optional: assign workspace admins by email
            admin_users_created = []
            if admin_emails:
                for email in admin_emails:
                    try:
                        email_l = email.lower().strip()
                        existing = await user_repo.get_by_email(email_l)
                        
                        if not existing:
                            temp_user = await user_repo.create_user(
                                email=email_l,
                                first_name=email_l.split("@")[0],
                                last_name="",
                                status="active",
                                meta_data={"created_as": "workspace_admin", "account_id": str(account_id)},
                            )
                            existing = temp_user
                            admin_users_created.append({"email": email_l, "user_id": str(existing.id), "created": True})
                        else:
                            admin_users_created.append({"email": email_l, "user_id": str(existing.id), "created": False})
                            
                        await user_role_repo.assign_role(
                            user_id=existing.id, 
                            role_id=ws_admin_role_id, 
                            account_id=account_id, 
                            workspace_id=workspace.id
                        )
                        
                    except Exception as admin_ex:
                        logger.warning(f"Failed to create/assign admin {email}: {admin_ex}")
                        
                progress.append({"step": "admin_users_assigned", "status": "done", "admins": admin_users_created})
            
            await self.session.commit()
            
            return ServiceResult.success_result(
                message=f"Workspace '{workspace_name}' setup completed successfully",
                data={
                    "workspace": workspace,
                    "roles": {
                        "owner_role_id": str(owner_role_id),
                        "admin_role_id": str(ws_admin_role_id),
                        "member_role_id": str(member_role_id)
                    },
                    "progress": progress,
                    "admin_users": admin_users_created
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to setup workspace: {e}", exc_info=True)
            await self.session.rollback()
            return ServiceResult.error_result(
                message="Failed to setup workspace",
                errors=[str(e)],
                metadata={"account_id": str(account_id), "workspace_name": workspace_name}
            )