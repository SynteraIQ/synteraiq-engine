"""
FastAPI router for workflow definition authoring endpoints.

Provides API endpoints for creating, updating, publishing, and
managing workflow definitions with multi-tenant authorization.
"""

from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.schemas.workflow_definition_schemas import (
    CreateWorkflowDefinitionRequest,
    UpdateWorkflowDefinitionRequest,
    PublishWorkflowDefinitionRequest,
    WorkflowDefinitionResponse,
    WorkflowDefinitionListResponse,
    WorkflowDefinitionDetailResponse,
    ValidationResult,
    WorkflowError,
    WorkflowDefinitionStatus
)
from core_platform.services.workflow_authoring_service import WorkflowAuthoringService
from core_platform.services.workflow_execution_service import WorkflowExecutionService
from core_platform.entities.core.workflow_types import WorkflowDefinition
from api_gateway.dependencies import get_db_session, get_current_user, CurrentUser


router = APIRouter(
    prefix="/api/workflows/definitions",
    tags=["Workflow Definitions"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


def _convert_to_response(
    definition: WorkflowDefinition,
    user: CurrentUser,
    include_stats: bool = False
) -> WorkflowDefinitionResponse:
    """Convert entity to response model."""
    return WorkflowDefinitionResponse(
        id=definition.id,
        account_id=definition.account_id,
        workspace_id=definition.workspace_id,
        name=definition.name,
        slug=definition.slug,
        description=definition.description,
        version=definition.version,
        status=definition.status,
        schema_json=definition.schema_json,
        category=definition.category,
        tags=definition.tags,
        requires_dop=definition.requires_dop,
        sla_days=definition.sla_days,
        tat_hours=definition.tat_hours,
        approval_matrix=definition.approval_matrix,
        metadata=definition.meta_data,
        created_by=definition.created_by,
        updated_by=definition.updated_by,
        published_at=definition.published_at,
        published_by=definition.published_by,
        created_at=definition.created_at,
        updated_at=definition.updated_at,
        is_editable=(
            definition.status == WorkflowDefinitionStatus.DRAFT and
            (str(definition.created_by) == str(user.id) or user.role in ["Admin", "SPG"])
        ),
        can_publish=(
            definition.status == WorkflowDefinitionStatus.DRAFT and
            user.role in ["Admin", "SPG"]
        ),
        validation_status=None
    )


@router.post(
    "",
    response_model=WorkflowDefinitionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create workflow definition",
    description="Create a new workflow definition in draft status"
)
async def create_workflow_definition(
    request: CreateWorkflowDefinitionRequest,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowDefinitionResponse:
    """
    Create a new workflow definition.
    
    - Creates definition in DRAFT status
    - Validates schema structure
    - Generates slug from name
    - Scoped to user's account and workspace
    """
    service = WorkflowAuthoringService(session)
    
    try:
        definition, warnings = await service.create_workflow(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            name=request.name,
            description=request.description,
            schema_json=request.schema_json.dict(),
            created_by=current_user.id,
            category=request.category,
            tags=request.tags,
            metadata=request.metadata,
            requires_dop=request.requires_dop,
            sla_days=request.sla_days,
            tat_hours=request.tat_hours,
            approval_matrix=request.approval_matrix
        )
        
        response = _convert_to_response(definition, current_user)
        
        # Add warnings to validation_status if any
        if warnings:
            response.validation_status = f"Warnings: {', '.join(warnings)}"
        
        return response
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create workflow definition: {str(e)}"
        )


@router.put(
    "/{definition_id}",
    response_model=WorkflowDefinitionResponse,
    summary="Update workflow definition",
    description="Update a draft workflow definition"
)
async def update_workflow_definition(
    definition_id: UUID,
    request: UpdateWorkflowDefinitionRequest,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowDefinitionResponse:
    """
    Update a workflow definition.
    
    - Only DRAFT definitions can be updated
    - User must be owner or Admin/SPG
    - Schema validation performed if schema changed
    """
    service = WorkflowAuthoringService(session)
    
    # Get existing definition to check permissions
    existing = await service.repository.get(definition_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow definition {definition_id} not found"
        )
    
    # Check account access
    if existing.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow definition"
        )
    
    # Check edit permissions
    if existing.status != WorkflowDefinitionStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot update workflow in {existing.status} status"
        )
    
    if str(existing.created_by) != str(current_user.id) and current_user.role not in ["Admin", "SPG"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner or Admin/SPG can update this workflow"
        )
    
    try:
        update_data = request.dict(exclude_unset=True)
        
        # Convert schema to dict if present
        if "schema_json" in update_data and update_data["schema_json"]:
            update_data["schema_json"] = update_data["schema_json"].dict()
        
        definition, warnings = await service.update_workflow(
            definition_id=definition_id,
            updated_by=current_user.id,
            **update_data
        )
        
        response = _convert_to_response(definition, current_user)
        
        if warnings:
            response.validation_status = f"Warnings: {', '.join(warnings)}"
        
        return response
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update workflow definition: {str(e)}"
        )


