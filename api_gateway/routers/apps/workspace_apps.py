"""
Workspace Apps Router - ChatGPT-style workspace-scoped apps
"""

from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.apps.workspace_app_service import WorkspaceAppService
from core_platform.services.apps.highlevel_provisioning_service import HighLevelProvisioningService
from core_platform.services.apps.google_provisioning_service import GoogleProvisioningService
from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
from api_gateway.contracts.v1.apps.workspace_apps import (
    ListWorkspaceAppsResponse,
    WorkspaceAppItem,
    EnableAppRequest,
    EnableAppResponse,
    DisableAppResponse,
    HighLevelStatusResponse,
    HighLevelDeeplinksResponse,
    HighLevelDeeplinkItem,
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/me/apps",
    tags=["Workspace Apps"],
)


@router.get("", response_model=ListWorkspaceAppsResponse)
async def list_workspace_apps(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("workspace.read")),  # Member/Admin/Owner
) -> ListWorkspaceAppsResponse:
    """
    List workspace apps (ChatGPT-style: uses current user's workspace).
    """
    if not current_user.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace is required. User must belong to a workspace."
        )

    workspace_app_service = WorkspaceAppService(session)
    apps = await workspace_app_service.list_by_workspace(current_user.workspace_id)

    app_items = [
        WorkspaceAppItem(
            id=str(app.id),
            app_slug=app.app_slug,
            status=app.status,
            config=app.config or {},
        )
        for app in apps
    ]

    return ListWorkspaceAppsResponse(
        apps=app_items,
        # POC: Only show HighLevel for testing. Google apps (gmail, google-calendar, google-drive) are hidden.
        available_apps=["highlevel"],  # TODO: Add back ["gmail", "google-calendar", "google-drive"] after POC
    )


@router.post("/{app_slug}/enable", response_model=EnableAppResponse)
async def enable_app(
    app_slug: str,
    request: EnableAppRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("workspace.update")),  # Admin/Owner only
) -> EnableAppResponse:
    """
    Enable an app for the workspace (Owner/Admin only).
    """
    if not current_user.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace is required. User must belong to a workspace."
        )

    request = request or EnableAppRequest()

    # Route to app-specific provisioning service
    if app_slug == "highlevel":
        provisioning_service = HighLevelProvisioningService(session)
        result = await provisioning_service.provision_and_enable(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            user_id=current_user.id,
            api_token=request.api_token,
        )

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message or "Failed to enable app",
            )

        workspace_app_data = result.data["workspace_app"]
        app_item = WorkspaceAppItem(
            id=workspace_app_data["id"],
            app_slug=workspace_app_data["app_slug"],
            status=workspace_app_data["status"],
            config=workspace_app_data["config"],
        )

        return EnableAppResponse(
            app=app_item,
            message=result.message or "App enabled successfully",
        )
    elif app_slug in ["gmail", "google-calendar", "google-drive"]:
        # Google apps use OAuth - just enable the workspace app
        # Actual OAuth connection happens separately
        provisioning_service = GoogleProvisioningService(session)
        result = await provisioning_service.provision_and_enable(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            user_id=current_user.id,
            app_slug=app_slug,
        )

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message or "Failed to enable app",
            )

        workspace_app_data = result.data["workspace_app"]
        app_item = WorkspaceAppItem(
            id=workspace_app_data["id"],
            app_slug=workspace_app_data["app_slug"],
            status=workspace_app_data["status"],
            config=workspace_app_data["config"],
        )

        return EnableAppResponse(
            app=app_item,
            message=result.message or "App enabled successfully",
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown app: {app_slug}",
        )


@router.post("/{app_slug}/disable", response_model=DisableAppResponse)
async def disable_app(
    app_slug: str,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("workspace.update")),  # Admin/Owner only
) -> DisableAppResponse:
    """
    Disable an app for the workspace (Owner/Admin only).
    """
    if not current_user.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace is required. User must belong to a workspace."
        )

    # Route to app-specific provisioning service
    if app_slug == "highlevel":
        provisioning_service = HighLevelProvisioningService(session)
        result = await provisioning_service.disable(
            workspace_id=current_user.workspace_id,
            user_id=current_user.id,
        )

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message or "Failed to disable app",
            )

        return DisableAppResponse(message=result.message or "App disabled successfully")
    elif app_slug in ["gmail", "google-calendar", "google-drive"]:
        provisioning_service = GoogleProvisioningService(session)
        result = await provisioning_service.disable(
            workspace_id=current_user.workspace_id,
            app_slug=app_slug,
            user_id=current_user.id,
        )

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message or "Failed to disable app",
            )

        return DisableAppResponse(message=result.message or "App disabled successfully")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown app: {app_slug}",
        )


@router.get("/highlevel/status", response_model=HighLevelStatusResponse)
async def get_highlevel_status(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("workspace.read")),  # Member/Admin/Owner
) -> HighLevelStatusResponse:
    """
    Get HighLevel app status (Member/Admin/Owner).
    """
    if not current_user.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace is required. User must belong to a workspace."
        )

    workspace_app_service = WorkspaceAppService(session)
    workspace_app = await workspace_app_service.get_by_workspace_and_app(
        current_user.workspace_id, "highlevel"
    )

    if not workspace_app:
        return HighLevelStatusResponse(
            enabled=False,
            status="disabled",
        )

    config = workspace_app.config or {}

    return HighLevelStatusResponse(
        enabled=workspace_app.is_enabled(),
        status=workspace_app.status,
        location_id=config.get("location_id"),
        api_base=config.get("api_base"),
        mode=config.get("mode"),
    )


@router.get("/highlevel/deeplinks", response_model=HighLevelDeeplinksResponse)
async def get_highlevel_deeplinks(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("workspace.read")),  # Member/Admin/Owner
) -> HighLevelDeeplinksResponse:
    """
    Get HighLevel deeplinks (Member/Admin/Owner).
    """
    if not current_user.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace is required. User must belong to a workspace."
        )

    workspace_app_service = WorkspaceAppService(session)
    workspace_app = await workspace_app_service.get_by_workspace_and_app(
        current_user.workspace_id, "highlevel"
    )

    if not workspace_app or not workspace_app.is_enabled():
        return HighLevelDeeplinksResponse(deeplinks=[])

    config = workspace_app.config or {}
    location_id = config.get("location_id")
    api_base = config.get("api_base", "https://services.leadconnectorhq.com")

    deeplinks = []

    if location_id:
        # Generate deeplinks based on location_id
        deeplinks = [
            HighLevelDeeplinkItem(
                name="Contacts",
                url=f"{api_base.replace('/api', '')}/locations/{location_id}/contacts",
                description="View contacts in HighLevel",
            ),
            HighLevelDeeplinkItem(
                name="Appointments",
                url=f"{api_base.replace('/api', '')}/locations/{location_id}/calendar",
                description="View appointments in HighLevel",
            ),
            HighLevelDeeplinkItem(
                name="Opportunities",
                url=f"{api_base.replace('/api', '')}/locations/{location_id}/opportunities",
                description="View opportunities in HighLevel",
            ),
            HighLevelDeeplinkItem(
                name="Settings",
                url=f"{api_base.replace('/api', '')}/locations/{location_id}/settings",
                description="Manage HighLevel location settings",
            ),
        ]

    return HighLevelDeeplinksResponse(deeplinks=deeplinks)

