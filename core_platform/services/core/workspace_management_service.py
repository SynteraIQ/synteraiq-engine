"""
Workspace Management Service

Handles workspace selection, switching, and user preferences for multi-workspace scenarios.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.entities.core.user import User
from core_platform.utils.logging import get_logger
from core_platform.exceptions.business import ValidationException, ResourceNotFoundException

logger = get_logger(__name__)


class WorkspaceManagementService(BaseService):
    """
    Service for managing user workspace context and preferences.

    Responsibilities:
    - Determine default workspace for users
    - Handle workspace switching
    - Manage workspace preferences
    - Validate workspace access
    """

    def __init__(self, session: AsyncSession):
        """Initialize workspace management service."""
        super().__init__(session)

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkspaceManagementService"

    async def get_user_workspaces(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get all workspaces a user has access to.

        Args:
            user_id: User ID
            account_id: Optional account filter

        Returns:
            ServiceResult with list of accessible workspaces
        """
        try:
            # Query user's workspace memberships
            stmt = (
                select(WorkspaceMembership)
                .options(selectinload(WorkspaceMembership.workspace))
                .where(
                    WorkspaceMembership.user_id == user_id,
                    WorkspaceMembership.status == 'active'
                )
            )

            result = await self.session.execute(stmt)
            memberships = result.scalars().all()

            # Filter by account if specified
            workspaces = []
            for membership in memberships:
                workspace = membership.workspace
                if workspace and (not account_id or workspace.account_id == account_id):
                    if not workspace.deleted_at:  # Skip soft-deleted workspaces
                        workspaces.append({
                            "id": str(workspace.id),
                            "name": workspace.name,
                            "slug": workspace.slug,
                            "description": workspace.description,
                            "is_default": workspace.settings.get("is_default", False) if workspace.settings else False,
                            "enabled_modules": workspace.settings.get("enabled_modules", []) if workspace.settings else [],
                            "joined_at": membership.joined_at.isoformat() if membership.joined_at else None
                        })

            # Sort workspaces: default first, then alphabetically
            workspaces.sort(key=lambda w: (not w["is_default"], w["name"]))

            return ServiceResult.success_result(
                message=f"Retrieved {len(workspaces)} workspaces for user",
                data={
                    "workspaces": workspaces,
                    "total": len(workspaces)
                }
            )

        except Exception as e:
            logger.error(f"Error getting user workspaces: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve user workspaces",
                error_code="WORKSPACE_RETRIEVAL_ERROR"
            )

    async def select_default_workspace(
        self,
        user_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[UUID]]:
        """
        Select the appropriate default workspace for a user.

        Selection priority:
        1. User's stored default_workspace_id (if still valid)
        2. User's last_workspace_id (if still valid)
        3. Account's default workspace (if user is member)
        4. First workspace alphabetically
        5. None (user needs workspace assignment)

        Args:
            user_id: User ID
            account_id: Account ID

        Returns:
            ServiceResult with selected workspace ID or None
        """
        try:
            # Get user preferences
            user_stmt = select(User).where(User.id == user_id)
            user_result = await self.session.execute(user_stmt)
            user = user_result.scalar_one_or_none()

            if not user:
                return ServiceResult.error_result(
                    message="User not found",
                    error_code="USER_NOT_FOUND"
                )

            user_settings = user.settings or {}
            default_workspace_id = user_settings.get("default_workspace_id")
            last_workspace_id = user_settings.get("last_workspace_id")

            # Get user's accessible workspaces
            workspaces_result = await self.get_user_workspaces(user_id, account_id)
            if not workspaces_result.success:
                return workspaces_result

            workspaces = workspaces_result.data["workspaces"]
            workspace_ids = {UUID(w["id"]) for w in workspaces}

            # Priority 1: User's default workspace (if still accessible)
            if default_workspace_id and UUID(default_workspace_id) in workspace_ids:
                logger.info(f"Selected user's default workspace: {default_workspace_id}")
                return ServiceResult.success_result(
                    message="Selected user's default workspace",
                    data=UUID(default_workspace_id)
                )

            # Priority 2: User's last workspace (if still accessible)
            if last_workspace_id and UUID(last_workspace_id) in workspace_ids:
                logger.info(f"Selected user's last workspace: {last_workspace_id}")
                return ServiceResult.success_result(
                    message="Selected user's last workspace",
                    data=UUID(last_workspace_id)
                )

            # Priority 3: Account's default workspace
            default_workspaces = [w for w in workspaces if w.get("is_default")]
            if default_workspaces:
                workspace_id = UUID(default_workspaces[0]["id"])
                logger.info(f"Selected account's default workspace: {workspace_id}")
                return ServiceResult.success_result(
                    message="Selected account's default workspace",
                    data=workspace_id
                )

            # Priority 4: First workspace alphabetically
            if workspaces:
                workspace_id = UUID(workspaces[0]["id"])
                logger.info(f"Selected first available workspace: {workspace_id}")
                return ServiceResult.success_result(
                    message="Selected first available workspace",
                    data=workspace_id
                )

            # Priority 5: No workspace available
            logger.warning(f"User {user_id} has no accessible workspaces")
            return ServiceResult.success_result(
                message="User has no accessible workspaces",
                data=None
            )

        except Exception as e:
            logger.error(f"Error selecting default workspace: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to select default workspace",
                error_code="WORKSPACE_SELECTION_ERROR"
            )

    async def switch_workspace(
        self,
        user_id: UUID,
        workspace_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Switch user's current workspace context.

        Args:
            user_id: User ID
            workspace_id: Target workspace ID

        Returns:
            ServiceResult with new workspace context
        """
        try:
            # Verify user has access to the workspace
            membership_stmt = select(WorkspaceMembership).where(
                WorkspaceMembership.user_id == user_id,
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == 'active'
            )
            membership_result = await self.session.execute(membership_stmt)
            membership = membership_result.scalar_one_or_none()

            if not membership:
                return ServiceResult.error_result(
                    message="User does not have access to this workspace",
                    error_code="WORKSPACE_ACCESS_DENIED"
                )

            # Get workspace details
            workspace_stmt = select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.deleted_at.is_(None)
            )
            workspace_result = await self.session.execute(workspace_stmt)
            workspace = workspace_result.scalar_one_or_none()

            if not workspace:
                return ServiceResult.error_result(
                    message="Workspace not found or deleted",
                    error_code="WORKSPACE_NOT_FOUND"
                )

            # Update user's last workspace preference
            await self.update_user_workspace_preference(
                user_id,
                "last_workspace_id",
                str(workspace_id)
            )

            return ServiceResult.success_result(
                message="Successfully switched workspace",
                data={
                    "workspace_id": str(workspace_id),
                    "workspace_name": workspace.name,
                    "workspace_slug": workspace.slug,
                    "enabled_modules": workspace.settings.get("iq_modules", []) if workspace.settings else []
                }
            )

        except Exception as e:
            logger.error(f"Error switching workspace: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to switch workspace",
                error_code="WORKSPACE_SWITCH_ERROR"
            )

    async def set_default_workspace(
        self,
        user_id: UUID,
        workspace_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Set user's default workspace preference.

        Args:
            user_id: User ID
            workspace_id: Workspace to set as default

        Returns:
            ServiceResult with updated preference
        """
        try:
            # Verify user has access to the workspace
            membership_stmt = select(WorkspaceMembership).where(
                WorkspaceMembership.user_id == user_id,
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == 'active'
            )
            membership_result = await self.session.execute(membership_stmt)
            membership = membership_result.scalar_one_or_none()

            if not membership:
                return ServiceResult.error_result(
                    message="User does not have access to this workspace",
                    error_code="WORKSPACE_ACCESS_DENIED"
                )

            # Update user's default workspace preference
            await self.update_user_workspace_preference(
                user_id,
                "default_workspace_id",
                str(workspace_id)
            )

            return ServiceResult.success_result(
                message="Successfully set default workspace",
                data={
                    "default_workspace_id": str(workspace_id)
                }
            )

        except Exception as e:
            logger.error(f"Error setting default workspace: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to set default workspace",
                error_code="DEFAULT_WORKSPACE_ERROR"
            )

    async def validate_workspace_module_access(
        self,
        workspace_id: UUID,
        module_id: str
    ) -> ServiceResult[bool]:
        """
        Validate that a module is enabled in a workspace.

        Args:
            workspace_id: Workspace ID
            module_id: Module identifier

        Returns:
            ServiceResult with boolean indicating if module is enabled
        """
        try:
            # Get workspace
            workspace_stmt = select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.deleted_at.is_(None)
            )
            workspace_result = await self.session.execute(workspace_stmt)
            workspace = workspace_result.scalar_one_or_none()

            if not workspace:
                return ServiceResult.error_result(
                    message="Workspace not found",
                    error_code="WORKSPACE_NOT_FOUND"
                )

            # Check if module is enabled
            enabled_modules = workspace.settings.get("iq_modules", []) if workspace.settings else []
            is_enabled = module_id in enabled_modules

            return ServiceResult.success_result(
                message=f"Module {module_id} {'is' if is_enabled else 'is not'} enabled in workspace",
                data=is_enabled
            )

        except Exception as e:
            logger.error(f"Error validating module access: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to validate module access",
                error_code="MODULE_VALIDATION_ERROR"
            )

    # Helper methods

    async def update_user_workspace_preference(
        self,
        user_id: UUID,
        preference_key: str,
        preference_value: Any
    ) -> None:
        """
        Update a user's workspace preference in settings.

        Args:
            user_id: User ID
            preference_key: Setting key to update
            preference_value: New value
        """
        try:
            # Get user
            user_stmt = select(User).where(User.id == user_id)
            user_result = await self.session.execute(user_stmt)
            user = user_result.scalar_one_or_none()

            if user:
                # Update settings
                settings = user.settings or {}
                settings[preference_key] = preference_value
                user.settings = settings
                user.updated_at = datetime.utcnow()

                await self.session.commit()
                logger.info(f"Updated user {user_id} preference: {preference_key} = {preference_value}")

        except Exception as e:
            logger.error(f"Error updating user preference: {e}", exc_info=True)
            await self.session.rollback()