@router.post(
    "/{definition_id}/publish",
    response_model=WorkflowDefinitionResponse,
    summary="Publish workflow definition",
    description="Publish a workflow definition to make it available for execution"
)
async def publish_workflow_definition(
    definition_id: UUID,
    request: PublishWorkflowDefinitionRequest,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowDefinitionResponse:
    """
    Publish a workflow definition.
    
    - Changes status from DRAFT to PUBLISHED
    - Only Admin/SPG roles can publish
    - Creates immutable version
    - Makes available for execution
    """
    # Check authorization - only Admin/SPG can publish
    if current_user.role not in ["Admin", "SPG"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admin or SPG roles can publish workflows"
        )
    
    service = WorkflowAuthoringService(session)
    
    # Get existing definition to check permissions
    existing = await service.repository.get(definition_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow definition {definition_id} not found"
        )
    
    # Check account access
    if existing.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow definition"
        )
    
    try:
        definition = await service.publish_workflow(
            definition_id=definition_id,
            published_by=current_user.id,
            new_version=request.version,
            publish_message=request.publish_message,
            force=request.force
        )
        
        return _convert_to_response(definition, current_user)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to publish workflow definition: {str(e)}"
        )


@router.get(
    "",
    response_model=WorkflowDefinitionListResponse,
    summary="List workflow definitions",
    description="List workflow definitions with filtering and pagination"
)
async def list_workflow_definitions(
    status: Optional[WorkflowDefinitionStatus] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    tags: Optional[List[str]] = Query(None, description="Filter by tags"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowDefinitionListResponse:
    """
    List workflow definitions.
    
    - Scoped to user's account
    - Optional filtering by workspace
    - Supports search and tag filtering
    - Paginated results
    """
    service = WorkflowAuthoringService(session)
    
    try:
        definitions, total, has_more = await service.list_workflows(
            account_id=current_user.account_id,
            workspace_id=workspace_id or current_user.workspace_id,
            status=status,
            category=category,
            tags=tags,
            search=search,
            page=page,
            page_size=page_size
        )
        
        items = [
            _convert_to_response(definition, current_user)
            for definition in definitions
        ]
        
        return WorkflowDefinitionListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_more=has_more
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list workflow definitions: {str(e)}"
        )


@router.get(
    "/{definition_id}",
    response_model=WorkflowDefinitionDetailResponse,
    summary="Get workflow definition",
    description="Get detailed workflow definition with version history"
)
async def get_workflow_definition(
    definition_id: UUID,
    include_versions: bool = Query(False, description="Include version history"),
    include_stats: bool = Query(False, description="Include usage statistics"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowDefinitionDetailResponse:
    """
    Get workflow definition details.
    
    - Returns complete definition
    - Optionally includes version history
    - Optionally includes usage statistics
    """
    service = WorkflowAuthoringService(session)
    
    definition = await service.repository.get(definition_id)
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow definition {definition_id} not found"
        )
    
    # Check account access
    if definition.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow definition"
        )
    
    response = WorkflowDefinitionDetailResponse(
        definition=_convert_to_response(definition, current_user, include_stats),
        versions=[],
        stats={}
    )
    
    # Add version history if requested
    if include_versions:
        # Get version history from repository
        versions = await service.repository.get_version_history(
            account_id=current_user.account_id,
            slug=definition.slug
        )
        response.versions = [
            {
                "version": v.version,
                "status": v.status.value,
                "created_at": v.created_at.isoformat(),
                "created_by": str(v.created_by),
                "published_at": v.published_at.isoformat() if v.published_at else None,
                "published_by": str(v.published_by) if v.published_by else None
            }
            for v in versions
        ]
    
    # Add usage stats if requested
    if include_stats:
        # Get stats from execution service
        exec_service = WorkflowExecutionService(session)
        run_repo = exec_service.run_repo
        
        # Get run statistics
        runs, total = await run_repo.list_runs_by_definition(
            definition_id=definition_id,
            limit=0  # Just get count
        )
        
        response.stats = {
            "total_runs": total,
            "active_runs": 0,  # Would need specific query
            "avg_completion_time_hours": 0,  # Would need aggregation
            "success_rate": 0  # Would need calculation
        }
    
    return response


@router.post(
    "/{definition_id}/validate",
    response_model=ValidationResult,
    summary="Validate workflow definition",
    description="Validate a workflow definition schema"
)
async def validate_workflow_definition(
    definition_id: UUID,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> ValidationResult:
    """
    Validate a workflow definition.
    
    - Performs schema validation
    - Checks for errors and warnings
    - Returns detailed validation results
    """
    service = WorkflowAuthoringService(session)
    
    definition = await service.repository.get(definition_id)
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow definition {definition_id} not found"
        )
    
    # Check account access
    if definition.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow definition"
        )
    
    validation_results = await service.validate_schema(definition.schema_json)
    
    errors = [r for r in validation_results if r.startswith("ERROR")]
    warnings = [r for r in validation_results if r.startswith("WARNING")]
    
    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings
    )


