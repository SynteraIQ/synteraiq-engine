"""
Google Provisioning Service - OAuth-based provisioning for Google workspace apps
(Gmail, Google Calendar, Google Drive)
"""

from typing import Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.services.apps.workspace_app_service import WorkspaceAppService
from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleProvisioningService(BaseService):
    """Service for provisioning Google workspace apps (Gmail, Calendar, Drive)"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._workspace_app_service = None
        self._integration_manager = None

    def get_service_name(self) -> str:
        return "GoogleProvisioningService"

    async def _get_workspace_app_service(self) -> WorkspaceAppService:
        if not self._workspace_app_service:
            self._workspace_app_service = WorkspaceAppService(self.session)
        return self._workspace_app_service

    async def _get_integration_manager(self) -> IntegrationManager:
        if not self._integration_manager:
            self._integration_manager = IntegrationManager(self.session)
        return self._integration_manager

    async def provision_and_enable(
        self,
        account_id: UUID,
        workspace_id: UUID,
        user_id: UUID,
        app_slug: str,  # "gmail", "google-calendar", or "google-drive"
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Enable a Google app for the workspace.

        For OAuth-based apps, we just ensure the provider exists and create the workspace app.
        Actual OAuth connection happens separately when users connect their Google account.

        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            user_id: User ID (admin enabling the app)
            app_slug: App slug (gmail, google-calendar, google-drive)

        Returns:
            ServiceResult with workspace_app data
        """
        try:
            workspace_app_service = await self._get_workspace_app_service()
            integration_manager = await self._get_integration_manager()

            # Validate app_slug
            valid_apps = ["gmail", "google-calendar", "google-drive"]
            if app_slug not in valid_apps:
                return ServiceResult.error_result(
                    message=f"Invalid Google app: {app_slug}. Valid apps: {', '.join(valid_apps)}",
                    errors=["INVALID_APP"]
                )

            # Ensure Google provider exists
            from core_platform.services.connect_iq.core.provider_utils import ensure_google_provider_exists
            provider = await ensure_google_provider_exists(self.session)
            logger.info(f"Google provider ready (ID: {provider.id})")

            # Check if workspace app already exists
            existing_app = await workspace_app_service.get_by_workspace_and_app(
                workspace_id, app_slug
            )

            if existing_app and existing_app.status == "enabled":
                return ServiceResult.error_result(
                    message=f"{app_slug} is already enabled for this workspace",
                    errors=["ALREADY_ENABLED"]
                )

            # Enable the workspace app
            # For OAuth apps, no config needed initially - connection happens via OAuth flow
            enable_result = await workspace_app_service.enable_app(
                account_id=account_id,
                workspace_id=workspace_id,
                app_slug=app_slug,
                config={},  # Empty config - will be populated when user connects via OAuth
                created_by=user_id
            )

            if not enable_result.success:
                return enable_result

            workspace_app = enable_result.data

            logger.info(
                f"✅ Google app {app_slug} enabled for workspace {workspace_id}. "
                f"Users can now connect their Google account via OAuth."
            )

            return ServiceResult.success_result(
                message=f"{app_slug} enabled successfully. Connect your Google account to start using it.",
                data={
                    "workspace_app": {
                        "id": str(workspace_app.id),
                        "app_slug": workspace_app.app_slug,
                        "status": workspace_app.status,
                        "config": workspace_app.config or {},
                    }
                }
            )

        except Exception as e:
            logger.error(f"Error enabling Google app {app_slug}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to enable {app_slug}: {str(e)}",
                errors=["ENABLE_ERROR"]
            )

    async def disable(
        self,
        workspace_id: UUID,
        app_slug: str,
        user_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Disable a Google app for the workspace.

        Args:
            workspace_id: Workspace ID
            app_slug: App slug (gmail, google-calendar, google-drive)
            user_id: User ID (admin disabling the app)

        Returns:
            ServiceResult
        """
        try:
            workspace_app_service = await self._get_workspace_app_service()

            # Disable the workspace app
            disable_result = await workspace_app_service.disable_app(
                workspace_id=workspace_id,
                app_slug=app_slug,
                updated_by=user_id
            )

            if not disable_result.success:
                return disable_result

            logger.info(f"✅ Google app {app_slug} disabled for workspace {workspace_id}")

            return ServiceResult.success_result(
                message=f"{app_slug} disabled successfully"
            )

        except Exception as e:
            logger.error(f"Error disabling Google app {app_slug}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to disable {app_slug}: {str(e)}",
                errors=["DISABLE_ERROR"]
            )

