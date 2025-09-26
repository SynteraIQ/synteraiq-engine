"""
Workspace Router - Migrated to ServiceHandler

Workspace management with clean ServiceHandler pattern.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.core.workspace import WorkspaceValidator
from api_gateway.mappers.core.workspace import WorkspaceMapper
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.contracts.v1.core.workspace import (
    WorkspaceCreateRequest,
    WorkspaceSetupRequest,
    WorkspaceUpdateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceMemberUpdateRequest
)
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


# ============================================================================
# Helper Functions for Consistent Data Transformation
# ============================================================================
def transform_workspace_entity_to_response(workspace_data: Any, enhanced: bool = False) -> Dict[str, Any]:
    """
    Transform workspace entity to response with consistent enrichment.

    Args:
        workspace_data: Workspace entity or enriched dict with entity and created_by_info
        enhanced: If True, use the enhanced list item response with display values

    Returns:
        Dictionary with workspace data
    """
    if enhanced:
        # Use enhanced mapper with display values for list views
        # Extract member count if available (service may have enriched it)
        workspace = workspace_data['entity'] if isinstance(workspace_data, dict) and 'entity' in workspace_data else workspace_data
        member_count = getattr(workspace, 'member_count', 0)
        active_projects = getattr(workspace, 'active_projects', 0)

        return WorkspaceMapper.to_list_item_response(
            workspace_data=workspace_data,
            member_count=member_count,
            active_projects=active_projects
        )
    else:
        # Use standard response for detail views
        workspace = workspace_data['entity'] if isinstance(workspace_data, dict) and 'entity' in workspace_data else workspace_data
        response_model = WorkspaceMapper.to_response(workspace)
        return response_model.model_dump()


def transform_workspace_entities_to_response(workspaces: List[Any], enhanced: bool = False) -> List[Dict[str, Any]]:
    """Transform multiple workspace entities to response list."""
    return [transform_workspace_entity_to_response(workspace, enhanced=enhanced) for workspace in workspaces]


def transform_workspace_detail_to_response(workspace_data: Any) -> Dict[str, Any]:
    """Transform workspace detail data to response."""
    if isinstance(workspace_data, dict):
        # If it's a dict with workspace key, extract the entity
        if "workspace" in workspace_data:
            workspace = workspace_data["workspace"]
            members = workspace_data.get("members")
            owner = workspace_data.get("owner")
            stats = workspace_data.get("stats")
            detail_response = WorkspaceMapper.to_detail_response(
                workspace, members=members, owner=owner, stats=stats
            )
            return detail_response.model_dump()
        else:
            # Assume it's just workspace data
            response_model = WorkspaceMapper.to_response(workspace_data)
            return response_model.model_dump()
    else:
        # It's an entity
        response_model = WorkspaceMapper.to_response(workspace_data)
        return response_model.model_dump()


def transform_member_to_response(member: Any) -> Dict[str, Any]:
    """Transform workspace member to response."""
    if isinstance(member, dict):
        return member
    else:
        # Convert entity to dict
        return {
            "user_id": str(member.user_id) if hasattr(member, 'user_id') else None,
            "workspace_id": str(member.workspace_id) if hasattr(member, 'workspace_id') else None,
            "email": member.email if hasattr(member, 'email') else None,
            "first_name": member.first_name if hasattr(member, 'first_name') else None,
            "last_name": member.last_name if hasattr(member, 'last_name') else None,
            "role": member.role if hasattr(member, 'role') else None,
            "permissions": member.permissions if hasattr(member, 'permissions') else [],
            "is_active": member.is_active if hasattr(member, 'is_active') else True,
            "joined_at": member.joined_at.isoformat() if hasattr(member, 'joined_at') and member.joined_at else None,
            "invited_by": str(member.invited_by) if hasattr(member, 'invited_by') and member.invited_by else None
        }


def transform_settings_to_response(settings_data: Any) -> Dict[str, Any]:
    """Transform workspace settings to response."""
    if isinstance(settings_data, dict):
        return settings_data
    else:
        return {
            "settings": settings_data.settings if hasattr(settings_data, 'settings') else {},
            "metadata": settings_data.metadata if hasattr(settings_data, 'metadata') else {}
        }


# ============================================================================
# List Workspaces
# ============================================================================
@router.get("")
async def list_workspaces(
    search: Optional[str] = Query(None, description="Search by name or description"),
    status: Optional[str] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List workspaces with pagination and filtering."""

    handler = ServiceHandler(session, current_user)

    filters = {}
    if search:
        filters["search"] = search
    if status:
        filters["status"] = status

    # Calculate offset for pagination
    offset = (page - 1) * page_size

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="list_workspaces_paginated",
        account_id=current_user.account_id,
        limit=page_size,
        offset=offset,
        search=search,
        status=status
    )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR",
            status_code=500
        )

    # Transform items using enhanced mapper with display values
    items = []
    for workspace_data in service_result.data["items"]:
        items.append(transform_workspace_entity_to_response(workspace_data, enhanced=True))

    # Calculate pagination metadata
    total = service_result.data["total"]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    has_next = page < total_pages
    has_prev = page > 1

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workspaces",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_prev": has_prev
            }
        }
    )


