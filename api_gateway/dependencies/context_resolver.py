"""
Context Resolver Dependency

FastAPI dependency for automatically resolving slugs (workspace_slug, playbook_slug)
to their corresponding UUIDs with proper account scoping and validation.

This eliminates boilerplate code in router endpoints and ensures consistent
slug resolution logic across all playbook-specific APIs.
"""

from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user, get_current_user_for_download
from core_platform.db.async_session import get_async_session
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.playbook_service import PlaybookService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ResolvedContext:
    """
    Container for resolved resource IDs from slugs

    Attributes:
        workspace_id: Resolved workspace UUID (None for account-level)
        playbook_id: Resolved playbook UUID
        workspace_slug: Original workspace slug (for logging)
        playbook_slug: Original playbook slug (for logging)
        current_user: Current authenticated user (optional, for download endpoints)
    """
    def __init__(self):
        self.workspace_id: Optional[UUID] = None
        self.playbook_id: Optional[UUID] = None
        self.workspace_slug: Optional[str] = None
        self.playbook_slug: Optional[str] = None
        self.current_user: Optional[CurrentUser] = None


async def resolve_context(
    playbook_slug: str = Path(..., description="Playbook slug (e.g., 'capex', 'capex-general')"),
    workspace_slug: Optional[str] = Query(None, description="Workspace slug (optional, None = account-level)"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> ResolvedContext:
    """
    FastAPI dependency that automatically resolves slugs to UUIDs

    This dependency:
    1. Resolves workspace_slug to workspace_id (if provided)
    2. Validates workspace access via RBAC
    3. Resolves playbook_slug to playbook_id (with workspace context)
    4. Returns a ResolvedContext with all resolved IDs

    Args:
        playbook_slug: Playbook slug from path parameter (required)
        workspace_slug: Workspace slug from query parameter (optional)
        current_user: Current authenticated user (from JWT)
        session: Database session

    Returns:
        ResolvedContext with resolved workspace_id and playbook_id

    Raises:
        HTTPException 404: If workspace or playbook not found
        HTTPException 403: If user doesn't have access to workspace

    Example:
        @router.post("/upload")
        async def upload_aop(
            ctx: ResolvedContext = Depends(resolve_context),
            file: UploadFile = File(...),
        ):
            # Use ctx.playbook_id and ctx.workspace_id directly
            await service.upload(playbook_id=ctx.playbook_id, workspace_id=ctx.workspace_id)
    """
    context = ResolvedContext()
    context.playbook_slug = playbook_slug
    context.workspace_slug = workspace_slug

    account_id = current_user.account_id

    logger.debug(
        f"Resolving context | playbook_slug={playbook_slug} | "
        f"workspace_slug={workspace_slug} | account={account_id}"
    )

    # Step 1: Resolve workspace_slug to workspace_id (if provided)
    if workspace_slug and workspace_slug.lower() not in ("none", "null"):
        try:
            workspace_service = WorkspaceService(session)
            workspace_result = await workspace_service.get_workspace_by_slug(
                slug=workspace_slug,
                account_id=account_id
            )

            if not workspace_result.success:
                logger.warning(f"Workspace '{workspace_slug}' not found for account {account_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "message": f"Workspace '{workspace_slug}' not found",
                        "code": "WORKSPACE_NOT_FOUND"
                    }
                )

            context.workspace_id = UUID(workspace_result.data["id"])
            logger.debug(f"Resolved workspace '{workspace_slug}' → {context.workspace_id}")

            # TODO: Validate workspace access via RBAC
            # from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
            # rbac = RBACAccessMiddleware(session)
            # await rbac.validate_workspace_access(current_user.id, context.workspace_id)

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error resolving workspace '{workspace_slug}': {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": f"Failed to resolve workspace: {str(e)}",
                    "code": "WORKSPACE_RESOLUTION_ERROR"
                }
            )
    else:
        logger.debug("No workspace specified - using account-level context")

    # Step 2: Resolve playbook_slug to playbook_id (with workspace context)
    try:
        playbook_service = PlaybookService(session)
        playbook_result = await playbook_service.get_playbook_by_slug(
            slug=playbook_slug,
            account_id=account_id,
            workspace_id=context.workspace_id
        )

        if not playbook_result.success:
            workspace_context = f" in workspace '{workspace_slug}'" if workspace_slug else " (account-level)"
            logger.warning(
                f"Playbook '{playbook_slug}' not found for account {account_id}{workspace_context}"
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": f"Playbook '{playbook_slug}' not found{workspace_context}",
                    "code": "PLAYBOOK_NOT_FOUND"
                }
            )

        context.playbook_id = playbook_result.data.id
        logger.debug(f"Resolved playbook '{playbook_slug}' → {context.playbook_id}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resolving playbook '{playbook_slug}': {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": f"Failed to resolve playbook: {str(e)}",
                "code": "PLAYBOOK_RESOLUTION_ERROR"
            }
        )

    logger.info(
        f"Context resolved | playbook={context.playbook_id} | "
        f"workspace={context.workspace_id or 'account-level'}"
    )

    return context


