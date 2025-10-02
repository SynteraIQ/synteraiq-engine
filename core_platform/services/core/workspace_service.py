"""
Simple Workspace Service following clean logging patterns.

Handles workspace creation, management, and membership operations with
simple logging like auth_service and account_service.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

if TYPE_CHECKING:
    from core_platform.repositories.core.workspace import WorkspaceRepository
    from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
    from core_platform.repositories.core.user import UserRepository
    from core_platform.repositories.core.role import RoleRepository
    from core_platform.repositories.core.permission import PermissionRepository

from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import WorkspaceMembership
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

    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        # Dependency injection for repositories
        workspace_repo: Optional['WorkspaceRepository'] = None,
        workspace_membership_repo: Optional['WorkspaceMembershipRepository'] = None,
        user_repo: Optional['UserRepository'] = None,
        role_repo: Optional['RoleRepository'] = None,
        permission_repo: Optional['PermissionRepository'] = None
    ):
        super().__init__(session)
        self._workspace_repo = workspace_repo
        self._workspace_membership_repo = workspace_membership_repo
        self._user_repo = user_repo
        self._role_repo = role_repo
        self._permission_repo = permission_repo

    async def _get_workspace_repo(self) -> 'WorkspaceRepository':
        """Get or create workspace repository instance."""
        if not self._workspace_repo:
            from core_platform.repositories.core.workspace import WorkspaceRepository
            self._workspace_repo = WorkspaceRepository(self.session)
        return self._workspace_repo

    async def _get_workspace_membership_repo(self) -> 'WorkspaceMembershipRepository':
        """Get or create workspace membership repository instance."""
        if not self._workspace_membership_repo:
            from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
            self._workspace_membership_repo = WorkspaceMembershipRepository(self.session)
        return self._workspace_membership_repo

    async def _get_user_repo(self) -> 'UserRepository':
        """Get or create user repository instance."""
        if not self._user_repo:
            from core_platform.repositories.core.user import UserRepository
            self._user_repo = UserRepository(self.session)
        return self._user_repo

    async def _get_role_repo(self) -> 'RoleRepository':
        """Get or create role repository instance."""
        if not self._role_repo:
            from core_platform.repositories.core.role import RoleRepository
            self._role_repo = RoleRepository(self.session)
        return self._role_repo

    async def _get_permission_repo(self) -> 'PermissionRepository':
        """Get or create permission repository instance."""
        if not self._permission_repo:
            from core_platform.repositories.core.permission import PermissionRepository
            self._permission_repo = PermissionRepository(self.session)
        return self._permission_repo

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
        is_default: bool = False,
        settings: Optional[Dict[str, Any]] = None,
        created_by: Optional[UUID] = None,
        type: Optional[str] = None
    ) -> Workspace:
        """
        Create a new workspace with settings and IQ modules.

        Args:
            account_id: Account this workspace belongs to
            name: Workspace name
            slug: URL-friendly identifier (auto-generated if not provided)
            description: Workspace description
            is_default: Whether this is the default workspace for the account
            settings: Workspace settings including features and iq_modules
            type: Optional workspace classification string

        Returns:
            Created workspace

        Raises:
            ValidationException: Invalid input
            DuplicateResourceException: Slug already exists
            DatabaseException: Database operation failed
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

        logger.info(f"[WORKSPACE CREATION] Starting workspace creation for account {account_id}")
        logger.info(f"[WORKSPACE CREATION] Name: {name}, Slug: {slug}, Default: {is_default}")

        try:
            workspace_repo = await self._get_workspace_repo()

            # Check for duplicate slug within account
            logger.info(f"[WORKSPACE CREATION] Checking for duplicate slug: {slug}")
            existing = await workspace_repo.get_by_slug(slug, account_id)
            if existing:
                logger.warning(f"Duplicate workspace slug: {slug} in account {account_id}")
                raise DuplicateResourceException(f"Workspace with slug '{slug}' already exists in this account")


            # Extract IQ modules from settings
            modules_to_enable = []
            if settings and isinstance(settings, dict):
                modules_to_enable = settings.get('iq_modules', [])
                if modules_to_enable:
                    logger.info(f"[WORKSPACE CREATION] IQ modules to enable: {modules_to_enable}")
                else:
                    logger.info(f"[WORKSPACE CREATION] No IQ modules requested")

            # Build workspace settings - only store workspace-specific settings
            # Only keep iq_modules, everything else comes from account
            workspace_settings = {
                'iq_modules': modules_to_enable if modules_to_enable else [],
                'module_configs': {}  # Initialize empty module configs for setup tracking
            }

            # Initialize module configuration structure for enabled modules
            if modules_to_enable:
                from core_platform.configuration.module_setup_tracking import MODULE_SETUP_REQUIREMENTS

                for module_id in modules_to_enable:
                    if module_id in MODULE_SETUP_REQUIREMENTS:
                        # Initialize each module's config with setup steps marked as not_started
                        workspace_settings['module_configs'][module_id] = {}
                        for step in MODULE_SETUP_REQUIREMENTS[module_id]:
                            workspace_settings['module_configs'][module_id][step['id']] = {
                                'status': 'not_started',
                                'created_at': datetime.now(timezone.utc).isoformat()
                            }

            logger.info(f"[WORKSPACE CREATION] Workspace settings: {workspace_settings}")

            # If this workspace is being set as default, unset any existing default workspace
            if is_default:
                logger.info(f"[WORKSPACE CREATION] Workspace is being set as default, unsetting other defaults")
                await self._unset_other_default_workspaces(account_id)

            # Create workspace using BaseRepository.create_entity() with pre-constructed entity
            logger.info(f"[WORKSPACE CREATION] Creating workspace entity in database")
            workspace = Workspace(
                account_id=account_id,
                name=name,
                slug=slug,
                description=description,
                is_default=is_default,
                settings=workspace_settings,  # Use the cleaned workspace settings
                created_by=created_by,  # Set the creator
                type=type
            )

            workspace = await workspace_repo.create_entity(workspace)
            logger.info(f"[WORKSPACE CREATION] Workspace created with ID: {workspace.id}")

            # Create default roles for the workspace
            logger.info(f"[WORKSPACE CREATION] Creating default workspace roles")
            await self._create_default_workspace_roles(account_id, workspace.id, workspace.name, created_by)

            # Seed account-scoped workspace roles and workspace-scoped product roles
            try:
                await self._seed_workspace_and_product_roles(
                    account_id=account_id,
                    workspace=workspace,
                    modules_to_enable=modules_to_enable,
                    creator_user_id=created_by
                )
            except Exception as seed_err:
                logger.error(f"[WORKSPACE CREATION] Error seeding workspace/product roles: {seed_err}", exc_info=True)
                # Don't fail workspace creation if seeding fails

            # Create templates for each IQ module
            if modules_to_enable:
                logger.info(f"[WORKSPACE CREATION] Setting up IQ modules for workspace {workspace.id}")
                await self._create_iq_templates(workspace.id, modules_to_enable)
                logger.info(f"[WORKSPACE CREATION] IQ modules setup completed")
            else:
                logger.info(f"[WORKSPACE CREATION] No IQ modules to set up")

            logger.info(f"[WORKSPACE CREATION] Committing transaction")
            await self.session.flush()

            logger.info(f"[WORKSPACE CREATION] ✅ Workspace created successfully: {workspace.id}")
            logger.info(f"[WORKSPACE CREATION] Summary: Name={name}, ID={workspace.id}, Modules={modules_to_enable}")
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

    async def _seed_workspace_and_product_roles(
        self,
        *,
        account_id: UUID,
        workspace: Workspace,
        modules_to_enable: List[str],
        creator_user_id: Optional[UUID]
    ) -> None:
        """
        Seed account-scoped workspace roles and workspace-scoped product roles.

        - Account-scoped: "{slug} Admin", "{slug} Viewer"
        - Workspace-scoped product roles (per enabled module): "{slug} {Product} Admin", "{slug} {Product} Viewer"

        Idempotent: skips existing roles and assignments.
        """
        from core_platform.repositories.core.role import RoleRepository
        from core_platform.repositories.core.user_role import UserRoleRepository
        from core_platform.repositories.core.permission import PermissionRepository
        from core_platform.entities.core.rbac import Role, Permission, RolePermission
        from sqlalchemy import text

        role_repo = await self._get_role_repo()
        permission_repo = PermissionRepository(self.session)
        user_role_repo = UserRoleRepository(self.session, current_user_id=self.current_user_id)

        def _to_slug(text_value: str) -> str:
            return str(text_value).lower().replace(' ', '-').replace('/', '-')

        async def ensure_role_with_permissions(
            *,
            name: str,
            slug: str,
            workspace_id: Optional[UUID],
            permissions: List[str],
            description: Optional[str] = None,
            is_system: bool = False
        ) -> Role:
            existing = await role_repo.get_by_slug(slug, account_id=account_id, workspace_id=workspace_id)
            if existing:
                return existing

            role = Role(
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                slug=slug,
                description=description or name,
                role_level="custom",
                is_system=is_system,
                created_by=self.current_user_id
            )
            await role_repo.create_entity(role)

            # Ensure permissions exist and attach
            for perm_key in permissions:
                if not perm_key:
                    continue
                perm = await permission_repo.get_by_key(perm_key, account_id)
                if not perm:
                    perm = Permission(
                        account_id=account_id,
                        key=perm_key,
                        description=f"Permission for {perm_key}",
                        created_by=self.current_user_id
                    )
                    await permission_repo.create_entity(perm)

                # Attach if not already
                stmt = text("SELECT 1 FROM role_permissions WHERE role_id = :rid AND permission_id = :pid")
                res = await self.session.execute(stmt, {"rid": str(role.id), "pid": str(perm.id)})
                if not res.scalar():
                    self.session.add(RolePermission(role_id=role.id, permission_id=perm.id))

            await self.session.flush()
            return role

        # Account-scoped workspace roles
        ws_slug = str(getattr(workspace, 'slug', 'workspace'))
        ws_name = str(getattr(workspace, 'name', 'Workspace'))

        ws_admin_role = await ensure_role_with_permissions(
            name=f"{ws_name} Admin",
            slug=f"{_to_slug(ws_slug)}-admin",
            workspace_id=None,
            permissions=[
                "workspace.read", "workspace.create", "workspace.update", "workspace.delete",
                "workspace.members.read", "workspace.members.create", "workspace.members.update", "workspace.members.delete",
            ],
            description=f"Administrative role for {ws_name}"
        )
        ws_viewer_role = await ensure_role_with_permissions(
            name=f"{ws_name} Viewer",
            slug=f"{_to_slug(ws_slug)}-viewer",
            workspace_id=None,
            permissions=["workspace.read"],
            description=f"Read-only role for {ws_name}"
        )

        # Assign workspace admin to creator at account scope
        if creator_user_id and getattr(ws_admin_role, 'id', None):
            try:
                await user_role_repo.assign_role(
                    user_id=creator_user_id,
                    role_id=ws_admin_role.id,
                    account_id=account_id,
                    workspace_id=None,
                    reason="Workspace creator assigned workspace admin"
                )
            except Exception:
                pass

        # Workspace-scoped product roles for enabled modules
        product_name_map = {
            'capex': 'CapEx',
            'capexiq': 'CapEx',
            'field': 'Field',
            'fieldiq': 'Field'
        }
        for module_id in modules_to_enable or []:
            pid = str(module_id).lower()
            product_name = product_name_map.get(pid, pid.capitalize())
            # Admin
            prod_admin_role = await ensure_role_with_permissions(
                name=f"{ws_name} {product_name} Admin",
                slug=f"{_to_slug(ws_slug)}-{_to_slug(pid)}-admin",
                workspace_id=workspace.id,
                permissions=[f"{pid}.read", f"{pid}.create", f"{pid}.update", f"{pid}.delete"],
                description=f"Administrative role for {product_name} in {ws_name}"
            )
            # Viewer
            await ensure_role_with_permissions(
                name=f"{ws_name} {product_name} Viewer",
                slug=f"{_to_slug(ws_slug)}-{_to_slug(pid)}-viewer",
                workspace_id=workspace.id,
                permissions=[f"{pid}.read"],
                description=f"Read-only role for {product_name} in {ws_name}"
            )

            # Assign product admin to creator within workspace
            if creator_user_id and getattr(prod_admin_role, 'id', None):
                try:
                    await user_role_repo.assign_role(
                        user_id=creator_user_id,
                        role_id=prod_admin_role.id,
                        account_id=None,
                        workspace_id=workspace.id,
                        reason=f"Workspace creator assigned {product_name} admin"
                    )
                except Exception:
                    pass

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
            workspace_repo = await self._get_workspace_repo()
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
            workspace_repo = await self._get_workspace_repo()
            # Repository expects (slug, account_id)
            return await workspace_repo.get_by_slug(slug, account_id)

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
            workspace_repo = await self._get_workspace_repo()
            user_repo = await self._get_user_repo()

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

            # Collect unique creator IDs
            creator_ids = set()
            for workspace in workspaces:
                if hasattr(workspace, 'created_by') and workspace.created_by:
                    creator_ids.add(workspace.created_by)

            # Fetch user details for creators
            creator_map = {}
            for creator_id in creator_ids:
                user = await user_repo.get_by_id(creator_id)
                if user:
                    creator_map[creator_id] = {
                        'id': user.id,
                        'full_name': user.full_name if hasattr(user, 'full_name') else f"{user.first_name} {user.last_name}",
                        'email': user.email
                    }

            # Enrich workspaces with creator info
            enriched_workspaces = []
            for workspace in workspaces:
                # Convert to dict-like enriched object
                workspace_data = {
                    'entity': workspace,
                    'created_by_info': creator_map.get(workspace.created_by) if hasattr(workspace, 'created_by') and workspace.created_by else None
                }
                enriched_workspaces.append(workspace_data)

            logger.info(f"Found {len(workspaces)} workspaces (total: {total}) for account {account_id}")

            # Return enriched data
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Found {total} workspaces",
                data={
                    "items": enriched_workspaces,  # Return enriched data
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
            workspace_repo = await self._get_workspace_repo()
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
            if str(workspace.account_id) != str(account_id):
                logger.warning(f"Workspace {workspace_id} does not belong to account {account_id}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Workspace not found",
                    data=None,
                    errors=["NOT_FOUND"]
                )

            logger.debug(f"Workspace found: {workspace.name}")
            # Return entity directly - mapper will handle transformation
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Workspace details retrieved successfully",
                data=workspace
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
        is_default: Optional[bool] = None,
        settings: Optional[Dict[str, Any]] = None,
        type: Optional[str] = None
    ) -> Optional[Workspace]:
        """
        Update workspace details.

        Args:
            workspace_id: Workspace to update
            name: New name
            description: New description
            is_default: Whether to set as default workspace
            settings: Updated settings (merged with existing)
            type: Optional workspace classification string

        Returns:
            Updated workspace or None if not found
        """
        logger.info(f"Updating workspace: {workspace_id}")

        try:
            workspace_repo = await self._get_workspace_repo()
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

            # Handle default workspace change
            if is_default is not None:
                update_data["is_default"] = is_default
                # If setting as default, unset other defaults
                if is_default:
                    logger.info(f"Setting workspace {workspace_id} as default, unsetting others")
                    await self._unset_other_default_workspaces(workspace.account_id, exclude_workspace_id=workspace_id)

            # Merge settings with existing
            if settings is not None:
                # Create a new dict to ensure SQLAlchemy detects the change
                current_settings = dict(workspace.settings) if workspace.settings else {}
                logger.info(f"Current settings: {current_settings}, New settings: {settings}")
                current_settings.update(settings)
                # Assign a completely new dict to trigger change detection
                update_data["settings"] = current_settings
                logger.info(f"Merged settings: {update_data['settings']}")

            # Update type if provided
            if type is not None:
                update_data["type"] = type

            if update_data:
                logger.info(f"Updating workspace with data: {update_data}")
                # Add current_user_id for audit tracking
                update_data['current_user_id'] = self.current_user_id
                updated_workspace = await workspace_repo.update_by_id(workspace_id, **update_data)

                # For JSON fields, we need to explicitly mark them as modified
                if "settings" in update_data and updated_workspace:
                    from sqlalchemy.orm.attributes import flag_modified
                    flag_modified(updated_workspace, "settings")

                await self.session.flush()
                logger.info(f"Updated workspace settings: {updated_workspace.settings if updated_workspace else 'None'}")

                # Check if CapEx was newly enabled and set it up if needed
                if settings and "iq_modules" in settings:
                    new_modules = settings.get("iq_modules", [])
                    old_modules = workspace.settings.get("iq_modules", []) if workspace.settings else []

                    # Check if CapEx was newly added
                    if "capex" in new_modules and "capex" not in old_modules:
                        logger.info(f"CapEx module newly enabled for workspace {workspace_id}, setting up workflows...")
                        await self._setup_capex_iq(workspace_id)

                    # Check for other newly enabled modules
                    if "knowledge" in new_modules and "knowledge" not in old_modules:
                        logger.info(f"Knowledge module newly enabled for workspace {workspace_id}")
                        await self._setup_knowledge_iq(workspace_id)

                    if "field" in new_modules and "field" not in old_modules:
                        logger.info(f"Field module newly enabled for workspace {workspace_id}")
                        await self._setup_field_iq(workspace_id)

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
            workspace_repo = await self._get_workspace_repo()

            success = await workspace_repo.delete_by_id(workspace_id, soft=soft_delete, current_user_id=current_user_id or self.current_user_id)

            if success:
                await self.session.flush()
                logger.info(f"Workspace deleted successfully: {workspace_id}")
            else:
                logger.warning(f"Workspace not found for deletion: {workspace_id}")

            return success

        except Exception as e:
            logger.error(f"Error deleting workspace {workspace_id}: {e}", exc_info=True)
            await self.session.rollback()
            return False

    async def _create_default_workspace_roles(
        self,
        account_id: UUID,
        workspace_id: UUID,
        workspace_name: str,
        created_by: Optional[UUID] = None
    ) -> None:
        """
        Create default workspace-specific roles.

        Creates standard roles like Admin, Manager, Member, and Viewer
        for the workspace with appropriate permissions.

        Args:
            account_id: Account UUID
            workspace_id: Workspace UUID
            workspace_name: Name of the workspace
            created_by: User ID creating the roles
        """
        try:
            logger.info(f"[WORKSPACE ROLES] Creating default roles for workspace {workspace_id}")

            role_repo = await self._get_role_repo()

            # Create only Workspace Admin role with full permissions
            default_roles = [
                {
                    "name": f"{workspace_name} Workspace Admin",
                    "slug": f"{workspace_name.lower().replace(' ', '-')}-workspace-admin",
                    "description": f"Full administrative access to {workspace_name} workspace with all permissions",
                    "role_level": "admin",
                    "is_system": False,  # Custom role, not system
                    "permissions": [
                        # Workspace permissions
                        "workspace.read",
                        "workspace.create",
                        "workspace.update",
                        "workspace.delete",
                        "workspace.manage",
                        "workspace.admin",
                        "workspace.members.read",
                        "workspace.members.create",
                        "workspace.members.update",
                        "workspace.members.delete",

                        # Department permissions
                        "department.read",
                        "department.create",
                        "department.update",
                        "department.delete",

                        # User management
                        "user.read",
                        "user.create",
                        "user.update",
                        "user.delete",

                        # Role management
                        "role.read",
                        "role.create",
                        "role.update",
                        "role.delete",
                        "role.assign",

                        # CapEx permissions
                        "capex.proposal.read",
                        "capex.proposal.create",
                        "capex.proposal.update",
                        "capex.proposal.delete",
                        "capex.proposal.submit",
                        "capex.proposal.approve",
                        "capex.proposal.reject",
                        "capex.proposal.delegate",

                        # Project permissions
                        "capex.project.read",
                        "capex.project.create",
                        "capex.project.update",
                        "capex.project.delete",
                        "capex.project.import",
                        "capex.project.export",

                        # Budget permissions
                        "capex.budget.read",
                        "capex.budget.create",
                        "capex.budget.update",
                        "capex.budget.delete",

                        # Approval permissions
                        "capex.approval.read",
                        "capex.approval.admin",
                        "capex.approval.analytics",

                        # Workflow permissions
                        "workflow.read",
                        "workflow.create",
                        "workflow.update",
                        "workflow.delete",
                        "workflow.execute",
                        "workflow.manage"
                    ]
                }
            ]

            # Create each role with workspace scope
            for role_def in default_roles:
                try:
                    # Check if role already exists for this workspace
                    existing = await role_repo.get_by_slug(
                        account_id=account_id,
                        slug=role_def["slug"],
                        workspace_id=workspace_id
                    )

                    if not existing:
                        from core_platform.entities.core.rbac import Role, Permission, RolePermission
                        from core_platform.repositories.core.permission import PermissionRepository

                        role = Role(
                            account_id=account_id,
                            workspace_id=workspace_id,  # Workspace-specific role
                            name=role_def["name"],
                            slug=role_def["slug"],
                            description=role_def["description"],
                            role_level=role_def["role_level"],
                            is_system=role_def["is_system"],
                            created_by=created_by
                        )

                        await role_repo.create_entity(role)
                        logger.info(f"[WORKSPACE ROLES] Created role: {role_def['name']} for workspace {workspace_id}")

                        # Attach permissions to the role
                        if "permissions" in role_def:
                            permission_repo = PermissionRepository(self.session)
                            for perm_key in role_def["permissions"]:
                                try:
                                    # Get or create the permission
                                    permission = await permission_repo.get_by_key(perm_key, account_id)
                                    if not permission:
                                        # Create the permission if it doesn't exist
                                        permission = Permission(
                                            account_id=account_id,
                                            name=perm_key.replace(".", " ").title(),
                                            key=perm_key,
                                            description=f"Permission for {perm_key}",
                                            resource=perm_key.split(".")[0] if "." in perm_key else "general",
                                            action=perm_key.split(".")[-1] if "." in perm_key else perm_key,
                                            is_system=True,
                                            created_by=created_by
                                        )
                                        await permission_repo.create_entity(permission)
                                        logger.debug(f"[WORKSPACE ROLES] Created permission: {perm_key}")

                                    # Check if assignment already exists
                                    from sqlalchemy import select, text
                                    stmt = text(
                                        "SELECT 1 FROM role_permissions WHERE role_id = :role_id AND permission_id = :perm_id"
                                    )
                                    result = await self.session.execute(
                                        stmt, {"role_id": str(role.id), "perm_id": str(permission.id)}
                                    )
                                    if not result.scalar():
                                        # Attach permission to role
                                        role_permission = RolePermission(
                                            role_id=role.id,
                                            permission_id=permission.id
                                        )
                                        self.session.add(role_permission)
                                        logger.debug(f"[WORKSPACE ROLES] Assigned {perm_key} to {role_def['name']}")
                                except Exception as perm_error:
                                    logger.warning(f"[WORKSPACE ROLES] Could not attach permission {perm_key}: {perm_error}")

                            # Flush to ensure all permissions are attached
                            await self.session.flush()
                            logger.info(f"[WORKSPACE ROLES] Attached {len(role_def['permissions'])} permissions to {role_def['name']}")
                    else:
                        logger.info(f"[WORKSPACE ROLES] Role already exists: {role_def['name']} for workspace {workspace_id}")

                except Exception as role_error:
                    logger.error(f"[WORKSPACE ROLES] Error creating role {role_def['name']}: {role_error}")
                    # Continue with other roles even if one fails

            logger.info(f"[WORKSPACE ROLES] ✅ Default roles creation completed for workspace {workspace_id}")

        except Exception as e:
            logger.error(f"[WORKSPACE ROLES] Error creating default workspace roles: {e}", exc_info=True)
            # Don't fail workspace creation if role creation fails
            # Roles can be created later if needed

    async def _unset_other_default_workspaces(
        self,
        account_id: UUID,
        exclude_workspace_id: Optional[UUID] = None
    ) -> None:
        """
        Unset default flag for all other workspaces in the account.

        Args:
            account_id: Account UUID
            exclude_workspace_id: Workspace to exclude from unsetting
        """
        try:
            # Build the update query
            stmt = (
                update(Workspace)
                .where(Workspace.account_id == account_id)
                .where(Workspace.is_default == True)
                .values(is_default=False)
            )

            # Exclude the workspace being set as default if provided
            if exclude_workspace_id:
                stmt = stmt.where(Workspace.id != exclude_workspace_id)

            # Execute the update
            await self.session.execute(stmt)
            logger.info(f"Unset default workspaces for account {account_id} except {exclude_workspace_id}")

        except Exception as e:
            logger.error(f"Error unsetting default workspaces: {e}", exc_info=True)
            # Don't raise - this is a helper operation

    async def set_default_workspace(
        self,
        workspace_id: UUID,
        account_id: UUID
    ) -> Optional[Workspace]:
        """
        Set a workspace as the default for the account.

        Args:
            workspace_id: Workspace to set as default
            account_id: Account UUID (for verification)

        Returns:
            Updated workspace or None if not found
        """
        logger.info(f"Setting workspace {workspace_id} as default for account {account_id}")

        try:
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace:
                logger.warning(f"Workspace not found: {workspace_id}")
                return None

            # Verify the workspace belongs to the account
            if workspace.account_id != account_id:
                logger.warning(f"Workspace {workspace_id} does not belong to account {account_id}")
                return None

            # Unset all other default workspaces for this account
            await self._unset_other_default_workspaces(account_id, exclude_workspace_id=workspace_id)

            # Set this workspace as default
            workspace = await workspace_repo.update_by_id(
                workspace_id,
                is_default=True
            )

            await self.session.flush()
            logger.info(f"Successfully set workspace {workspace_id} as default")

            return workspace

        except Exception as e:
            logger.error(f"Error setting default workspace: {e}", exc_info=True)
            await self.session.rollback()
            return None

    async def setup_workspace_domain(
        self,
        workspace_id: UUID,
        domain: str,
        settings: Optional[Dict[str, Any]] = None,
        user_id: Optional[UUID] = None
    ) -> ServiceResult:
        """
        Setup workspace with domain-specific configuration and templates.

        Args:
            workspace_id: Workspace to setup
            domain: Domain to enable (finance, hr, it, etc.)
            settings: Domain-specific settings
            user_id: User performing the setup

        Returns:
            ServiceResult with setup details including templates created
        """
        logger.info(f"Setting up workspace {workspace_id} for domain: {domain}")

        try:
            # Get workspace
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace:
                return ServiceResult(
                    success=False,
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Track what we create
            templates_created = []
            definitions_created = []
            roles_created = []

            # Use service layer instead of repositories
            from core_platform.services.workflow.management.template_service import WorkflowTemplateService
            from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService
            from core_platform.services.core.role_service import RoleService
            from core_platform.services.core.user_role_service import UserRoleService

            template_service = WorkflowTemplateService(self.session)
            definition_service = WorkflowDefinitionService(self.session)
            role_service = RoleService(self.session)
            user_role_service = UserRoleService(self.session)

            # Create domain-specific workflow templates
            if domain == "finance":
                # Create workspace-specific finance workflow templates using service
                templates_result = await template_service.create_core_templates(
                    account_id=workspace.account_id,
                    created_by=user_id
                )

                if templates_result.success:
                    for template in templates_result.data:
                        templates_created.append({
                            "id": str(template.id),
                            "approval_title": template.name,
                            "type": "approval",
                            "domain": template.domain,
                            "category": template.category
                        })
                        logger.info(f"Created finance template: {template.name}")

                        # Create workflow definitions from templates
                        definition_result = await definition_service.create_workflow(
                            template_id=template.id,
                            account_id=workspace.account_id,
                            workspace_id=workspace_id,
                            name=f"{template.name} - {workspace.name}",
                            description=f"Workspace-specific {template.description}",
                            workflow_type="finance_approval",
                            created_by=user_id
                        )

                        if definition_result.success:
                            definitions_created.append({
                                "id": str(definition_result.data.id),
                                "approval_title": definition_result.data.name,
                                "workflow_type": definition_result.data.workflow_type
                            })
                            logger.info(f"Created workflow definition: {definition_result.data.name}")
                        else:
                            logger.warning(f"Failed to create definition from template {template.name}: {definition_result.errors}")
                else:
                    logger.warning(f"Failed to create finance templates: {templates_result.errors}")

                # Create finance-specific workspace roles
                finance_roles = [
                    {
                        "approval_title": "Workspace Admin",
                        "account_id": workspace.account_id,
                        "description": "Full control over workspace",
                        "permissions": ["workspace.admin", "workspace.manage", "workflow.create", "workflow.manage"],
                        "created_by": user_id
                    },
                    {
                        "approval_title": "Finance Manager",
                        "account_id": workspace.account_id,
                        "description": "Approve finance requests",
                        "permissions": ["workflow.approve", "finance.manage", "proposal.approve"],
                        "created_by": user_id
                    },
                    {
                        "approval_title": "Department Head",
                        "account_id": workspace.account_id,
                        "description": "Approve department expenses",
                        "permissions": ["department.manage", "proposal.approve.department"],
                        "created_by": user_id
                    },
                    {
                        "approval_title": "CFO",
                        "account_id": workspace.account_id,
                        "description": "Approve high-value items",
                        "permissions": ["finance.cfo", "proposal.approve.high_value"],
                        "created_by": user_id
                    },
                    {
                        "approval_title": "Finance Reviewer",
                        "account_id": workspace.account_id,
                        "description": "Review and process requests",
                        "permissions": ["finance.review", "proposal.process"],
                        "created_by": user_id
                    },
                    {
                        "approval_title": "Finance Viewer",
                        "account_id": workspace.account_id,
                        "description": "Read-only access to finance data",
                        "permissions": ["finance.view", "proposal.view"],
                        "created_by": user_id
                    }
                ]

                for role_data in finance_roles:
                    try:
                        role_result = await role_service.create(role_data)
                        if role_result.success:
                            role_info = role_result.data["role"]
                            roles_created.append({
                                "id": role_info["id"],
                                "approval_title": role_info["name"],
                                "description": role_info["description"]
                            })
                            logger.info(f"Created workspace role: {role_info['name']}")

                            # Assign workspace admin role to the user who setup the workspace
                            if role_info["name"] == "Workspace Admin" and user_id:
                                assignment_result = await user_role_service.assign_role(
                                    user_id=user_id,
                                    role_id=UUID(role_info["id"]),
                                    scope="workspace",
                                    account_id=workspace.account_id,
                                    workspace_id=workspace_id,
                                    assigned_by=user_id
                                )

                                if assignment_result.success:
                                    logger.info(f"Assigned Workspace Admin role to user {user_id}")
                                else:
                                    logger.warning(f"Failed to assign admin role: {assignment_result.errors}")
                        else:
                            logger.warning(f"Failed to create role {role_data['name']}: {role_result.errors}")
                    except Exception as e:
                        logger.warning(f"Failed to create role {role_data['name']}: {e}")

            elif domain == "hr":
                # Create HR workflow templates
                # TODO: Add HR-specific templates (leave approval, onboarding, etc.)
                pass

            elif domain == "it":
                # Create IT workflow templates
                # TODO: Add IT-specific templates (access request, incident management, etc.)
                pass

            # Update workspace settings to track enabled domains
            current_settings = workspace.settings or {}
            enabled_domains = current_settings.get("enabled_domains", [])
            if domain not in enabled_domains:
                enabled_domains.append(domain)
            current_settings["enabled_domains"] = enabled_domains

            # Add domain-specific settings
            if settings:
                domain_settings = current_settings.get("domain_settings", {})
                domain_settings[domain] = settings
                current_settings["domain_settings"] = domain_settings

            # Update workspace
            await workspace_repo.update_by_id(
                workspace_id,
                settings=current_settings
            )

            await self.session.flush()

            logger.info(f"Workspace {workspace_id} setup completed for {domain} domain")

            return ServiceResult(
                success=True,
                message=f"Workspace setup completed for {domain} domain",
                data={
                    "workspace_id": str(workspace_id),
                    "domain": domain,
                    "templates_created": templates_created,
                    "definitions_created": definitions_created,
                    "roles_created": roles_created,
                    "enabled_domains": enabled_domains,
                    "setup_summary": {
                        "templates_count": len(templates_created),
                        "definitions_count": len(definitions_created),
                        "roles_count": len(roles_created),
                        "admin_assigned": any(role["name"] == "Workspace Admin" for role in roles_created)
                    }
                }
            )

        except Exception as e:
            logger.error(f"Error setting up workspace domain: {e}", exc_info=True)
            await self.session.rollback()

            # Provide more specific error messages
            error_message = str(e)
            if "duplicate key" in error_message.lower():
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Workspace setup already completed for this domain",
                    errors=["DOMAIN_ALREADY_SETUP"]
                )
            elif "workflow" in error_message.lower() and "template" in error_message.lower():
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Workflow templates already exist for this workspace",
                    errors=["TEMPLATES_ALREADY_EXIST"]
                )
            else:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message=f"Failed to setup workspace: {str(e)}",
                    errors=["SETUP_ERROR"]
                )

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
            workspace_repo = await self._get_workspace_repo()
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
            # Create membership using entity
            membership = WorkspaceMembership(
                workspace_id=workspace_id,
                user_id=user_id,
                status="active",
                meta={
                    "role": role,
                    "added_by": str(added_by) if added_by else None
                }
            )
            self.session.add(membership)

            await self.session.flush()

            logger.info(f"User {user_id} added to workspace {workspace_id} successfully")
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
                await self.session.flush()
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

    # ========================================================================
    # IQ Module Operations
    # ========================================================================

    async def _create_iq_templates(self, workspace_id: UUID, iq_modules: List[str]) -> None:
        """
        Create templates and configurations for enabled IQ modules.

        Args:
            workspace_id: Workspace UUID
            iq_modules: List of IQ module IDs to set up
        """
        logger.info(f"[IQ SETUP] Starting IQ module setup for workspace {workspace_id}")
        logger.info(f"[IQ SETUP] Modules to configure: {iq_modules}")

        for module_id in iq_modules:
            try:
                # Handle both formats: with and without "_iq" suffix
                module_normalized = module_id.replace("_iq", "") if "_iq" in module_id else module_id

                if module_normalized == "knowledge":
                    logger.info(f"[IQ SETUP] Setting up Knowledge IQ")
                    await self._setup_knowledge_iq(workspace_id)
                elif module_normalized == "capex":
                    logger.info(f"[IQ SETUP] Setting up CapEx IQ")
                    await self._setup_capex_iq(workspace_id)
                elif module_normalized == "field":
                    logger.info(f"[IQ SETUP] Setting up Field IQ")
                    await self._setup_field_iq(workspace_id)
                elif module_normalized == "workflow":
                    logger.info(f"[IQ SETUP] Setting up Workflow IQ")
                    await self._setup_workflow_iq(workspace_id)
                elif module_normalized == "safety":
                    logger.info(f"[IQ SETUP] Setting up Safety IQ")
                    await self._setup_safety_iq(workspace_id)
                # Add other modules as needed

                logger.info(f"[IQ SETUP] ✅ Successfully set up {module_id} for workspace {workspace_id}")
            except Exception as e:
                logger.error(f"Failed to set up {module_id}: {e}", exc_info=True)
                # Re-raise to ensure transaction rollback - workspace creation should be atomic
                raise DatabaseException(f"Failed to set up IQ module '{module_id}': {str(e)}")

    async def _setup_knowledge_iq(self, workspace_id: UUID) -> None:
        """Set up KnowledgeIQ foundation module."""
        # TODO: Create document libraries, RAG configuration, etc.
        logger.info(f"Setting up KnowledgeIQ for workspace {workspace_id}")

    async def _setup_capex_iq(self, workspace_id: UUID) -> None:
        """
        Set up CapEx IQ module with templates and workflows.

        Creates:
        1. Workflow templates for CapEx approvals
        2. Default workflow definitions
        3. Approval matrices
        4. Document templates
        """
        logger.info(f"[CAPEX SETUP] Starting CapEx IQ setup for workspace {workspace_id}")

        try:
            # Import workflow builders
            logger.info(f"[CAPEX SETUP] Importing workflow builders")
            from flow.flows.finance.capex.standard_workflow_builder import StandardCapExWorkflowBuilder
            from flow.flows.finance.capex.capex_default_builder import CapExDefaultBuilder

            # Get workspace to access account_id
            logger.info(f"[CAPEX SETUP] Fetching workspace details")
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace:
                logger.error(f"Workspace {workspace_id} not found for CapEx setup")
                return

            # Check if CapEx workflows already exist for this workspace to avoid duplicates
            from core_platform.repositories.workflow.definition import WorkflowDefinitionRepository
            workflow_def_repo = WorkflowDefinitionRepository(self.session)

            from sqlalchemy import select, and_, func
            stmt = select(func.count()).select_from(workflow_def_repo.model).where(
                and_(
                    workflow_def_repo.model.workspace_id == workspace_id,
                    workflow_def_repo.model.workflow_type.in_(['capex_budgeted', 'capex_unbudgeted'])
                )
            )
            result = await self.session.execute(stmt)
            existing_count = result.scalar() or 0

            if existing_count > 0:
                logger.info(f"[CAPEX SETUP] CapEx workflows already exist for workspace {workspace_id} (found {existing_count}). Skipping setup.")
                return

            # 1. Create CapEx workflow templates
            logger.info(f"[CAPEX SETUP] Step 1/4: Creating workflow templates")
            await self._create_capex_workflow_templates(workspace.account_id, workspace_id)
            logger.info(f"[CAPEX SETUP] ✓ Workflow templates created")

            # 2. Create default CapEx workflow definitions
            logger.info(f"[CAPEX SETUP] Step 2/4: Creating default workflow definitions")
            await self._create_capex_workflow_definitions(workspace.account_id, workspace_id)
            logger.info(f"[CAPEX SETUP] ✓ Workflow definitions created")

            # 3. Create CapEx document templates
            logger.info(f"[CAPEX SETUP] Step 3/4: Creating document templates")
            await self._create_capex_document_templates(workspace_id)
            logger.info(f"[CAPEX SETUP] ✓ Document templates created")

            # 4. Set up CapEx approval matrices
            logger.info(f"[CAPEX SETUP] Step 4/4: Setting up approval matrices")
            await self._setup_capex_approval_matrix(workspace_id)
            logger.info(f"[CAPEX SETUP] ✓ Approval matrices configured")

            logger.info(f"[CAPEX SETUP] ✅ Successfully completed CapEx IQ setup for workspace {workspace_id}")

        except Exception as e:
            logger.error(f"Failed to set up CapEx IQ for workspace {workspace_id}: {e}", exc_info=True)
            # Re-raise to ensure transaction rollback - workspace creation should be atomic
            raise DatabaseException(f"Failed to set up CapEx IQ: {str(e)}")

    async def _setup_field_iq(self, workspace_id: UUID) -> None:
        """Set up Field IQ module."""
        # TODO: Create field report templates, asset tracking, etc.
        logger.info(f"Setting up Field IQ for workspace {workspace_id}")

    async def _setup_workflow_iq(self, workspace_id: UUID) -> None:
        """Set up Workflow IQ module."""
        # TODO: Create workflow templates, automation rules, etc.
        logger.info(f"Setting up Workflow IQ for workspace {workspace_id}")

    async def _setup_safety_iq(self, workspace_id: UUID) -> None:
        """Set up Safety IQ module."""
        # TODO: Create safety checklists, incident templates, etc.
        logger.info(f"Setting up Safety IQ for workspace {workspace_id}")

    # ========================================================================
    # CapEx IQ Helper Methods
    # ========================================================================

    async def _create_capex_workflow_templates(self, account_id: UUID, workspace_id: UUID) -> None:
        """Create CapEx workflow templates using WorkflowTemplateService."""
        from core_platform.services.workflow.management.template_service import WorkflowTemplateService

        try:
            # Use the workflow template service to create core templates
            template_service = WorkflowTemplateService(self.session)

            # Create core templates (this includes budgeted and unbudgeted CapEx templates)
            result = await template_service.create_core_templates(
                account_id=account_id,
                created_by=workspace_id  # Using workspace_id as created_by for system-created templates
            )

            if result.success:
                logger.info(f"[CAPEX WORKFLOW TEMPLATES] ✅ Successfully created {len(result.data)} workflow templates for account {account_id}")
                for template in result.data:
                    if isinstance(template, dict):
                        logger.info(f"[CAPEX WORKFLOW TEMPLATES]   - Template: {template.get('name', 'Unknown')} (ID: {template.get('id', 'Unknown')})")
            else:
                logger.error(f"[CAPEX WORKFLOW TEMPLATES] ❌ Failed to create workflow templates: {result.message}")
                raise DatabaseException(f"Failed to create workflow templates: {result.message}")

        except Exception as e:
            logger.error(f"[CAPEX WORKFLOW TEMPLATES] ❌ Exception during template creation: {e}")
            raise  # Re-raise to trigger rollback

    async def _create_capex_workflow_definitions(self, account_id: UUID, workspace_id: UUID) -> None:
        """Create default CapEx workflow definitions using WorkflowDefinitionService."""
        from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService

        try:
            logger.info(f"[CAPEX WORKFLOW DEFINITIONS] Starting creation for account {account_id}, workspace {workspace_id}")

            # Use the workflow definition service to create default definitions
            definition_service = WorkflowDefinitionService(self.session)
            logger.info(f"[CAPEX WORKFLOW DEFINITIONS] Initialized WorkflowDefinitionService")

            # Create default workflow definitions for the workspace
            logger.info(f"[CAPEX WORKFLOW DEFINITIONS] Creating default definitions...")
            result = await definition_service.create_default_definitions(
                account_id=account_id,
                workspace_id=workspace_id,
                created_by=workspace_id  # Using workspace_id as created_by for system-created definitions
            )

            if result.success:
                logger.info(f"[WORKFLOW CREATION] ✅ Created {len(result.data)} default workflow definitions for workspace {workspace_id}")
                for definition in result.data:
                    if isinstance(definition, dict):
                        logger.info(f"[WORKFLOW CREATION]   - {definition.get('name', 'Unknown')} (Type: {definition.get('type', 'Unknown')}))")
            else:
                logger.error(f"[WORKFLOW CREATION] ❌ Failed to create workflow definitions: {result.message}")
                raise DatabaseException(f"Failed to create workflow definitions: {result.message}")

        except Exception as e:
            logger.error(f"Failed to create workflow definitions: {e}")
            raise  # Re-raise to trigger rollback

    async def _create_capex_document_templates(self, workspace_id: UUID) -> None:
        """Create CapEx document templates."""
        # TODO: Implement document template creation
        # This would create:
        # - CapEx proposal form template
        # - Budget justification template
        # - ROI calculation template
        # - Vendor comparison template
        logger.debug(f"Creating CapEx document templates for workspace {workspace_id}")

    async def _setup_capex_approval_matrix(self, workspace_id: UUID) -> None:
        """
        Set up CapEx approval matrix with roles and thresholds.

        Creates:
        1. Approval roles (GM, VP, EVP, Deputy CEO, CEO)
        2. CapEx-specific permissions
        3. Approval threshold configurations
        4. Role-to-threshold mappings
        """
        logger.info(f"[APPROVAL MATRIX] Starting approval matrix setup for workspace {workspace_id}")

        try:
            # Get workspace for account_id
            workspace_repo = await self._get_workspace_repo()
            workspace = await workspace_repo.get_by_id(workspace_id)
            if not workspace:
                logger.error(f"Workspace {workspace_id} not found for approval matrix setup")
                return

            account_id = workspace.account_id

            # 1. Create CapEx approval roles
            await self._create_capex_approval_roles(account_id)

            # 2. Create CapEx approval permissions
            await self._create_capex_approval_permissions(account_id)

            # 3. Assign permissions to roles
            await self._assign_capex_permissions_to_roles(account_id)

            # 4. Create approval threshold configurations
            await self._create_approval_thresholds(account_id, workspace_id)

            logger.info(f"Successfully set up CapEx approval matrix for workspace {workspace_id}")

        except Exception as e:
            logger.error(f"Failed to set up approval matrix: {e}", exc_info=True)

    async def _create_capex_approval_roles(self, account_id: UUID) -> None:
        """Create CapEx approval roles."""
        from core_platform.entities.core.rbac import Role
        from core_platform.repositories.core.role import RoleRepository

        role_repo = RoleRepository(self.session)

        roles_to_create = [
            {
                "slug": "gm",
                "approval_title": "General Manager",
                "description": "General Manager - CapEx approver for amounts up to 5L"
            },
            {
                "slug": "vp",
                "approval_title": "Vice President",
                "description": "Vice President - CapEx approver for amounts 5L-10L"
            },
            {
                "slug": "evp",
                "approval_title": "Executive VP",
                "description": "Executive Vice President - CapEx approver for amounts 10L-15L"
            },
            {
                "slug": "deputy-ceo",
                "approval_title": "Deputy CEO",
                "description": "Deputy CEO - CapEx approver for amounts 15L-20L"
            },
            {
                "slug": "ceo",
                "approval_title": "CEO",
                "description": "Chief Executive Officer - CapEx approver for amounts above 20L"
            }
        ]

        for role_data in roles_to_create:
            try:
                # Check if role already exists - note: get_by_slug expects (slug, account_id)
                existing_role = await role_repo.get_by_slug(role_data["slug"], account_id)
                if not existing_role:
                    role = Role(
                        account_id=account_id,
                        slug=role_data["slug"],
                        name=role_data["approval_title"],  # Use approval_title as name
                        description=role_data["description"],
                        is_system=False
                    )
                    self.session.add(role)
                    logger.info(f"Created CapEx approval role: {role_data['approval_title']}")
                else:
                    logger.debug(f"Role already exists: {role_data['approval_title']}")
            except Exception as e:
                logger.error(f"Failed to create role {role_data.get('approval_title', role_data.get('slug'))}: {e}")

    async def _create_capex_approval_permissions(self, account_id: UUID) -> None:
        """Create CapEx approval permissions."""
        from core_platform.entities.core.rbac import Permission
        from core_platform.repositories.core.permission import PermissionRepository

        permission_repo = PermissionRepository(self.session)

        permissions_to_create = [
            {
                "key": "capex.approve.level1",
                "description": "Approve CapEx proposals up to 5L (GM level)"
            },
            {
                "key": "capex.approve.level2",
                "description": "Approve CapEx proposals 5L-10L (VP level)"
            },
            {
                "key": "capex.approve.level3",
                "description": "Approve CapEx proposals 10L-15L (EVP level)"
            },
            {
                "key": "capex.approve.level4",
                "description": "Approve CapEx proposals 15L-20L (Deputy CEO level)"
            },
            {
                "key": "capex.approve.level5",
                "description": "Approve CapEx proposals above 20L (CEO level)"
            },
            {
                "key": "capex.delegate",
                "description": "Delegate CapEx approval authority"
            },
            {
                "key": "capex.escalate",
                "description": "Escalate CapEx proposals to higher authority"
            }
        ]

        for perm_data in permissions_to_create:
            try:
                # Check if permission already exists
                existing_perm = await permission_repo.get_by_key(perm_data["key"], account_id)
                if not existing_perm:
                    permission = Permission(
                        account_id=account_id,
                        key=perm_data["key"],
                        description=perm_data["description"]
                    )
                    self.session.add(permission)
                    logger.info(f"Created CapEx permission: {perm_data['key']}")
                else:
                    logger.debug(f"Permission already exists: {perm_data['key']}")
            except Exception as e:
                logger.error(f"Failed to create permission {perm_data['key']}: {e}")

    async def _assign_capex_permissions_to_roles(self, account_id: UUID) -> None:
        """Assign CapEx permissions to approval roles."""
        from core_platform.entities.core.rbac import RolePermission
        from core_platform.repositories.core.role import RoleRepository
        from core_platform.repositories.core.permission import PermissionRepository

        role_repo = RoleRepository(self.session)
        permission_repo = PermissionRepository(self.session)

        # Define role-permission mappings
        role_permission_mappings = [
            # GM gets level 1 approval and delegation
            ("gm", ["capex.approve.level1", "capex.delegate"]),
            # VP gets level 1-2 approval, delegation, and escalation
            ("vp", ["capex.approve.level1", "capex.approve.level2", "capex.delegate", "capex.escalate"]),
            # EVP gets level 1-3 approval, delegation, and escalation
            ("evp", ["capex.approve.level1", "capex.approve.level2", "capex.approve.level3",
                    "capex.delegate", "capex.escalate"]),
            # Deputy CEO gets level 1-4 approval, delegation, and escalation
            ("deputy-ceo", ["capex.approve.level1", "capex.approve.level2", "capex.approve.level3",
                           "capex.approve.level4", "capex.delegate", "capex.escalate"]),
            # CEO gets all levels
            ("ceo", ["capex.approve.level1", "capex.approve.level2", "capex.approve.level3",
                    "capex.approve.level4", "capex.approve.level5", "capex.delegate", "capex.escalate"])
        ]

        for role_slug, permission_keys in role_permission_mappings:
            try:
                role = await role_repo.get_by_slug(role_slug, account_id)
                if role:
                    for perm_key in permission_keys:
                        permission = await permission_repo.get_by_key(perm_key, account_id)
                        if permission:
                            # Check if assignment already exists
                            from sqlalchemy import select, text
                            stmt = text(
                                "SELECT 1 FROM role_permissions WHERE role_id = :role_id AND permission_id = :perm_id"
                            )
                            result = await self.session.execute(
                                stmt, {"role_id": str(role.id), "perm_id": str(permission.id)}
                            )
                            if not result.scalar():
                                role_permission = RolePermission(
                                    role_id=role.id,
                                    permission_id=permission.id
                                )
                                self.session.add(role_permission)
                                logger.debug(f"Assigned {perm_key} to {role_slug}")
                else:
                    logger.warning(f"Role not found: {role_slug}")
            except Exception as e:
                logger.error(f"Failed to assign permissions to {role_slug}: {e}")

    async def _create_approval_thresholds(self, account_id: UUID, workspace_id: UUID) -> None:
        """
        Create CapEx approval threshold configurations using ApprovalThresholdService.

        Uses the proper service layer to create approval thresholds instead of
        directly creating entities, following the layered architecture pattern.
        """
        from core_platform.services.finance.capex.approval_threshold_service import ApprovalThresholdService

        threshold_service = ApprovalThresholdService(self.session)

        # Create default approval thresholds using the service
        result = await threshold_service.create_default_thresholds(
            account_id=account_id,
            workspace_id=workspace_id,
            created_by=workspace_id  # Use workspace_id as created_by for system-created thresholds
        )

        if not result.success:
            logger.error(f"Failed to create approval thresholds: {result.errors}")
            raise Exception(f"Failed to create approval thresholds: {result.errors[0] if result.errors else 'Unknown error'}")

        logger.info(f"✅ Created approval thresholds for workspace")

    async def _setup_audit_iq(self, workspace_id: UUID) -> None:
        """Set up Audit IQ module."""
        # TODO: Create audit templates, compliance checklists, etc.
        logger.info(f"Setting up Audit IQ for workspace {workspace_id}")

    async def _setup_resource_iq(self, workspace_id: UUID) -> None:
        """Set up Resource IQ module."""
        # TODO: Create resource allocation templates, capacity planning, etc.
        logger.info(f"Setting up Resource IQ for workspace {workspace_id}")

    async def _setup_finops_iq(self, workspace_id: UUID) -> None:
        """Set up FinOps IQ module."""
        # TODO: Create financial operations templates, cost tracking, etc.
        logger.info(f"Setting up FinOps IQ for workspace {workspace_id}")

    async def _setup_compliance_iq(self, workspace_id: UUID) -> None:
        """Set up Compliance IQ module."""
        # TODO: Create compliance templates, regulatory tracking, etc.
        logger.info(f"Setting up Compliance IQ for workspace {workspace_id}")

    # ========================================================================
    # Metadata Operations
    # ========================================================================

    async def get_workspace_metadata(
        self,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get comprehensive metadata for workspace configuration.

        Args:
            account_id: Account UUID

        Returns:
            ServiceResult with metadata including workspace types, limits, and statistics
        """
        logger.info(f"Getting workspace metadata for account {account_id}")

        try:
            workspace_repo = await self._get_workspace_repo()

            # Get workspace statistics
            workspaces = await workspace_repo.find_by_account(account_id)
            active_workspaces = [w for w in workspaces if not w.deleted_at]

            # Count active IQ modules across all workspaces
            active_iq_modules = set()
            for workspace in active_workspaces:
                if workspace.metadata and 'iq_modules' in workspace.metadata:
                    active_iq_modules.update(workspace.metadata['iq_modules'])

            metadata = {
                "workspace_types": [
                    {"id": "default", "name": "Standard Workspace", "description": "General purpose workspace"},
                    {"id": "project", "name": "Project Workspace", "description": "Project-focused workspace"},
                    {"id": "department", "name": "Department Workspace", "description": "Department-specific workspace"},
                    {"id": "regional", "name": "Regional Workspace", "description": "Regional operations workspace"}
                ],
                "settings_schema": {
                    "theme": {"type": "string", "enum": ["light", "dark", "auto"]},
                    "timezone": {"type": "string", "format": "timezone"},
                    "currency": {"type": "string", "enum": ["USD", "EUR", "INR", "GBP"]},
                    "fiscal_year_start": {"type": "integer", "min": 1, "max": 12}
                },
                "limits": {
                    "max_users": 1000,
                    "max_projects": 10000,
                    "max_storage_gb": 1000,
                    "max_api_calls_per_month": 1000000,
                    "max_iq_modules": 10
                },
                "statistics": {
                    "total_workspaces": len(workspaces),
                    "active_workspaces": len(active_workspaces),
                    "active_iq_modules": list(active_iq_modules),
                    "storage_used_gb": 0  # TODO: Calculate actual storage
                }
            }

            return ServiceResult(
                success=True,
                data=metadata,
                message="Settings info retrieved successfully"
            )

        except Exception as e:
            logger.error(f"Error getting workspace settings info: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                message=f"Failed to get workspace settings info: {str(e)}",
                errors=["SETTINGS_ERROR"]
            )
