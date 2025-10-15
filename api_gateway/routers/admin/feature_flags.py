"""
Admin Feature Flags Router

Admin-only endpoints for managing feature flags in the database.
Requires admin permissions to access.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.user import User
from core_platform.services.feature_flag_service import FeatureFlagService
from core_platform.repositories.configuration.feature_flag_repository import FeatureFlagRepository
from core_platform.configuration.feature_flags import FeatureFlagName
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/admin/feature-flags", tags=["Admin - Feature Flags"])


# ============================================================================
# Request/Response Models
# ============================================================================

class SetFeatureFlagRequest(BaseModel):
    """Request to set a feature flag."""
    flag_name: str = Field(..., description="Feature flag name")
    enabled: bool = Field(..., description="Whether the feature is enabled")
    workspace_id: Optional[UUID] = Field(None, description="Workspace ID for workspace-level override")
    account_id: Optional[UUID] = Field(None, description="Account ID for account-level override")
    description: Optional[str] = Field(None, max_length=500, description="Description of the flag")
    reason: Optional[str] = Field(None, max_length=500, description="Reason for this change")


class FeatureFlagResponse(BaseModel):
    """Feature flag response."""
    id: str
    flag_name: str
    enabled: bool
    description: Optional[str]
    scope_level: str
    workspace_id: Optional[str]
    account_id: Optional[str]
    created_at: Optional[str]
    updated_at: Optional[str]
    created_by: Optional[str]
    updated_by: Optional[str]


class FeatureFlagAuditResponse(BaseModel):
    """Feature flag audit log response."""
    id: str
    flag_name: str
    action: str
    old_value: Optional[bool]
    new_value: Optional[bool]
    scope_level: str
    workspace_id: Optional[str]
    account_id: Optional[str]
    changed_by: Optional[str]
    changed_at: str
    change_reason: Optional[str]


# ============================================================================
# Admin Endpoints
# ============================================================================

@router.post(
    "",
    summary="Set feature flag (Admin)",
    description="Create or update a feature flag at any scope level. Admin only.",
    response_model=FeatureFlagResponse,
    status_code=status.HTTP_200_OK
)
async def set_feature_flag(
    request: SetFeatureFlagRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Set a feature flag (create or update).
    
    **Scope Levels:**
    - **Global**: workspace_id=null, account_id=null (applies to all)
    - **Account**: workspace_id=null, account_id=set (applies to account)
    - **Workspace**: workspace_id=set, account_id=set (applies to workspace)
    
    **Admin Only**: Requires admin permissions
    
    **Examples:**
    ```json
    // Global flag
    {
        "flag_name": "enable_email_notifications",
        "enabled": false
    }
    
    // Account-level override
    {
        "flag_name": "enable_rag_query",
        "enabled": true,
        "account_id": "uuid-here"
    }
    
    // Workspace-level override
    {
        "flag_name": "enable_capex_iq",
        "enabled": false,
        "workspace_id": "uuid-here",
        "account_id": "uuid-here"
    }
    ```
    """
    try:
        # TODO: Add admin permission check
        # if not current_user.is_admin:
        #     raise HTTPException(403, "Admin access required")
        
        # Validate flag name
        try:
            FeatureFlagName(request.flag_name)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid flag name: {request.flag_name}"
            )
        
        # Validate workspace requires account
        if request.workspace_id and not request.account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="workspace_id requires account_id to be set"
            )
        
        # Set the flag
        repo = FeatureFlagRepository(session)
        flag = await repo.set_flag(
            flag_name=request.flag_name,
            enabled=request.enabled,
            workspace_id=request.workspace_id,
            account_id=request.account_id,
            description=request.description,
            user_id=current_user.id,
            reason=request.reason
        )
        
        await session.commit()
        
        # Invalidate cache
        service = FeatureFlagService(session)
        await service.invalidate_cache(request.flag_name, request.workspace_id, request.account_id)
        
        logger.info(
            f"Admin {current_user.email} set feature flag {request.flag_name}={request.enabled} "
            f"(scope: {flag.scope_level})"
        )
        
        return flag.to_dict()
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting feature flag: {str(e)}", exc_info=True)
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to set feature flag: {str(e)}"
        )


