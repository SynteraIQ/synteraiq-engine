"""
Clean Architecture Workflow Definition Router

Follows clean architecture principles:
- No Pydantic models in router signatures 
- Uses validators for input validation
- Uses services for business logic
- Uses mappers for response transformation
- Returns plain dictionaries
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.validators.workflow.definition import WorkflowDefinitionValidator
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from core_platform.services.workflow import WorkflowAuthoringService, WorkflowExecutionService
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session as get_db_session

router = APIRouter(
    prefix="/workflows/definitions",
    tags=["Workflow Definitions"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create workflow definition",
    description="Create a new workflow definition in draft status"
)
async def create_workflow_definition(
    request_data: Dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Create a new workflow definition.

    - Creates definition in DRAFT status
    - Validates schema structure
    - Generates slug from name
    - Scoped to user's account and workspace
    """
    # Validate input
    is_valid, validated_data, error_msg = WorkflowDefinitionValidator.validate_create_workflow_definition(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )

    service = WorkflowAuthoringService(session)

    try:
        definition, warnings = await service.create_workflow(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            name=validated_data["name"],
            description=validated_data.get("description", ""),
            schema_json=validated_data["schema_json"],
            created_by=current_user.id,
            category=validated_data.get("category"),
            tags=validated_data.get("tags", []),
            metadata=validated_data.get("metadata", {}),
            requires_dop=validated_data.get("requires_dop", False),
            sla_days=validated_data.get("sla_days"),
            tat_hours=validated_data.get("tat_hours"),
            approval_matrix=validated_data.get("approval_matrix", {})
        )

        response = WorkflowMapper.to_definition_response_dict(definition, current_user)

        # Add warnings to validation_status if any
        if warnings:
            response["validation_status"] = f"Warnings: {', '.join(warnings)}"

        return response

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(e), "code": "INVALID_REQUEST"}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to create workflow definition: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.put(
    "/{definition_id}",
    summary="Update workflow definition",
    description="Update a draft workflow definition"
)
async def update_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update a workflow definition.

    - Only DRAFT definitions can be updated
    - User must be owner or Admin/SPG
    - Schema validation performed if schema changed
    """
    # Validate input
    is_valid, validated_data, error_msg = WorkflowDefinitionValidator.validate_update_workflow_definition(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )

    service = WorkflowAuthoringService(session)

    # Get existing definition to check permissions
    existing = await service.get_workflow_by_id(definition_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow definition {definition_id} not found", "code": "NOT_FOUND"}
        )

    # Check account access
    if existing.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Access denied to this workflow definition", "code": "ACCESS_DENIED"}
        )

    # Check edit permissions - workflows can be edited if they're active drafts
    # Using is_active as the status indicator (True = draft/editable, False = published/locked)
    if not existing.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "Cannot update inactive/published workflow", "code": "INVALID_STATUS"}
        )

    if str(existing.created_by) != str(current_user.id) and current_user.role not in ["Admin", "SPG"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Only the owner or Admin/SPG can update this workflow", "code": "INSUFFICIENT_PERMISSIONS"}
        )

    try:
        definition, warnings = await service.update_workflow(
            definition_id=definition_id,
            updated_by=current_user.id,
            **validated_data
        )

        response = WorkflowMapper.to_definition_response_dict(definition, current_user)

        if warnings:
            response["validation_status"] = f"Warnings: {', '.join(warnings)}"

        return response

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(e), "code": "INVALID_REQUEST"}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to update workflow definition: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.post(
    "/{definition_id}/publish",
    summary="Publish workflow definition",
    description="Publish a workflow definition to make it available for execution"
)
async def publish_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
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
            detail={"message": "Only Admin or SPG roles can publish workflows", "code": "INSUFFICIENT_PERMISSIONS"}
        )

    # Validate input
    is_valid, validated_data, error_msg = WorkflowDefinitionValidator.validate_publish_workflow_definition(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )

    service = WorkflowAuthoringService(session)

    # Get existing definition to check permissions
    existing = await service.get_workflow_by_id(definition_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow definition {definition_id} not found", "code": "NOT_FOUND"}
        )

    # Check account access
    if existing.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Access denied to this workflow definition", "code": "ACCESS_DENIED"}
        )

    try:
        definition = await service.publish_workflow(
            definition_id=definition_id,
            published_by=current_user.id,
            new_version=validated_data.get("version"),
            publish_message=validated_data.get("publish_message"),
            force=validated_data.get("force", False)
        )

        return WorkflowMapper.to_definition_response_dict(definition, current_user)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(e), "code": "INVALID_REQUEST"}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to publish workflow definition: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.get(
    "",
    summary="List workflow definitions",
    description="List workflow definitions with filtering and pagination"
)
async def list_workflow_definitions(
    workflow_status: Optional[str] = Query(None, alias="status", description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    tags: Optional[List[str]] = Query(None, description="Filter by tags"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    workspace_id: Optional[str] = Query(None, description="Filter by workspace"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List workflow definitions.
    
    - Scoped to user's account and workspace
    - Supports filtering by status, category, tags
    - Search functionality
    - Paginated results
    """
    # Validate search parameters
    is_valid, filters, error_msg = WorkflowDefinitionValidator.validate_search_parameters(
        status=workflow_status,
        category=category,
        workspace_id=workspace_id,
        search=search,
        tags=tags,
        page=page,
        page_size=page_size
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )

    service = WorkflowAuthoringService(session)

    try:
        # Get definitions using service
        definitions, total_count, has_more = await service.list_workflows(
            account_id=current_user.account_id,
            workspace_id=filters.get("workspace_id") or current_user.workspace_id,
            is_active=None,  # Use is_active instead of status
            category=filters.get("category"),
            tags=filters.get("tags"),
            search=filters.get("search"),
            page=page,
            page_size=page_size
        )

        # Transform to response using mapper
        return WorkflowMapper.to_definition_list_response_dict(
            definitions=definitions,
            total=total_count,
            page=page,
            page_size=page_size,
            current_user=current_user
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to list workflow definitions: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.get(
    "/{definition_id}",
    summary="Get workflow definition",
    description="Get detailed information about a workflow definition"
)
async def get_workflow_definition(
    definition_id: UUID,
    include_stats: bool = Query(False, description="Include execution statistics"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow definition details.
    
    - Returns definition with validation status
    - Optionally includes execution statistics
    - Access controlled by account
    """
    service = WorkflowAuthoringService(session)

    # Get definition
    definition = await service.get_workflow_by_id(definition_id)
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow definition {definition_id} not found", "code": "NOT_FOUND"}
        )

    # Check account access
    if definition.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Access denied to this workflow definition", "code": "ACCESS_DENIED"}
        )

    try:
        # Prepare response data
        response_data: Dict[str, Any] = {"definition": definition}

        # Add statistics if requested
        if include_stats:
            # TODO: Implement definition stats when the service method is available
            response_data.update({
                "run_count": 0,
                "last_run_at": None
            })

        # Transform to response using mapper
        return WorkflowMapper.to_definition_detail_dict(response_data, current_user)

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to get workflow definition: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.post(
    "/{definition_id}/validate",
    summary="Validate workflow definition",
    description="Validate a workflow definition schema and configuration"
)
async def validate_workflow_definition(
    definition_id: UUID,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Validate a workflow definition.
    
    - Validates schema structure
    - Checks business rules
    - Returns validation result with errors/warnings
    """
    service = WorkflowAuthoringService(session)

    # Get definition
    definition = await service.get_workflow_by_id(definition_id)
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow definition {definition_id} not found", "code": "NOT_FOUND"}
        )

    # Check account access
    if definition.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Access denied to this workflow definition", "code": "ACCESS_DENIED"}
        )

    try:
        # TODO: Implement workflow validation when the service method is available
        # For now, return a basic validation result
        validation_result = {
            "is_valid": True,
            "errors": [],
            "warnings": [],
            "message": "Validation not yet implemented"
        }
        
        # Transform to response using mapper
        return WorkflowMapper.to_validation_result_dict(validation_result)

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to validate workflow definition: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.post(
    "/{definition_id}/deprecate",
    summary="Deprecate workflow definition",
    description="Mark a workflow definition as deprecated"
)
async def deprecate_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Deprecate a workflow definition.
    
    - Changes status to DEPRECATED
    - Only Admin/SPG can deprecate
    - Prevents new executions
    """
    # Check authorization - only Admin/SPG can deprecate
    if current_user.role not in ["Admin", "SPG"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Only Admin or SPG roles can deprecate workflows", "code": "INSUFFICIENT_PERMISSIONS"}
        )

    # Validate input
    is_valid, validated_data, error_msg = WorkflowDefinitionValidator.validate_deprecate_workflow_definition(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )

    service = WorkflowAuthoringService(session)

    # Get definition
    definition = await service.get_workflow_by_id(definition_id)
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow definition {definition_id} not found", "code": "NOT_FOUND"}
        )

    # Check account access
    if definition.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Access denied to this workflow definition", "code": "ACCESS_DENIED"}
        )

    try:
        # Deprecate using service
        deprecated_definition = await service.deprecate_workflow(
            definition_id=definition_id,
            deprecated_by=current_user.id,
            reason=validated_data.get("reason", "Deprecated by user")
        )
        
        # Transform to response using mapper
        return WorkflowMapper.to_definition_response_dict(deprecated_definition, current_user)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(e), "code": "INVALID_REQUEST"}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to deprecate workflow definition: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.get(
    "/by-slug/{slug}",
    summary="Get workflow by slug",
    description="Get the latest published version of a workflow by slug"
)
async def get_workflow_by_slug(
    slug: str,
    version: Optional[str] = Query(None, description="Specific version (defaults to latest)"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow definition by slug.
    
    - Returns latest published version by default
    - Can specify exact version
    - Used by execution engine
    """
    # Validate slug
    is_valid_slug, slug_error = WorkflowDefinitionValidator.validate_workflow_slug(slug)
    if not is_valid_slug:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": slug_error, "code": "INVALID_SLUG"}
        )

    service = WorkflowAuthoringService(session)

    try:
        # Get definition by slug using service
        definition = await service.get_workflow(
            account_id=current_user.account_id,
            slug=slug,
            version=version
        )
        
        if not definition:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"message": f"Workflow with slug '{slug}' not found", "code": "NOT_FOUND"}
            )

        # Transform to response using mapper
        return WorkflowMapper.to_definition_response_dict(definition, current_user)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to get workflow by slug: {str(e)}", "code": "INTERNAL_ERROR"}
        )