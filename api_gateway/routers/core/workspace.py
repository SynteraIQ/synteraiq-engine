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
    WorkspaceMemberUpdateRequest,
    IQModuleMetadata,
    WorkspaceSettingsInfoResponse
)
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.core.account_service import AccountService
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
def transform_workspace_entity_to_response(workspace: Any, enhanced: bool = False) -> Dict[str, Any]:
    """
    Transform workspace entity to response with consistent enrichment.

    Args:
        workspace: Workspace entity to transform
        enhanced: If True, use the enhanced list item response with display values

    Returns:
        Dictionary with workspace data
    """
    if enhanced:
        # Use enhanced mapper with display values for list views
        # Extract member count if available (service may have enriched it)
        member_count = getattr(workspace, 'member_count', 0)
        active_projects = getattr(workspace, 'active_projects', 0)

        return WorkspaceMapper.to_list_item_response(
            workspace=workspace,
            member_count=member_count,
            active_projects=active_projects
        )
    else:
        # Use standard response for detail views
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
# Delete Workspace
# ============================================================================
@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Soft delete a workspace."""

    handler = ServiceHandler(session, current_user)

    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="delete_workspace",
            workspace_id=workspace_id,
            account_id=current_user.account_id
        )

    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "DELETE_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )

    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)

    return handler.success_response(
        message="Workspace deleted successfully"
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
# Workspace Metadata
# ============================================================================
@router.get(
    "/settings-info",
    summary="Get Workspace Settings Info",
    description="Get comprehensive settings info for workspace creation including available IQ modules, workspace types, settings schema, and limits.",
    response_model=WorkspaceSettingsInfoResponse
)
async def get_workspace_settings_info(
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkspaceSettingsInfoResponse:
    """
    Get comprehensive settings info for workspace configuration.

    Returns:
    - Available IQ modules with descriptions and pricing
    - Workspace types and templates
    - Settings schema for workspace configuration
    - Limits and quotas based on account plan
    - Statistics about current workspace usage
    """

    handler = ServiceHandler(session, current_user)

    # Get settings info from service
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_settings_info",
        account_id=current_user.account_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code="SETTINGS_INFO_ERROR",
            status_code=500
        )

    # Transform to response model
    settings_info = service_result.data

    # Define IQ modules metadata (this could be moved to a configuration file)
    iq_modules = [
        IQModuleMetadata(
            id="knowledge_iq",
            name="KnowledgeIQ",
            description="Foundation intelligence layer - Transform organizational documents into searchable knowledge",
            category="Foundation",
            is_foundation=True,
            dependencies=[],
            features=[
                "Document ingestion and processing",
                "RAG-powered search",
                "SME review workflows",
                "Continuous learning"
            ],
            pricing_tier="enterprise",
            monthly_price=40000,
            status="available"
        ),
        IQModuleMetadata(
            id="field_iq",
            name="Field IQ",
            description="Field operations intelligence - Real-time insights from field data",
            category="Operations",
            dependencies=["knowledge_iq"],
            features=[
                "Mobile field reporting",
                "Asset tracking",
                "Maintenance scheduling",
                "Field analytics"
            ],
            pricing_tier="professional",
            monthly_price=25000,
            status="available"
        ),
        IQModuleMetadata(
            id="capex_iq",
            name="CapEx IQ",
            description="Capital expenditure intelligence - Smart CapEx planning and tracking",
            category="Finance",
            dependencies=["knowledge_iq"],
            features=[
                "CapEx proposal management",
                "Budget tracking",
                "Approval workflows",
                "ROI analytics"
            ],
            pricing_tier="professional",
            monthly_price=30000,
            status="available"
        ),
        IQModuleMetadata(
            id="safety_iq",
            name="Safety IQ",
            description="Safety and compliance intelligence - Proactive safety management",
            category="Compliance",
            dependencies=["knowledge_iq", "field_iq"],
            features=[
                "Incident tracking",
                "Safety analytics",
                "Compliance monitoring",
                "Risk assessment"
            ],
            pricing_tier="professional",
            monthly_price=15000,
            status="available"
        ),
        IQModuleMetadata(
            id="workflow_iq",
            name="Workflow IQ",
            description="Intelligent workflow automation - Streamline business processes",
            category="Automation",
            dependencies=["knowledge_iq"],
            features=[
                "Process automation",
                "Approval chains",
                "Task management",
                "Workflow analytics"
            ],
            pricing_tier="professional",
            monthly_price=20000,
            status="available"
        ),
        IQModuleMetadata(
            id="finops_iq",
            name="FinOps IQ",
            description="Financial operations intelligence - Comprehensive financial insights",
            category="Finance",
            dependencies=["knowledge_iq", "capex_iq"],
            features=[
                "Financial planning",
                "Cost optimization",
                "Budget analytics",
                "Spend insights"
            ],
            pricing_tier="enterprise",
            monthly_price=35000,
            status="coming_soon"
        ),
        IQModuleMetadata(
            id="audit_iq",
            name="Audit IQ",
            description="Audit and compliance intelligence - Automated audit trails",
            category="Compliance",
            dependencies=["knowledge_iq"],
            features=[
                "Audit trail tracking",
                "Compliance reporting",
                "Risk management",
                "Policy enforcement"
            ],
            pricing_tier="enterprise",
            monthly_price=25000,
            status="coming_soon"
        ),
        IQModuleMetadata(
            id="resource_iq",
            name="Resource IQ",
            description="Resource optimization intelligence - Smart resource allocation",
            category="Operations",
            dependencies=["knowledge_iq", "field_iq"],
            features=[
                "Resource planning",
                "Utilization tracking",
                "Capacity planning",
                "Performance analytics"
            ],
            pricing_tier="enterprise",
            monthly_price=28000,
            status="coming_soon"
        ),
        IQModuleMetadata(
            id="compliance_iq",
            name="Compliance IQ",
            description="Regulatory compliance intelligence - Stay ahead of regulations",
            category="Compliance",
            dependencies=["knowledge_iq", "audit_iq"],
            features=[
                "Regulatory tracking",
                "Compliance dashboards",
                "Policy management",
                "Violation detection"
            ],
            pricing_tier="enterprise",
            monthly_price=32000,
            status="coming_soon"
        )
    ]

    # Build response
    response = WorkspaceSettingsInfoResponse(
        available_iq_modules=iq_modules,
        workspace_types=settings_info.get("workspace_types", [
            {"id": "default", "name": "Standard Workspace", "description": "General purpose workspace"},
            {"id": "project", "name": "Project Workspace", "description": "Project-focused workspace"},
            {"id": "department", "name": "Department Workspace", "description": "Department-specific workspace"},
            {"id": "regional", "name": "Regional Workspace", "description": "Regional operations workspace"}
        ]),
        settings_schema=settings_info.get("settings_schema", {
            "theme": {"type": "string", "enum": ["light", "dark", "auto"]},
            "timezone": {"type": "string", "format": "timezone"},
            "currency": {"type": "string", "enum": ["USD", "EUR", "INR", "GBP"]},
            "fiscal_year_start": {"type": "integer", "min": 1, "max": 12},
            "notifications": {
                "type": "object",
                "properties": {
                    "email": {"type": "boolean"},
                    "in_app": {"type": "boolean"},
                    "sms": {"type": "boolean"}
                }
            }
        }),
        limits=settings_info.get("limits", {
            "max_users": 1000,
            "max_projects": 10000,
            "max_storage_gb": 1000,
            "max_api_calls_per_month": 1000000,
            "max_iq_modules": 10
        }),
        statistics=settings_info.get("statistics", {
            "total_workspaces": 0,
            "active_workspaces": 0,
            "total_users": 0,
            "active_iq_modules": [],
            "storage_used_gb": 0
        })
    )

    return response



# ============================================================================
# Get Workspace Metadata
# ============================================================================
@router.get("/metadata")
async def get_workspace_metadata(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace metadata including configuration options, available IQ modules, and workspace types."""

    handler = ServiceHandler(session, current_user)

    # Get current workspace details
    workspace = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace",
        workspace_id=current_user.workspace_id
    )

    if not workspace:
        handler.not_found("Workspace", current_user.workspace_id)

    # Get account for regional settings
    account = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account",
        account_id=current_user.account_id
    )

    # Build comprehensive metadata
    metadata = {
        "workspace": {
            "id": str(workspace.id),
            "name": workspace.name,
            "slug": workspace.slug,
            "type": workspace.type,
            "status": workspace.status,
            "is_default": workspace.is_default,
            "max_users": workspace.max_users
        },
        "account_context": {
            "account_id": str(current_user.account_id),
            "account_name": account.name if account else None,
            "country": account.country if account else None,
            "currency": account.currency if account else None,
            "timezone": account.timezone if account else None,
            "language": account.language if account else None
        },
        "available_features": {
            "iq_modules": [
                {
                    "id": "knowledge",
                    "name": "KnowledgeIQ",
                    "description": "Transform organizational documents into searchable knowledge",
                    "category": "Foundation",
                    "status": "available",
                    "features": [
                        "Document ingestion and processing",
                        "AI-powered semantic search",
                        "Knowledge graph visualization",
                        "SME review workflows",
                        "Auto-categorization and tagging",
                        "Multi-format support"
                    ]
                },
                {
                    "id": "capex",
                    "name": "CapExIQ",
                    "description": "Streamline capital expenditure planning and approvals",
                    "category": "Finance",
                    "status": "available",
                    "features": [
                        "Multi-level approval workflows",
                        "Budget tracking and forecasting",
                        "ROI analysis and reporting",
                        "Project milestone tracking",
                        "Vendor management",
                        "Compliance and audit trails"
                    ]
                },
                {
                    "id": "field",
                    "name": "FieldIQ",
                    "description": "Optimize field operations with real-time data",
                    "category": "Operations",
                    "status": "available",
                    "features": [
                        "Mobile data collection",
                        "Offline mode support",
                        "GPS tracking and geofencing",
                        "Smart task assignment",
                        "Real-time status updates",
                        "Equipment and asset tracking"
                    ]
                }
            ],
            "workspace_types": ["default", "project", "department", "regional"],
            "workspace_statuses": ["active", "archived", "suspended"]
        },
        "enabled_modules": workspace.settings.get("iq_modules", []) if workspace.settings else [],
        "settings": workspace.settings if workspace.settings else {},
        "limits": {
            "max_users": workspace.max_users,
            "max_projects": 10000,
            "max_storage_gb": 100,
            "max_attachments_per_item": 10,
            "max_attachment_size_mb": 100
        },
        "statistics": {
            "workspace_users": 0,  # Can be populated from service
            "active_projects": 0,  # Can be populated from service
            "enabled_modules": len(workspace.settings.get("iq_modules", [])) if workspace.settings else 0
        }
    }

    return handler.success_response(
        data=metadata,
        message="Workspace metadata retrieved successfully"
    )