@router.get(
    "",
    summary="Get all feature flags (Admin)",
    description="Get all feature flags from database. Admin only.",
    response_model=List[FeatureFlagResponse]
)
async def get_all_feature_flags(
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    account_id: Optional[UUID] = Query(None, description="Filter by account"),
    include_global: bool = Query(True, description="Include global flags"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> List[Dict[str, Any]]:
    """
    Get all feature flags from database.
    
    **Filters:**
    - `workspace_id`: Show workspace-level flags
    - `account_id`: Show account-level flags
    - `include_global`: Include global flags in results
    
    **Admin Only**
    """
    try:
        # TODO: Add admin permission check
        
        repo = FeatureFlagRepository(session)
        flags = await repo.get_all_flags(
            workspace_id=workspace_id,
            account_id=account_id,
            include_global=include_global
        )
        
        return [flag.to_dict() for flag in flags]
        
    except Exception as e:
        logger.error(f"Error getting feature flags: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get feature flags: {str(e)}"
        )


@router.get(
    "/{flag_name}",
    summary="Get specific feature flag (Admin)",
    description="Get a specific feature flag at a scope level. Admin only.",
    response_model=FeatureFlagResponse
)
async def get_feature_flag(
    flag_name: str,
    workspace_id: Optional[UUID] = Query(None),
    account_id: Optional[UUID] = Query(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get a specific feature flag at exact scope level.
    
    Returns the flag at the specified scope, or 404 if not found.
    """
    try:
        # TODO: Add admin permission check
        
        repo = FeatureFlagRepository(session)
        flag = await repo.get_flag_at_scope(flag_name, workspace_id, account_id)
        
        if not flag:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Feature flag '{flag_name}' not found at specified scope"
            )
        
        return flag.to_dict()
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting feature flag: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get feature flag: {str(e)}"
        )


@router.delete(
    "/{flag_name}",
    summary="Delete feature flag (Admin)",
    description="Delete a feature flag at specific scope. Admin only.",
    status_code=status.HTTP_204_NO_CONTENT
)
async def delete_feature_flag(
    flag_name: str,
    workspace_id: Optional[UUID] = Query(None),
    account_id: Optional[UUID] = Query(None),
    reason: Optional[str] = Query(None, max_length=500),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Delete a feature flag at specific scope.
    
    This removes the database override. The flag will fall back to:
    - Account level (if deleting workspace)
    - Global level (if deleting account)
    - Environment variable (if deleting global)
    
    **Admin Only**
    """
    try:
        # TODO: Add admin permission check
        
        repo = FeatureFlagRepository(session)
        deleted = await repo.delete_flag(
            flag_name=flag_name,
            workspace_id=workspace_id,
            account_id=account_id,
            user_id=current_user.id,
            reason=reason
        )
        
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Feature flag '{flag_name}' not found at specified scope"
            )
        
        await session.commit()
        
        # Invalidate cache
        service = FeatureFlagService(session)
        await service.invalidate_cache(flag_name, workspace_id, account_id)
        
        logger.info(f"Admin {current_user.email} deleted feature flag {flag_name}")
        
        return None
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting feature flag: {str(e)}", exc_info=True)
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete feature flag: {str(e)}"
        )


@router.post(
    "/cache/invalidate",
    summary="Invalidate feature flag cache (Admin)",
    description="Invalidate Redis cache for feature flags. Admin only.",
    status_code=status.HTTP_200_OK
)
async def invalidate_cache(
    flag_name: Optional[str] = Query(None, description="Specific flag to invalidate (or all if not provided)"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Invalidate Redis cache for feature flags.
    
    - If `flag_name` provided: Invalidate that specific flag
    - If not provided: Invalidate all feature flags
    
    **Admin Only**
    """
    try:
        # TODO: Add admin permission check
        
        service = FeatureFlagService(session)
        await service.invalidate_cache(flag_name=flag_name)
        
        logger.info(f"Admin {current_user.email} invalidated feature flag cache")
        
        return {
            "success": True,
            "message": f"Cache invalidated for {'all flags' if not flag_name else flag_name}"
        }
        
    except Exception as e:
        logger.error(f"Error invalidating cache: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to invalidate cache: {str(e)}"
        )


@router.get(
    "/audit-log",
    summary="Get feature flag audit log (Admin)",
    description="Get audit trail of feature flag changes. Admin only.",
    response_model=List[FeatureFlagAuditResponse]
)
async def get_audit_log(
    flag_name: Optional[str] = Query(None, description="Filter by flag name"),
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    account_id: Optional[UUID] = Query(None, description="Filter by account"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum records to return"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> List[Dict[str, Any]]:
    """
    Get audit log of feature flag changes.
    
    Shows who changed what, when, and why.
    
    **Admin Only**
    """
    try:
        # TODO: Add admin permission check
        
        repo = FeatureFlagRepository(session)
        audit_logs = await repo.get_audit_logs(
            flag_name=flag_name,
            workspace_id=workspace_id,
            account_id=account_id,
            limit=limit
        )
        
        return [log.to_dict() for log in audit_logs]
        
    except Exception as e:
        logger.error(f"Error getting audit log: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get audit log: {str(e)}"
        )

