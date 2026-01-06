"""
WorkspaceApp Service - Manage workspace-scoped apps (ChatGPT-style)
"""

from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.workspace_app import WorkspaceApp
from core_platform.repositories.integrations.workspace_app import WorkspaceAppRepository
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkspaceAppService(BaseService):
    """Service for managing workspace-scoped apps"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._workspace_app_repo = None

    def get_service_name(self) -> str:
        return "WorkspaceAppService"

    async def _get_workspace_app_repo(self) -> WorkspaceAppRepository:
        if not self._workspace_app_repo:
            self._workspace_app_repo = WorkspaceAppRepository(self.session)
        return self._workspace_app_repo

    async def get_by_workspace_and_app(
        self,
        workspace_id: UUID,
        app_slug: str
    ) -> Optional[WorkspaceApp]:
        """Get workspace app by workspace and app slug"""
        repo = await self._get_workspace_app_repo()
        return await repo.get_by_workspace_and_app(workspace_id, app_slug)

    async def list_by_workspace(
        self,
        workspace_id: UUID,
        status: Optional[str] = None
    ) -> List[WorkspaceApp]:
        """List apps for a workspace"""
        repo = await self._get_workspace_app_repo()
        return await repo.get_by_workspace(workspace_id, status)

    async def enable_app(
        self,
        account_id: UUID,
        workspace_id: UUID,
        app_slug: str,
        config: Optional[Dict[str, Any]] = None,
        created_by: Optional[UUID] = None
    ) -> ServiceResult[WorkspaceApp]:
        """Enable an app for a workspace"""
        try:
            repo = await self._get_workspace_app_repo()

            # Check if already exists
            existing = await repo.get_by_workspace_and_app(workspace_id, app_slug)
            if existing:
                # Update to enabled
                existing.status = "enabled"
                if config:
                    existing.config = {**(existing.config or {}), **config}
                existing.updated_by = created_by
                await self.session.flush()
                await self.session.refresh(existing)
                logger.info(f"App {app_slug} enabled for workspace {workspace_id}")
                return ServiceResult.success_result(
                    message="App enabled successfully",
                    data=existing
                )

            # Create new
            workspace_app = await repo.create(
                account_id=account_id,
                workspace_id=workspace_id,
                app_slug=app_slug,
                status="enabled",
                config=config or {},
                created_by=created_by
            )
            logger.info(f"App {app_slug} enabled for workspace {workspace_id}")
            return ServiceResult.success_result(
                message="App enabled successfully",
                data=workspace_app
            )
        except Exception as e:
            logger.error(f"Error enabling app {app_slug}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to enable app: {str(e)}",
                errors=["ENABLE_ERROR"]
            )

    async def disable_app(
        self,
        workspace_id: UUID,
        app_slug: str,
        updated_by: Optional[UUID] = None
    ) -> ServiceResult[WorkspaceApp]:
        """Disable an app for a workspace"""
        try:
            repo = await self._get_workspace_app_repo()
            workspace_app = await repo.get_by_workspace_and_app(workspace_id, app_slug)

            if not workspace_app:
                return ServiceResult.error_result(
                    message="App not found",
                    errors=["NOT_FOUND"]
                )

            workspace_app.status = "disabled"
            workspace_app.updated_by = updated_by
            await self.session.flush()
            await self.session.refresh(workspace_app)

            logger.info(f"App {app_slug} disabled for workspace {workspace_id}")
            return ServiceResult.success_result(
                message="App disabled successfully",
                data=workspace_app
            )
        except Exception as e:
            logger.error(f"Error disabling app {app_slug}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to disable app: {str(e)}",
                errors=["DISABLE_ERROR"]
            )

    async def set_app_status(
        self,
        workspace_id: UUID,
        app_slug: str,
        status: str,
        config: Optional[Dict[str, Any]] = None,
        updated_by: Optional[UUID] = None
    ) -> ServiceResult[WorkspaceApp]:
        """Set app status (enabled, disabled, error)"""
        try:
            repo = await self._get_workspace_app_repo()
            workspace_app = await repo.get_by_workspace_and_app(workspace_id, app_slug)

            if not workspace_app:
                return ServiceResult.error_result(
                    message="App not found",
                    errors=["NOT_FOUND"]
                )

            workspace_app.status = status
            if config:
                workspace_app.config = {**(workspace_app.config or {}), **config}
            workspace_app.updated_by = updated_by
            await self.session.flush()
            await self.session.refresh(workspace_app)

            logger.info(f"App {app_slug} status set to {status} for workspace {workspace_id}")
            return ServiceResult.success_result(
                message=f"App status updated to {status}",
                data=workspace_app
            )
        except Exception as e:
            logger.error(f"Error setting app status: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to set app status: {str(e)}",
                errors=["UPDATE_ERROR"]
            )