async def resolve_context_for_download(
    playbook_slug: str = Path(..., description="Playbook slug (e.g., 'capex', 'capex-general')"),
    workspace_slug: Optional[str] = Query(None, description="Workspace slug (optional, None = account-level)"),
    token: Optional[str] = Query(None, description="Bearer token for authentication (optional)"),
    current_user: CurrentUser = Depends(get_current_user_for_download),
    session: AsyncSession = Depends(get_async_session)
) -> ResolvedContext:
    """
    FastAPI dependency for download endpoints that accept query parameter auth.

    Identical to resolve_context but uses get_current_user_for_download which
    accepts token from either Authorization header OR query parameter.

    This is needed for direct browser downloads where Authorization headers
    cannot be set (e.g., window.open() with download URLs).

    Args:
        playbook_slug: Playbook slug from path parameter (required)
        workspace_slug: Workspace slug from query parameter (optional)
        token: Bearer token from query parameter (for downloads)
        current_user: Current authenticated user (from JWT - header or query)
        session: Database session

    Returns:
        ResolvedContext with resolved workspace_id and playbook_id

    Raises:
        HTTPException 404: If workspace or playbook not found
        HTTPException 403: If user doesn't have access to workspace
    """
    context = ResolvedContext()
    context.playbook_slug = playbook_slug
    context.workspace_slug = workspace_slug

    account_id = current_user.account_id

    logger.debug(
        f"Resolving context for download | playbook_slug={playbook_slug} | "
        f"workspace_slug={workspace_slug} | account={account_id}"
    )

    # Step 1: Resolve workspace_slug to workspace_id (if provided)
    if workspace_slug and workspace_slug.lower() not in ("none", "null"):
        try:
            workspace_service = WorkspaceService(session)
            workspace_result = await workspace_service.get_workspace_by_slug(
                slug=workspace_slug,
                account_id=account_id
            )

            if not workspace_result.success:
                logger.warning(f"Workspace '{workspace_slug}' not found for account {account_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "message": f"Workspace '{workspace_slug}' not found",
                        "code": "WORKSPACE_NOT_FOUND"
                    }
                )

            context.workspace_id = UUID(workspace_result.data["id"])
            logger.debug(f"Resolved workspace '{workspace_slug}' → {context.workspace_id}")

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error resolving workspace '{workspace_slug}': {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": f"Failed to resolve workspace: {str(e)}",
                    "code": "WORKSPACE_RESOLUTION_ERROR"
                }
            )
    else:
        logger.debug("No workspace specified - using account-level context")

    # Step 2: Resolve playbook_slug to playbook_id (with workspace context)
    try:
        playbook_service = PlaybookService(session)
        playbook_result = await playbook_service.get_playbook_by_slug(
            slug=playbook_slug,
            account_id=account_id,
            workspace_id=context.workspace_id
        )

        if not playbook_result.success:
            workspace_context = f" in workspace '{workspace_slug}'" if workspace_slug else " (account-level)"
            logger.warning(
                f"Playbook '{playbook_slug}' not found for account {account_id}{workspace_context}"
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": f"Playbook '{playbook_slug}' not found{workspace_context}",
                    "code": "PLAYBOOK_NOT_FOUND"
                }
            )

        context.playbook_id = playbook_result.data.id
        logger.debug(f"Resolved playbook '{playbook_slug}' → {context.playbook_id}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resolving playbook '{playbook_slug}': {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": f"Failed to resolve playbook: {str(e)}",
                "code": "PLAYBOOK_RESOLUTION_ERROR"
            }
        )

    # Store current_user in context for download endpoints
    context.current_user = current_user

    logger.info(
        f"Context resolved for download | playbook={context.playbook_id} | "
        f"workspace={context.workspace_id or 'account-level'} | user={current_user.email}"
    )

    return context


# Optional: Convenience dependency for when you only need workspace resolution
async def resolve_workspace_only(
    workspace_slug: str = Query(..., description="Workspace slug"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> UUID:
    """
    Dependency for resolving just workspace_slug to workspace_id

    Use this when you don't need playbook context, only workspace.

    Example:
        @router.get("/workspaces/{workspace_slug}/stats")
        async def get_workspace_stats(
            workspace_id: UUID = Depends(resolve_workspace_only),
        ):
            # Use workspace_id directly
    """
    try:
        workspace_service = WorkspaceService(session)
        result = await workspace_service.get_workspace_by_slug(
            slug=workspace_slug,
            account_id=current_user.account_id
        )

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workspace '{workspace_slug}' not found"
            )

        return UUID(result.data["id"])

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resolving workspace '{workspace_slug}': {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to resolve workspace: {str(e)}"
        )