# ============================================================================
# Get Workspace Details
# ============================================================================
@router.get("/{workspace_id}")
async def get_workspace(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace details."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_details",
        workspace_id=workspace_id,
        account_id=current_user.account_id
    )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "WORKSPACE_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )

    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)

    return handler.success_response(
        data=transform_workspace_detail_to_response(service_result.data),
        message="Workspace details retrieved successfully"
    )


# ============================================================================
# Create Workspace
# ============================================================================
@router.post("")
async def create_workspace(
    request_data: WorkspaceCreateRequest,
    _: bool = Depends(PermissionChecker("workspace.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a new workspace."""

    handler = ServiceHandler(session, current_user)

    try:
        # Prepare workspace data with clean structure
        workspace_data = {
            "account_id": current_user.account_id,
            "name": request_data.name,
            "slug": request_data.slug,
            "description": request_data.description,
            "is_default": request_data.is_default,
            "settings": request_data.settings.model_dump() if request_data.settings else None,
            "created_by": current_user.id  # Pass current user as creator
        }

        # Execute service (services manage their own transactions)
        workspace = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="create_workspace",
            **workspace_data
        )

        return handler.success_response(
            data=transform_workspace_detail_to_response(workspace),
            message="Workspace created successfully"
        )

    except ValidationException as e:
        logger.warning(f"Validation error creating workspace: {e}")
        return handler.validation_error(str(e))

    except DuplicateResourceException as e:
        logger.warning(f"Duplicate workspace: {e}")
        return handler.error_response(
            message=str(e),
            code="DUPLICATE_WORKSPACE",
            status_code=409
        )

    except Exception as e:
        logger.error(f"Unexpected error creating workspace: {e}", exc_info=True)
        return handler.error_response(
            message="Failed to create workspace",
            code="WORKSPACE_CREATE_ERROR",
            status_code=500
        )





# ============================================================================
# Update Workspace
# ============================================================================
@router.put("/{workspace_id}")
async def update_workspace(
    workspace_id: UUID,
    request_data: WorkspaceUpdateRequest,
    _: bool = Depends(PermissionChecker("workspace.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update workspace information."""

    handler = ServiceHandler(session, current_user)

    # Convert Pydantic model to dict
    update_data = request_data.model_dump(exclude_none=True)

    # Execute service (session already manages transaction via dependency)
    workspace = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="update_workspace",
        workspace_id=workspace_id,
        **update_data
    )

    if not workspace:
        return handler.not_found("Workspace", workspace_id)

    return handler.success_response(
        data=transform_workspace_detail_to_response(workspace),
        message="Workspace updated successfully"
    )


# ============================================================================
# Validate Workspace Deletion
# ============================================================================
@router.post("/{workspace_id}/validate-deletion")
async def validate_workspace_deletion(
    workspace_id: UUID,
    force: bool = Query(False, description="Skip some safety checks"),
    _: bool = Depends(PermissionChecker("workspace.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Validate if a workspace can be safely deleted.

    Returns impact analysis showing what will be affected.
    """
    from core_platform.services.core.deletion_guardrails import DeletionGuardrailsService

    handler = ServiceHandler(session, current_user)
    guardrails = DeletionGuardrailsService(session)

    can_delete, impact_analysis = await guardrails.validate_workspace_deletion(
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        requesting_user_id=current_user.id,
        force=force
    )

    # Simplify response structure for frontend
    if not can_delete:
        # For errors, put key info at top level
        return handler.error_response(
            message=impact_analysis.get("blockers", ["Cannot delete workspace"])[0] if impact_analysis.get("blockers") else "Cannot delete workspace",
            code="DELETION_BLOCKED",
            status_code=400,
            details={
                "can_delete": False,
                "blockers": impact_analysis.get("blockers", []),
                "warnings": impact_analysis.get("warnings", [])
            }
        )

    # For success, return clean structure
    return handler.success_response(
        data={
            "can_delete": True,
            "warnings": impact_analysis.get("warnings", []),
            "impact": impact_analysis.get("impact", {}),
            "confirmation_message": impact_analysis.get("confirmation_message", "")
        },
        message="Workspace can be deleted"
    )


# ============================================================================
# Delete Workspace (with Guardrails)
# ============================================================================
@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: UUID,
    confirmation: Optional[str] = Query(None, description="Confirmation token from validation"),
    force: bool = Query(False, description="Force deletion even with warnings"),
    _: bool = Depends(PermissionChecker("workspace.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Soft delete a workspace with safety guardrails.

    First call /validate-deletion to get impact analysis.
    Then provide confirmation token if required.
    """
    from core_platform.services.core.deletion_guardrails import DeletionGuardrailsService, DeletionType

    handler = ServiceHandler(session, current_user)

    # First validate deletion is allowed
    guardrails = DeletionGuardrailsService(session)
    can_delete, impact_analysis = await guardrails.validate_workspace_deletion(
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        requesting_user_id=current_user.id,
        force=force
    )

    if not can_delete:
        return handler.error_response(
            message="Workspace cannot be deleted",
            code="DELETION_BLOCKED",
            status_code=400,
            details=impact_analysis
        )

    # Check if confirmation is required
    if impact_analysis.get("requires_confirmation") and not confirmation and not force:
        return handler.error_response(
            message="Deletion requires confirmation",
            code="CONFIRMATION_REQUIRED",
            status_code=400,
            details={
                "impact_analysis": impact_analysis,
                "confirmation_required": True,
                "message": impact_analysis.get("confirmation_message")
            }
        )

    # Create audit log for deletion attempt
    await guardrails.create_deletion_audit_log(
        deletion_type=DeletionType.WORKSPACE,
        entity_id=workspace_id,
        requesting_user_id=current_user.id,
        impact_analysis=impact_analysis,
        confirmed=True
    )

    # Execute deletion (session already has a transaction from FastAPI)
    workspace_service = WorkspaceService(session)
    deleted = await workspace_service.delete_workspace(workspace_id)

    # Check if deletion was successful
    if not deleted:
        return handler.error_response(
            message="Failed to delete workspace",
            code="DELETE_ERROR",
            status_code=404,
            details={"workspace_id": str(workspace_id)}
        )

    return handler.success_response(
        message="Workspace deleted successfully",
        data={
            "deleted_workspace_id": str(workspace_id),
            "impact": impact_analysis.get("impact", {})
        }
    )


# ============================================================================
# Workspace Members
# ============================================================================
@router.get("/{workspace_id}/members")
async def get_workspace_members(
    workspace_id: UUID,
    role: Optional[str] = Query(None, description="Filter by role"),
    status: Optional[str] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workspace.members.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace members."""

    handler = ServiceHandler(session, current_user)

    filters = {}
    if role:
        filters["role"] = role
    if status:
        filters["status"] = status

    # Calculate offset for pagination
    offset = (page - 1) * page_size

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_members",
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        limit=page_size,
        offset=offset,
        **filters
    )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "MEMBERS_ERROR",
            status_code=500
        )

    # Transform items using mapper
    items = []
    for member_data in service_result.data["items"]:
        items.append(transform_member_to_response(member_data))

    # Calculate pagination metadata
    total = service_result.data["total"]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    has_next = page < total_pages
    has_prev = page > 1

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} members",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_prev": has_prev
            }
        }
    )


# ============================================================================
# Add Workspace Member
# ============================================================================
@router.post("/{workspace_id}/members")
async def add_workspace_member(
    workspace_id: UUID,
    request_data: WorkspaceMemberAddRequest,
    _: bool = Depends(PermissionChecker("workspace.members.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Add member to workspace."""

    handler = ServiceHandler(session, current_user)

    # Convert Pydantic model to dict
    member_data = request_data.model_dump()

    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="add_workspace_member",
            workspace_id=workspace_id,
            account_id=current_user.account_id,
            **member_data
        )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ADD_MEMBER_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )

    return handler.success_response(
        data=transform_member_to_response(service_result.data),
        message="Member added to workspace successfully"
    )


# ============================================================================
# Update Workspace Member
# ============================================================================
@router.patch("/{workspace_id}/members/{user_id}")
async def update_workspace_member(
    workspace_id: UUID,
    user_id: UUID,
    request_data: WorkspaceMemberUpdateRequest,
    _: bool = Depends(PermissionChecker("workspace.members.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update workspace member role or status."""

    handler = ServiceHandler(session, current_user)

    # Convert Pydantic model to dict
    update_data = request_data.model_dump(exclude_none=True)

    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="update_workspace_member",
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=current_user.account_id,
            **update_data
        )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPDATE_MEMBER_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )

    if not service_result.data:
        handler.not_found("Workspace member", user_id)

    return handler.success_response(
        data=transform_member_to_response(service_result.data),
        message="Member updated successfully"
    )


# ============================================================================
# Remove Workspace Member
# ============================================================================
@router.delete("/{workspace_id}/members/{user_id}")
async def remove_workspace_member(
    workspace_id: UUID,
    user_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.members.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Remove member from workspace."""

    handler = ServiceHandler(session, current_user)

    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="remove_workspace_member",
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=current_user.account_id
        )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REMOVE_MEMBER_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )

    if not service_result.data:
        handler.not_found("Workspace member", user_id)

    return handler.success_response(
        message="Member removed from workspace successfully"
    )


# ============================================================================
# Workspace Settings
# ============================================================================
@router.get("/{workspace_id}/settings")
async def get_workspace_settings(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.settings.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace settings."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_settings",
        workspace_id=workspace_id,
        account_id=current_user.account_id
    )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SETTINGS_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )

    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)

    return handler.success_response(
        data=transform_settings_to_response(service_result.data),
        message="Settings retrieved successfully"
    )


# ============================================================================
# Update Workspace Settings
# ============================================================================
@router.patch("/{workspace_id}/settings")
async def update_workspace_settings(
    workspace_id: UUID,
    request_data: WorkspaceUpdateRequest,
    _: bool = Depends(PermissionChecker("workspace.settings.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update workspace settings."""

    handler = ServiceHandler(session, current_user)

    # Convert Pydantic model to dict
    settings_data = request_data.model_dump()

    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="update_workspace_settings",
            workspace_id=workspace_id,
            account_id=current_user.account_id,
            **settings_data
        )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPDATE_SETTINGS_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )

    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)

    return handler.success_response(
        data=transform_settings_to_response(service_result.data),
        message="Settings updated successfully"
    )


# ============================================================================
# Workspace Activity
# ============================================================================
@router.get("/{workspace_id}/activity")
async def get_workspace_activity(
    workspace_id: UUID,
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workspace.activity.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace activity history."""

    handler = ServiceHandler(session, current_user)

    return await handler.paginated_response(
        service_class=WorkspaceService,
        method_name="get_workspace_activity",
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        days=days
    )


# ============================================================================
# Workspace Statistics
# ============================================================================
@router.get("/{workspace_id}/statistics")
async def get_workspace_statistics(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.analytics")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace statistics and metrics."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_statistics",
        workspace_id=workspace_id,
        account_id=current_user.account_id
    )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "STATISTICS_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )

    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)

    return handler.success_response(
        data=service_result.data,
        message="Statistics retrieved successfully"
    )


# ============================================================================
# IQ Module Management Endpoints
# ============================================================================

@router.post("/{workspace_id}/modules/{module_id}/enable")
async def enable_module(
    workspace_id: UUID,
    module_id: str,
    _: bool = Depends(PermissionChecker("workspace.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Enable an IQ module for a workspace.

    Requires workspace.update permission.
    """
    from core_platform.services.core.workspace_module_service import WorkspaceModuleService

    handler = ServiceHandler(session, current_user)
    module_service = WorkspaceModuleService(session)

    result = await module_service.enable_module(
        workspace_id=workspace_id,
        module_id=module_id,
        current_user_id=current_user.id
    )

    if not result.success:
        handler.validation_error(result.errors[0] if result.errors else "Failed to enable module")

    return handler.success_response(
        data=result.data,
        message=result.data.get("message", "Module enabled successfully")
    )


@router.post("/{workspace_id}/modules/{module_id}/disable")
async def disable_module(
    workspace_id: UUID,
    module_id: str,
    _: bool = Depends(PermissionChecker("workspace.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Disable an IQ module for a workspace.

    Requires workspace.update permission.
    """
    from core_platform.services.core.workspace_module_service import WorkspaceModuleService

    handler = ServiceHandler(session, current_user)
    module_service = WorkspaceModuleService(session)

    result = await module_service.disable_module(
        workspace_id=workspace_id,
        module_id=module_id,
        current_user_id=current_user.id
    )

    if not result.success:
        handler.validation_error(result.errors[0] if result.errors else "Failed to disable module")

    return handler.success_response(
        data=result.data,
        message=result.data.get("message", "Module disabled successfully")
    )


@router.get("/{workspace_id}/modules")
async def list_workspace_modules(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List enabled modules for a workspace with their setup status.

    Requires workspace.read permission.
    """
    from core_platform.services.core.workspace_module_service import WorkspaceModuleService

    handler = ServiceHandler(session, current_user)
    module_service = WorkspaceModuleService(session)

    result = await module_service.list_enabled_modules(workspace_id=workspace_id)

    if not result.success:
        handler.not_found("Workspace", workspace_id)

    return handler.success_response(
        data=result.data,
        message="Modules retrieved successfully"
    )


@router.get("/{workspace_id}/modules/{module_id}/setup")
async def get_module_setup_status(
    workspace_id: UUID,
    module_id: str,
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get setup status for a specific module in a workspace.

    Requires workspace.read permission.
    """
    from core_platform.services.core.workspace_module_service import WorkspaceModuleService

    handler = ServiceHandler(session, current_user)
    module_service = WorkspaceModuleService(session)

    result = await module_service.get_module_setup_status(
        workspace_id=workspace_id,
        module_id=module_id
    )

    if not result.success:
        handler.validation_error(result.errors[0] if result.errors else "Failed to get setup status")

    return handler.success_response(
        data=result.data,
        message="Setup status retrieved successfully"
    )


@router.post("/{workspace_id}/modules/{module_id}/setup/{step_id}")
async def update_module_setup(
    workspace_id: UUID,
    module_id: str,
    step_id: str,
    config_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workspace.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update module setup configuration for a specific step.

    Requires workspace.update permission.
    """
    from core_platform.services.core.workspace_module_service import WorkspaceModuleService

    handler = ServiceHandler(session, current_user)
    module_service = WorkspaceModuleService(session)

    # Extract status if provided, default to completed
    status = config_data.pop("status", "completed")

    result = await module_service.update_module_setup(
        workspace_id=workspace_id,
        module_id=module_id,
        step_id=step_id,
        config_data=config_data,
        status=status,
        current_user_id=current_user.id
    )

    if not result.success:
        handler.validation_error(
            result.errors[0] if result.errors else "Failed to update setup",
            result.data.get("errors", []) if result.data else []
        )

    return handler.success_response(
        data=result.data,
        message=result.data.get("message", "Setup updated successfully")
    )


@router.get("/modules/{module_id}/setup-checklist")
async def get_module_setup_checklist(
    module_id: str,
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get the setup checklist for a module.

    Returns the list of setup requirements for a module.
    Requires workspace.read permission.
    """
    from core_platform.configuration.module_setup_tracking import get_setup_checklist

    handler = ServiceHandler(session, current_user)

    checklist = get_setup_checklist(module_id)

    if not checklist:
        handler.not_found("Module", module_id)

    return handler.success_response(
        data={
            "module_id": module_id,
            "checklist": checklist
        },
        message="Setup checklist retrieved successfully"
    )



