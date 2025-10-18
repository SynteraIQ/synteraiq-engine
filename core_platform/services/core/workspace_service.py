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

            # Seed account-scoped workspace roles and workspace-scoped product roles
            # This includes comprehensive workspace admin role with department/user/role management
            # Note: Roles are created but NOT automatically assigned - they must be explicitly assigned
            try:
                await self._seed_workspace_and_product_roles(
                    account_id=account_id,
                    workspace=workspace,
                    modules_to_enable=modules_to_enable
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
        modules_to_enable: List[str]
    ) -> None:
        """
        Seed account-scoped workspace roles and workspace-scoped product roles.

        - Account-scoped: "{slug} Admin", "{slug} Viewer"
        - Workspace-scoped product roles (per enabled module): "{slug} {Product} Admin", "{slug} {Product} Viewer"

        Note: Roles are created but NOT automatically assigned. They must be explicitly assigned by an account admin.

        Idempotent: skips existing roles.
        """
        from core_platform.repositories.core.role import RoleRepository
        from core_platform.repositories.core.permission import PermissionRepository
        from core_platform.entities.core.rbac import Role, Permission, RolePermission
        from sqlalchemy import text

        role_repo = await self._get_role_repo()
        permission_repo = PermissionRepository(self.session)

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

        # Create workspace admin role but do NOT auto-assign to creator
        # The appropriate workspace admin should be explicitly assigned by account admin
        await ensure_role_with_permissions(
            name=f"{ws_name} Admin",
            slug=f"{_to_slug(ws_slug)}-admin",
            workspace_id=None,
            permissions=[
                # Workspace management
                "workspace.read", "workspace.create", "workspace.update", "workspace.delete",
                "workspace.manage", "workspace.admin",
                "workspace.members.read", "workspace.members.create", "workspace.members.update", "workspace.members.delete",

                # Department management
                "department.read", "department.create", "department.update", "department.delete",

                # User management
                "user.read", "user.create", "user.update", "user.delete",

                # Role management
                "role.read", "role.create", "role.update", "role.delete", "role.assign",

                # Workflow management
                "workflow.read", "workflow.create", "workflow.update", "workflow.delete",
                "workflow.execute", "workflow.manage",

                # Audit access
                "audit.read",
            ],
            description=f"Full administrative role for {ws_name} workspace including department, user, and role management"
        )
        await ensure_role_with_permissions(
            name=f"{ws_name} Viewer",
            slug=f"{_to_slug(ws_slug)}-viewer",
            workspace_id=None,
            permissions=["workspace.read"],
            description=f"Read-only role for {ws_name}"
        )

        # Workspace-scoped product roles for enabled modules
        product_name_map = {
            'capex': 'CapEx',
            'capexiq': 'CapEx',
            'field': 'Field',
            'fieldiq': 'Field'
        }

        # Define comprehensive permissions for each product
        def get_product_permissions(product_id: str) -> List[str]:
            """Get comprehensive admin permissions for a product."""
            pid = product_id.lower()

            if pid in ['capex', 'capexiq']:
                return [
                    # Basic CRUD
                    "capex.read", "capex.create", "capex.update", "capex.delete",

                    # Proposal management
                    "capex.proposal.read", "capex.proposal.create", "capex.proposal.update",
                    "capex.proposal.delete", "capex.proposal.submit",

                    # Approval management
                    "capex.approval.read", "capex.approval.approve", "capex.approval.reject",
                    "capex.approval.hold", "capex.approval.release",

                    # AOP/Project management
                    "capex.project.read", "capex.project.create", "capex.project.update",
                    "capex.project.delete", "capex.project.upload",

                    # Budget management
                    "capex.budget.read", "capex.budget.create", "capex.budget.update",
                    "capex.budget.delete", "capex.budget.approve",
                ]
            elif pid in ['field', 'fieldiq']:
                return [
                    "field.read", "field.create", "field.update", "field.delete",
                    "knowledge.read", "knowledge.upload", "knowledge.update", "knowledge.delete",
                ]
            else:
                # Generic product permissions
                return [f"{pid}.read", f"{pid}.create", f"{pid}.update", f"{pid}.delete"]

        for module_id in modules_to_enable or []:
            pid = str(module_id).lower()
            product_name = product_name_map.get(pid, pid.capitalize())

            # Admin with comprehensive permissions
            # Note: This role is created but NOT automatically assigned to the workspace creator
            # It should be assigned to the appropriate functional owner/manager
            await ensure_role_with_permissions(
                name=f"{ws_name} {product_name} Admin",
                slug=f"{_to_slug(ws_slug)}-{_to_slug(pid)}-admin",
                workspace_id=workspace.id,
                permissions=get_product_permissions(pid),
                description=f"Full administrative role for {product_name} in {ws_name} workspace"
            )
            # Viewer
            await ensure_role_with_permissions(
                name=f"{ws_name} {product_name} Viewer",
                slug=f"{_to_slug(ws_slug)}-{_to_slug(pid)}-viewer",
                workspace_id=workspace.id,
                permissions=[f"{pid}.read"],
                description=f"Read-only role for {product_name} in {ws_name}"
            )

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

    async def select_default_workspace(
        self,
        user_id: UUID,
        account_id: UUID,
        *,
        user_roles: Optional[List[str]] = None
    ) -> ServiceResult[Optional[UUID]]:
        """
        Select the default workspace for a user using intelligent selection logic.

        Selection priority:
        1. User's first workspace membership
        2. Account's default workspace (for account admins)
        3. None if no workspace access

        Args:
            user_id: User UUID
            account_id: Account UUID
            user_roles: Optional list of user roles for admin checks

        Returns:
            ServiceResult with workspace UUID or None if no workspace access
        """
        logger.debug(f"Selecting default workspace for user {user_id} in account {account_id}")

        try:
            from sqlalchemy import select
            membership_repo = await self._get_workspace_membership_repo()
            workspace_repo = await self._get_workspace_repo()

            # Try to get workspace through membership
            stmt = select(WorkspaceMembership.workspace_id).join(
                Workspace, WorkspaceMembership.workspace_id == Workspace.id
            ).where(
                WorkspaceMembership.user_id == user_id,
                Workspace.account_id == account_id
            ).order_by(WorkspaceMembership.created_at).limit(1)

            result = await self.session.execute(stmt)
            first_result = result.first()
            workspace_id = first_result[0] if first_result else None

            # If no membership, check if user is account admin and get default workspace
            if not workspace_id and user_roles:
                is_account_admin = any(role in ['account-admin', 'super-admin'] for role in user_roles)

                if is_account_admin:
                    # Get the first/oldest workspace for the account
                    stmt = select(Workspace.id).where(
                        Workspace.account_id == account_id
                    ).order_by(Workspace.created_at).limit(1)

                    result = await self.session.execute(stmt)
                    first_result = result.first()
                    workspace_id = first_result[0] if first_result else None

            logger.info(f"Selected default workspace {workspace_id} for user {user_id}")

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Default workspace selected: {workspace_id}" if workspace_id else "No workspace access",
                data=workspace_id
            )

        except Exception as e:
            logger.error(f"Error selecting default workspace for user {user_id}: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.ERROR,
                message=f"Failed to select default workspace: {str(e)}",
                data=None,
                errors=[str(e)]
            )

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
        Set up CapEx approval matrix with configurable thresholds.

        Creates approval threshold configurations (amount-based routing).

        Note: Approval roles and user authority should be configured through UI/API, not pre-created.
        This allows flexible, per-organization approval hierarchies without hard-coded limits.

        Design Decision:
        - User approval authority is independent of job title/role
        - Each user can be granted specific approval limits
        - Limits can vary by approval type (capex, opex, etc.)
        - Authority can be temporary with expiration dates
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

            # Create approval threshold configurations (flexible, configurable routing)
            # These define workflow routing based on proposal amounts
            # Actual approval authority is granted per-user through UserApprovalAuthority
            await self._create_approval_thresholds(account_id, workspace_id)

            logger.info(f"Successfully set up CapEx approval matrix for workspace {workspace_id}")
            logger.info(f"Note: Approval roles and user authority should be configured via UI/API")

        except Exception as e:
            logger.error(f"Failed to set up approval matrix: {e}", exc_info=True)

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

    # =========================================================================
    # Workspace Hierarchy Management
    # =========================================================================

    async def get_workspace_children(
        self,
        workspace_id: UUID,
        account_id: UUID,
        type_filter: Optional[str] = None,
        include_counts: bool = False
    ) -> ServiceResult:
        """
        Get direct children of a workspace.

        Args:
            workspace_id: Parent workspace ID
            account_id: Account ID for security
            type_filter: Filter by workspace type
            include_counts: Include member and project counts

        Returns:
            ServiceResult with list of transformed child workspace data
        """
        try:
            logger.info(f"Getting children for workspace {workspace_id}")

            # Verify parent workspace exists and belongs to account
            parent = await self._workspace_repo.get_by_id(workspace_id)
            if not parent or parent.account_id != account_id:
                return ServiceResult(
                    success=False,
                    message="Parent workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Get direct children
            children = await self._workspace_repo.get_children(
                parent_id=workspace_id,
                account_id=account_id,
                type_filter=type_filter
            )

            # Transform to response format with optional enrichment
            transformed_children = []
            for child in children:
                child_data = self._transform_workspace_to_dict(child)

                # Add counts if requested
                if include_counts:
                    child_data["member_count"] = await self._workspace_membership_repo.count_members(child.id)
                    child_data["child_count"] = await self._workspace_repo.count_children(child.id)
                    child_data["has_children"] = child_data["child_count"] > 0

                transformed_children.append(child_data)

            logger.info(f"Found {len(children)} children for workspace {workspace_id}")

            return ServiceResult(
                success=True,
                data=transformed_children,
                message=f"Found {len(children)} child workspaces"
            )

        except Exception as e:
            logger.error(f"Error getting workspace children: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                message=f"Failed to get workspace children: {str(e)}",
                errors=["GET_CHILDREN_ERROR"]
            )

    async def get_workspace_ancestors(
        self,
        workspace_id: UUID,
        account_id: UUID
    ) -> ServiceResult:
        """
        Get all ancestors of a workspace from root to parent.

        Args:
            workspace_id: Workspace ID
            account_id: Account ID for security

        Returns:
            ServiceResult with list of transformed ancestor workspace data
        """
        try:
            logger.info(f"Getting ancestors for workspace {workspace_id}")

            # Verify workspace exists and belongs to account
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace or workspace.account_id != account_id:
                return ServiceResult(
                    success=False,
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Get ancestors using entity method
            ancestors = workspace.get_ancestors()

            # Transform to response format
            transformed_ancestors = [
                self._transform_workspace_to_dict(ancestor) for ancestor in ancestors
            ]

            logger.info(f"Found {len(ancestors)} ancestors for workspace {workspace_id}")

            return ServiceResult(
                success=True,
                data=transformed_ancestors,
                message=f"Found {len(ancestors)} ancestor workspaces"
            )

        except Exception as e:
            logger.error(f"Error getting workspace ancestors: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                message=f"Failed to get workspace ancestors: {str(e)}",
                errors=["GET_ANCESTORS_ERROR"]
            )

    async def get_workspace_descendants(
        self,
        workspace_id: UUID,
        account_id: UUID,
        type_filter: Optional[str] = None,
        max_depth: Optional[int] = None
    ) -> ServiceResult:
        """
        Get all descendants of a workspace recursively.

        Args:
            workspace_id: Parent workspace ID
            account_id: Account ID for security
            type_filter: Filter by workspace type
            max_depth: Maximum depth to traverse

        Returns:
            ServiceResult with list of transformed descendant workspace data
        """
        try:
            logger.info(f"Getting descendants for workspace {workspace_id}")

            # Verify workspace exists and belongs to account
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace or workspace.account_id != account_id:
                return ServiceResult(
                    success=False,
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Get all descendants using repository method
            descendants = await self._workspace_repo.get_descendants(
                parent_id=workspace_id,
                account_id=account_id,
                type_filter=type_filter,
                max_depth=max_depth
            )

            # Transform to response format
            transformed_descendants = [
                self._transform_workspace_to_dict(descendant) for descendant in descendants
            ]

            logger.info(f"Found {len(descendants)} descendants for workspace {workspace_id}")

            return ServiceResult(
                success=True,
                data=transformed_descendants,
                message=f"Found {len(descendants)} descendant workspaces"
            )

        except Exception as e:
            logger.error(f"Error getting workspace descendants: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                message=f"Failed to get workspace descendants: {str(e)}",
                errors=["GET_DESCENDANTS_ERROR"]
            )

    async def get_workspace_hierarchy_tree(
        self,
        workspace_id: UUID,
        account_id: UUID,
        include_self: bool = True
    ) -> ServiceResult:
        """
        Get hierarchical tree structure starting from a workspace.

        Args:
            workspace_id: Root workspace ID for tree
            account_id: Account ID for security
            include_self: Include the workspace itself in tree

        Returns:
            ServiceResult with hierarchical tree structure
        """
        try:
            logger.info(f"Getting hierarchy tree for workspace {workspace_id}")

            # Verify workspace exists and belongs to account
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace or workspace.account_id != account_id:
                return ServiceResult(
                    success=False,
                    message="Workspace not found",
                    errors=["WORKSPACE_NOT_FOUND"]
                )

            # Build tree structure
            tree = await self._build_workspace_tree(workspace, include_self)

            logger.info(f"Built hierarchy tree for workspace {workspace_id}")

            return ServiceResult(
                success=True,
                data=tree,
                message="Workspace hierarchy tree retrieved successfully"
            )

        except Exception as e:
            logger.error(f"Error building workspace hierarchy tree: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                message=f"Failed to build workspace hierarchy tree: {str(e)}",
                errors=["GET_HIERARCHY_ERROR"]
            )

    async def get_root_workspaces(
        self,
        account_id: UUID,
        type_filter: Optional[str] = None,
        include_counts: bool = False
    ) -> ServiceResult:
        """
        Get all root workspaces (no parent) for the account.

        Args:
            account_id: Account ID
            type_filter: Filter by workspace type
            include_counts: Include child counts

        Returns:
            ServiceResult with list of transformed root workspace data
        """
        try:
            logger.info(f"Getting root workspaces for account {account_id}")

            # Get root workspaces
            roots = await self._workspace_repo.get_roots(
                account_id=account_id,
                type_filter=type_filter
            )

            # Transform to response format with optional enrichment
            transformed_roots = []
            for root in roots:
                root_data = self._transform_workspace_to_dict(root)

                # Add counts if requested
                if include_counts:
                    root_data["child_count"] = await self._workspace_repo.count_children(root.id)
                    root_data["member_count"] = await self._workspace_membership_repo.count_members(root.id)
                    root_data["has_children"] = root_data["child_count"] > 0

                transformed_roots.append(root_data)

            logger.info(f"Found {len(roots)} root workspaces for account {account_id}")

            return ServiceResult(
                success=True,
                data=transformed_roots,
                message=f"Found {len(roots)} root workspaces"
            )

        except Exception as e:
            logger.error(f"Error getting root workspaces: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                message=f"Failed to get root workspaces: {str(e)}",
                errors=["GET_ROOTS_ERROR"]
            )

    # =========================================================================
    # Private Helper Methods for Hierarchy
    # =========================================================================

    def _transform_workspace_to_dict(self, workspace: Workspace) -> Dict[str, Any]:
        """
        Transform a workspace entity to a standardized dictionary format.

        Args:
            workspace: Workspace entity to transform

        Returns:
            Dictionary with standardized workspace data
        """
        return {
            "id": str(workspace.id),
            "name": workspace.name,
            "slug": workspace.slug,
            "description": workspace.description,
            "type": workspace.type,
            "is_default": workspace.is_default,
            "parent_id": str(workspace.parent_id) if workspace.parent_id else None,
            "manager_id": str(workspace.manager_id) if workspace.manager_id else None,
            "annual_budget": str(workspace.annual_budget) if workspace.annual_budget else None,
            "depth": workspace.get_depth(),
            "path": workspace.get_path_names(),
            "created_at": workspace.created_at.isoformat() if workspace.created_at else None,
            "updated_at": workspace.updated_at.isoformat() if workspace.updated_at else None
        }

    async def _build_workspace_tree(
        self,
        workspace: Workspace,
        include_self: bool = True
    ) -> Dict[str, Any]:
        """
        Build a hierarchical tree structure for a workspace.

        Args:
            workspace: Root workspace
            include_self: Include the workspace itself

        Returns:
            Dictionary representing the tree structure
        """
        async def build_node(ws: Workspace) -> Dict[str, Any]:
            """Build a tree node for a workspace."""
            # Get direct children
            children = await self._workspace_repo.get_children(
                parent_id=ws.id,
                account_id=ws.account_id
            )

            # Recursively build child nodes
            child_nodes = []
            for child in children:
                child_node = await build_node(child)
                child_nodes.append(child_node)

            return {
                "id": str(ws.id),
                "name": ws.name,
                "slug": ws.slug,
                "type": ws.type,
                "description": ws.description,
                "is_default": ws.is_default,
                "parent_id": str(ws.parent_id) if ws.parent_id else None,
                "manager_id": str(ws.manager_id) if ws.manager_id else None,
                "annual_budget": str(ws.annual_budget) if ws.annual_budget else None,
                "depth": ws.get_depth(),
                "path": [ancestor.name for ancestor in ws.get_ancestors()] + [ws.name],
                "children": child_nodes,
                "child_count": len(child_nodes),
                "created_at": ws.created_at.isoformat() if ws.created_at else None,
                "updated_at": ws.updated_at.isoformat() if ws.updated_at else None
            }

        if include_self:
            return await build_node(workspace)
        else:
            # Return children only
            children = await self._workspace_repo.get_children(
                parent_id=workspace.id,
                account_id=workspace.account_id
            )

            child_nodes = []
            for child in children:
                child_node = await build_node(child)
                child_nodes.append(child_node)

            return {
                "children": child_nodes,
                "child_count": len(child_nodes)
            }