@router.post(
    "/{definition_id}/deprecate",
    response_model=WorkflowDefinitionResponse,
    summary="Deprecate workflow definition",
    description="Mark a workflow definition as deprecated"
)
async def deprecate_workflow_definition(
    definition_id: UUID,
    reason: str = Query(..., description="Reason for deprecation"),
    replacement_id: Optional[UUID] = Query(None, description="Replacement definition ID"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowDefinitionResponse:
    """
    Deprecate a workflow definition.
    
    - Changes status to DEPRECATED
    - Only Admin/SPG can deprecate
    - Optionally specify replacement
    """
    # Check authorization - only Admin/SPG can deprecate
    if current_user.role not in ["Admin", "SPG"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admin or SPG roles can deprecate workflows"
        )
    
    service = WorkflowAuthoringService(session)
    
    # Get existing definition
    existing = await service.repository.get(definition_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow definition {definition_id} not found"
        )
    
    # Check account access
    if existing.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow definition"
        )
    
    try:
        definition = await service.deprecate_workflow(
            definition_id=definition_id,
            deprecated_by=current_user.id,
            reason=reason,
            replacement_id=replacement_id
        )
        
        return _convert_to_response(definition, current_user)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to deprecate workflow definition: {str(e)}"
        )


@router.get(
    "/by-slug/{slug}",
    response_model=WorkflowDefinitionResponse,
    summary="Get workflow by slug",
    description="Get workflow definition by slug and optional version"
)
async def get_workflow_by_slug(
    slug: str,
    version: Optional[str] = Query(None, description="Specific version (latest if not specified)"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowDefinitionResponse:
    """
    Get workflow definition by slug.
    
    - Lookup by slug instead of ID
    - Optional version specification
    - Returns latest published if version not specified
    """
    service = WorkflowAuthoringService(session)
    
    definition = await service.get_workflow(
        account_id=current_user.account_id,
        slug=slug,
        version=version,
        workspace_id=workspace_id or current_user.workspace_id
    )
    
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow definition with slug '{slug}' not found"
        )
    
    return _convert_to_response(definition, current_user)


# Note: Exception handlers should be registered at the app level, not router level
# These are included for documentation purposes only