"""
CapEx Proposal Router - Migrated to ServiceHandler

Migrated from UnifiedHandler to ServiceHandler for:
- Better error handling
- Cleaner service integration
- Following established patterns
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Body, File, UploadFile, Form, Response, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
from core_platform.exceptions import BusinessException, ResourceNotFoundException
from api_gateway.validators.finance.capex import ProposalValidator
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from api_gateway.mappers.finance.capex.attachment import AttachmentMapper
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams,
    SearchParams,
    PaginationMeta
)
from core_platform.services.finance.capex.proposal_search_service import ProposalSearchService

from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.finance.capex.attachment_service import AttachmentService
from core_platform.services.workflow.execution.submission_service import WorkflowSubmissionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/playbooks/{playbook_slug}/proposals", tags=["Proposals"])


# ============================================================================
# Helper Functions for Consistent Transformation
# ============================================================================
def transform_proposal_entity_to_response(entity: Any) -> Dict[str, Any]:
    """
    Transform a single proposal entity to response format using mapper.
    Ensures consistency between get, list, and search endpoints.
    """
    if entity is None:
        return None

    # Check if it's already enriched data (dict with 'proposal' key) or raw entity
    if isinstance(entity, dict) and 'proposal' in entity:
        # Already enriched from service - use directly
        response = CapExProposalMapper.to_list_item_response(entity)
    else:
        # Raw entity - need to create enriched data structure for dual value pattern
        enriched_data = {
            'proposal': entity,
            'department_name': getattr(entity, 'department_entity', {}).get('name', '') if hasattr(entity, 'department_entity') else '',
            'workspace_name': getattr(entity, 'workspace_name', None),
            'aop_project_name': None,
            'workflow_progress': None,
            'submitter_name': '',
            'approver_name': None
        }
        response = CapExProposalMapper.to_list_item_response(enriched_data)

    # Convert to dict if it's a Pydantic model
    if hasattr(response, 'model_dump'):
        response_dict = response.model_dump()
        # Remove response metadata that shouldn't be in individual items
        for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
            response_dict.pop(field, None)
        return response_dict

    return response


def transform_proposal_entities_to_response(entities: List[Any]) -> List[Dict[str, Any]]:
    """
    Transform multiple proposal entities to response format using mapper.
    Ensures consistency between list and search endpoints.
    """
    transformed_items = []

    for entity in entities:
        transformed = transform_proposal_entity_to_response(entity)
        if transformed:
            transformed_items.append(transformed)

    return transformed_items


def ensure_json_serializable(obj):
    """Ensure an object is JSON serializable by converting SQLAlchemy objects to dicts"""
    if obj is None:
        return None
    elif hasattr(obj, '__dict__'):
        # Convert SQLAlchemy objects to dict
        # Filter out SQLAlchemy internal attributes
        filtered_dict = {}
        for key, value in obj.__dict__.items():
            if not key.startswith('_'):
                filtered_dict[key] = ensure_json_serializable(value)
        return filtered_dict
    elif isinstance(obj, dict):
        return {k: ensure_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [ensure_json_serializable(item) for item in obj]
    elif isinstance(obj, (str, int, float, bool)):
        return obj
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif hasattr(obj, '__class__') and obj.__class__.__name__ in ['Table', 'MetaData', 'Column', 'Engine', 'Session', 'Query']:
        # Skip SQLAlchemy schema objects
        return None
    elif hasattr(obj, 'isoformat'):  # Handle date/datetime objects
        return obj.isoformat()
    elif hasattr(obj, '__str__'):  # Handle objects with string representation
        return str(obj)
    else:
        # For any other type, convert to string
        return str(obj)


# ============================================================================
# List Proposals (DEPRECATED - use GET /search instead)
# ============================================================================
@router.get("", deprecated=True)
async def list_proposals(
    workspace_id: Optional[str] = Query(None, description="Filter by workspace (None = account-level, requires admin)"),
    playbook_id: Optional[UUID] = Query(None, description="Filter by playbook"),
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List proposals with filters and pagination."""

    # Validate optional playbook_id filter
    if playbook_id:
        from api_gateway.validators.playbook_validator import validate_playbook
        await validate_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id,
            session=session,
            require_active=False  # Allow filtering by inactive playbooks
        )

    handler = ServiceHandler(session, current_user)

    # RBAC: Determine workspace scope
    rbac = RBACAccessMiddleware(session)

    # Parse workspace_id - handle string "None" from frontend
    parsed_workspace_id: Optional[UUID] = None
    if workspace_id and workspace_id.lower() != "none":
        try:
            parsed_workspace_id = UUID(workspace_id)
        except (ValueError, AttributeError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Invalid workspace_id format", "code": "INVALID_WORKSPACE_ID"}
            )

    # For non-admin users: Auto-determine workspace from their memberships
    is_admin = await rbac.is_user_admin(current_user.id)
    if not is_admin and parsed_workspace_id is None:
        # Get user's accessible workspaces
        user_workspaces = await rbac.get_user_accessible_workspaces(current_user.id)
        if len(user_workspaces) == 1:
            # User has exactly one workspace - use it automatically
            parsed_workspace_id = user_workspaces[0]
        elif len(user_workspaces) > 1:
            # User has multiple workspaces - require explicit selection
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Please select a workspace",
                    "code": "WORKSPACE_REQUIRED",
                    "workspaces": [str(w) for w in user_workspaces]
                }
            )
        else:
            # User has no workspaces - deny access
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: You are not a member of any workspace"
            )

    # Validate workspace access
    await rbac.validate_workspace_access(
        user_id=current_user.id,
        workspace_id=parsed_workspace_id
    )

    # Use pagination params properties
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="list_proposals",
        account_id=current_user.account_id,
        workspace_id=parsed_workspace_id,  # Parsed and validated
        playbook_id=playbook_id,  # NEW: Optional playbook filter
        status=status_filter,
        category=category,
        priority=priority,
        search_term=search.search,
        search_fields=search.search_fields,
        limit=pagination.limit,
        offset=pagination.offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )

    # Transform using common helper for consistency
    items = transform_proposal_entities_to_response(service_result.data.get("items", []))

    total = service_result.data.get("total", 0)

    # Use standardized PaginationMeta
    pagination_meta = PaginationMeta.from_request(
        page=pagination.page,
        page_size=pagination.page_size,
        total=total
    )

    # Build filters applied dict for transparency
    filters_applied = {}
    if status_filter:
        filters_applied["status"] = status_filter
    if category:
        filters_applied["category"] = category
    if priority:
        filters_applied["priority"] = priority
    if search.search:
        filters_applied["search"] = search.search

    # Include filters in meta if any were applied
    meta_dict = {
        "pagination": pagination_meta.model_dump()
    }
    if filters_applied:
        meta_dict["filters_applied"] = filters_applied

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} proposals",
        meta=meta_dict
    )


# ============================================================================
# Search Proposals (GET) - Slug-based routing
# ============================================================================
@router.get("/search")
async def search_proposals_get(
    ctx: ResolvedContext = Depends(resolve_context),
    # Text search
    search: Optional[str] = Query(None, description="Search in proposal title, description"),
    # Filters
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    # Amount range
    amount_min: Optional[float] = Query(None, description="Minimum amount"),
    amount_max: Optional[float] = Query(None, description="Maximum amount"),
    # Date range
    date_from: Optional[datetime] = Query(None, description="Filter proposals from date"),
    date_to: Optional[datetime] = Query(None, description="Filter proposals to date"),
    # Sorting
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    # Pagination
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    # Dependencies
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search proposals with query parameters.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/search
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    # Use service to build search request - no business logic in router
    search_req = ProposalSearchService.build_search_request_from_params(
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,  # From resolved context
        search=search,
        status=status,
        priority=priority,
        department_id=department_id,
        amount_min=amount_min,
        amount_max=amount_max,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size
    )

    # Execute search
    search_service = ProposalSearchService(session)
    service_result = await search_service.search(search_req)

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )

    # Transform results using common helper
    items = transform_proposal_entities_to_response(service_result.data.get("items", []))

    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} proposals matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total_count", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            },
            "search": {
                "term": search,
                "filters": search_req.filters
            }
        }
    )


# ============================================================================
# Search Proposals (POST) - DEPRECATED - use GET /search instead
# ============================================================================
@router.post("/search", deprecated=True)
async def search_proposals(
    search_request: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search proposals with advanced filtering and text search.

    Request body example:
    {
        "search_term": "budget",
        "filters": {
            "status": "approved",
            "priority": "high",
            "amount": {"gte": 10000, "lte": 50000}
        },
        "sort_by": "created_at",
        "sort_order": "desc",
        "page": 1,
        "page_size": 20
    }
    """

    handler = ServiceHandler(session, current_user)

    # Use service to build search request - no business logic in router
    search_req = ProposalSearchService.build_search_request_from_body(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search_body=search_request
    )

    # Execute search
    search_service = ProposalSearchService(session)
    service_result = await search_service.search(search_req)

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )

    # Transform results using common helper
    items = transform_proposal_entities_to_response(service_result.data.get("items", []))

    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} proposals matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total_count", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            },
            "search": {
                "term": search_request.get("search_term"),
                "filters": search_request.get("filters", {})
            }
        }
    )


# ============================================================================
# Get Search Metadata - DEPRECATED - not used by frontend
# ============================================================================
@router.get("/search/metadata", deprecated=True)
async def get_proposal_search_metadata(
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get search metadata for proposals.

    Returns available filter options, field mappings, and statistics
    that can be used to build search interfaces.
    """

    handler = ServiceHandler(session, current_user)

    # Get metadata from search service
    search_service = ProposalSearchService(session)
    service_result = await search_service.get_search_metadata(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "METADATA_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Search metadata retrieved successfully",
        meta={
            "generated_at": datetime.now().isoformat(),
            "workspace_id": str(current_user.workspace_id)
        }
    )


# ============================================================================
# Get Single Proposal - Slug-based routing
# ============================================================================
@router.get("/{proposal_id}")
async def get_proposal(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get detailed proposal information.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="get_proposal_with_result",
        proposal_id=proposal_id,
        workspace_id=ctx.workspace_id,  # From resolved context
        account_id=current_user.account_id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Proposal {proposal_id} not found",
                code="PROPOSAL_NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "GET_ERROR"
            )

    # Transform using common helper for consistency
    transformed_data = transform_proposal_entity_to_response(service_result.data)

    return handler.success_response(
        data=transformed_data,
        message="Proposal retrieved successfully"
    )


# ============================================================================
# Create Proposal (Multipart Form Data) - Slug-based routing
# ============================================================================
@router.post("")
async def create_proposal(
    ctx: ResolvedContext = Depends(resolve_context),
    # Frontend sends data as JSON string in 'data' field
    data: Optional[str] = Form(default=None),
    # File uploads - frontend sends as 'files'
    files: List[UploadFile] = File(default=[]),
    # Authorization and dependencies
    _: bool = Depends(PermissionChecker("capex.proposal.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Create a new CapEx proposal with optional file attachments.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals
    Playbook and workspace context automatically resolved from URL.

    This endpoint accepts multipart/form-data with:
    - 'data' field: JSON string containing proposal data
    - 'files' field: Optional file attachments (multiple files supported)

    Files are automatically processed and attached to the created proposal.
    """

    handler = ServiceHandler(session, current_user)

    # Parse request data from JSON data field
    if not data:
        handler.error_response(
            message="Missing 'data' field with proposal information",
            code="MISSING_DATA_FIELD",
            status_code=400
        )

    try:
        import json
        request_data = json.loads(data)
        logger.info("Parsed proposal data from JSON 'data' field")
    except json.JSONDecodeError as e:
        handler.error_response(
            message=f"Invalid JSON in 'data' field: {str(e)}",
            code="INVALID_JSON_DATA",
            status_code=400
        )

    # Validate request data
    is_valid, validated_data, error_message = ProposalValidator.validate_creation(request_data)

    if not is_valid:
        handler.error_response(
            message=error_message,
            code="VALIDATION_ERROR",
            status_code=400
        )

    # Add required fields for service
    validated_data["workspace_id"] = ctx.workspace_id  # From resolved context
    validated_data["created_by"] = current_user.id
    validated_data["account_id"] = current_user.account_id
    validated_data["playbook_id"] = ctx.playbook_id  # From resolved context

    # Ensure amount is a Decimal
    if "amount" in validated_data:
        from decimal import Decimal
        validated_data["amount"] = Decimal(str(validated_data["amount"]))

    # Execute proposal creation with service
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="create_proposal_data",
        data=validated_data
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
        )

    # Get the created proposal ID
    proposal_id = service_result.data.get("proposal", {}).get("id")
    if not proposal_id:
        handler.error_response(
            message="Failed to get created proposal ID",
            code="PROPOSAL_ID_MISSING"
        )

    # Note: Transaction is automatically managed by ServiceHandler
    # The proposal creation is already committed when service returns
    logger.info(f"Proposal created with ID: {proposal_id}")

    # Handle file attachments if provided
    uploaded_attachments = []
    if files and len(files) > 0:
        for attachment in files:
            if attachment.filename:
                # Validate file
                content = await attachment.read()
                if len(content) > 10 * 1024 * 1024:  # 10MB limit
                    handler.error_response(
                        message=f"File {attachment.filename} exceeds 10MB limit",
                        code="FILE_TOO_LARGE",
                        status_code=400
                    )

                # Reset file position
                await attachment.seek(0)

                # Upload attachment
                attachment_result = await handler.execute_service(
                    service_class=AttachmentService,
                    method_name="upload_attachment",
                    file=attachment,
                    proposal_id=proposal_id,
                    uploaded_by=current_user.id,
                    account_id=current_user.account_id,
                    workspace_id=ctx.workspace_id,  # From resolved context
                    description=f"Proposal creation upload: {attachment.filename}",
                    attachment_type="other"
                )

                if attachment_result.success:
                    # Convert attachment entity to dictionary to avoid JSON serialization issues
                    attachment_dict = AttachmentMapper.to_attachment_dict(attachment_result.data)
                    uploaded_attachments.append(ensure_json_serializable(attachment_dict))
                else:
                    # Log error but don't fail the entire request
                    logger.warning(f"Failed to upload attachment {attachment.filename}: {attachment_result.message}")

    # Transform using consistent mapper
    if service_result.success:
        # Service returns a dict with 'proposal' key containing the proposal data
        proposal_data = service_result.data.get("proposal", {})
        # The proposal data is already a dict, no need to transform from entity
        response_data = {
            "proposal": proposal_data
        }
    else:
        # If service failed, create minimal response
        response_data = {"proposal": {}}

    # Add attachment information to response
    if uploaded_attachments:
        response_data["attachments"] = uploaded_attachments

    # Create final response and ensure JSON serialization
    final_response = {
        "success": True,
        "data": ensure_json_serializable(response_data),
        "message": f"Proposal created successfully with {len(uploaded_attachments)} attachment(s)",
        "timestamp": datetime.now().isoformat()
    }

    try:
        json_content = json.dumps(final_response)
        return Response(
            content=json_content,
            status_code=201,
            media_type="application/json"
        )
    except TypeError as e:
        logger.error(f"JSON serialization error: {e}")
        logger.error(f"Final response structure: {type(final_response)}")
        logger.error(f"Data structure: {type(final_response['data'])}")
        # Fallback: create a minimal response
        fallback_response = {
            "success": True,
            "data": {"proposal": {"id": str(proposal_id) if proposal_id else "unknown"}},
            "message": f"Proposal created successfully with {len(uploaded_attachments)} attachment(s)",
            "timestamp": datetime.now().isoformat()
        }
        return Response(
            content=json.dumps(fallback_response),
            status_code=201,
            media_type="application/json"
        )


# ============================================================================
# Update Proposal - Slug-based routing
# ============================================================================
@router.patch("/{proposal_id}")
async def update_proposal(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.proposal.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update proposal details.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    # Validate update data
    is_valid, validated_data, error_msg = ProposalValidator.validate_update(request_body)

    if not is_valid:
        handler.error_response(
            message=error_msg,
            code="VALIDATION_ERROR",
            status_code=400
        )

    # Prevent playbook_id changes (business rule: immutable after creation)
    if "playbook_id" in validated_data:
        handler.error_response(
            message="playbook_id cannot be changed after proposal creation",
            code="PLAYBOOK_IMMUTABLE",
            status_code=400
        )

    # Execute with service
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="update_proposal",
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        **validated_data
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Proposal {proposal_id} not found",
                code="PROPOSAL_NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "UPDATE_ERROR"
            )

    # Transform using common helper for consistency
    transformed_data = transform_proposal_entity_to_response(service_result.data)

    return handler.success_response(
        data=transformed_data,
        message="Proposal updated successfully"
    )


# ============================================================================
# Delete Proposal - Slug-based routing
# ============================================================================
@router.delete("/{proposal_id}")
async def delete_proposal(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.proposal.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Soft delete a proposal.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    # Execute with service
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="delete_proposal",
        proposal_id=proposal_id,
        deleted_by=current_user.id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Proposal {proposal_id} not found",
                code="PROPOSAL_NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "DELETE_ERROR"
            )

    return handler.success_response(
        message="Proposal deleted successfully"
    )


# ============================================================================
# Submit Proposal for Approval - Slug-based routing
# ============================================================================
@router.post("/{proposal_id}/submit")
async def submit_proposal(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    submission_data: Dict[str, Any] = Body({}),
    _: bool = Depends(PermissionChecker("capex.proposal.submit")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Submit a proposal for approval workflow.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}/submit
    Playbook and workspace context automatically resolved from URL.

    This will:
    1. Update proposal status to 'pending_approval'
    2. Automatically trigger the workflow assigned to this proposal
    3. Start workflow execution via Temporal
    """

    handler = ServiceHandler(session, current_user)

    # Step 1: Get proposal to find its workflow
    from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
    proposal_repo = CapExProposalRepository(session)
    proposal = await proposal_repo.get_by_id(proposal_id)

    if not proposal:
        handler.error_response(
            message="Proposal not found",
            code="PROPOSAL_NOT_FOUND"
        )

    # Step 2: Update proposal status
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="update_proposal_status",
        proposal_id=proposal_id,
        status="pending_approval"
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code="SUBMIT_ERROR"
        )

    # Step 3: Resolve and trigger workflow
    # If external cross-util, workflow will include cross-util steps BEFORE approval steps
    workflow_run_id = None
    workflow_id = getattr(proposal, 'workflow_definition_id', None)

    # If no workflow_id, dynamically resolve workflow based on proposal details
    if not workflow_id:
        logger.info(f"No workflow_id found, dynamically resolving workflow for proposal {proposal_id}")

        from core_platform.services.finance.capex.workflow_resolution_service import WorkflowResolutionService

        # Create CrossUtilizationRequest FIRST if cross-util needed (internal or external)
        cross_util_request_id = None

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"🔍 CROSS-UTIL CHECK\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Proposal ID: {proposal.id}\n"
            f"Proposal Name: {proposal.name}\n"
            f"Cross-Util Type: {proposal.cross_util_type}\n"
            f"Department ID: {proposal.department_id}\n"
            f"Amount: ₹{proposal.amount:,.2f}\n"
            f"Submission Data Keys: {list(submission_data.keys())}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        if proposal.cross_util_type == 'internal':
            logger.info(
                f"┌─────────────────────────────────────────────────────────┐\n"
                f"│ 🔄 INTERNAL CROSS-UTILIZATION REQUEST CREATION          │\n"
                f"└─────────────────────────────────────────────────────────┘"
            )

            from core_platform.entities.finance.cross_utilization_request import CrossUtilizationRequest
            from uuid import uuid4
            from decimal import Decimal
            from core_platform.services.finance.capex.helpers.budget_check_helper import BudgetCheckHelper
            from core_platform.services.finance.cross_utilization_service import CrossUtilizationService

            # Calculate shortfall
            logger.info(f"  Step 1: Calculating budget shortfall...")
            budget_checker = BudgetCheckHelper(session)
            budget_status = await budget_checker.check_proposal_budget(proposal.id)
            logger.info(
                f"  ✓ Budget Check Complete:\n"
                f"    - Required: ₹{budget_status.required:,.2f}\n"
                f"    - Available: ₹{budget_status.available:,.2f}\n"
                f"    - Shortfall: ₹{budget_status.shortfall:,.2f}"
            )

            # Get initiator selections from submission
            initiator_selections = submission_data.get('cross_util_initiator_selections', [])

            logger.info(
                f"  Step 2: Processing initiator selections\n"
                f"    - Selections count: {len(initiator_selections)}\n"
                f"    - Selections data: {initiator_selections}"
            )

            # Create cross-util request
            logger.info(f"  Step 3: Creating CrossUtilizationRequest entity...")
            cross_util_request = CrossUtilizationRequest(
                id=uuid4(),
                account_id=current_user.account_id,
                workspace_id=proposal.workspace_id,
                playbook_id=proposal.playbook_id,
                triggering_entity_type='CapExProposal',
                triggering_entity_id=proposal.id,
                requesting_entity_type='Department',
                requesting_entity_id=proposal.department_id,
                type='internal',
                requested_amount=budget_status.shortfall,
                total_allocated=Decimal('0.00'),
                status='draft',
                justification=f"Internal cross-utilization for proposal: {proposal.name} (Shortfall: ₹{budget_status.shortfall:,.0f})",
                initiated_by=current_user.id
            )

            session.add(cross_util_request)
            await session.flush()
            cross_util_request_id = cross_util_request.id

            logger.info(
                f"  ✓ CrossUtilizationRequest Created:\n"
                f"    - Request ID: {cross_util_request_id}\n"
                f"    - Type: internal\n"
                f"    - Requested Amount: ₹{budget_status.shortfall:,.2f}\n"
                f"    - Status: draft"
            )

            # Create allocations from initiator's selections
            if initiator_selections and len(initiator_selections) > 0:
                logger.info(f"  Step 4: Creating allocations from initiator selections...")

                cross_util_service = CrossUtilizationService(session)

                project_allocations = [
                    {
                        'aop_project_id': sel['project_id'],
                        'allocated_amount': sel['amount']
                    }
                    for sel in initiator_selections
                ]

                logger.info(f"    - Converting {len(project_allocations)} selections to allocations")

                alloc_result = await cross_util_service.allocate_from_projects(
                    request_id=cross_util_request_id,
                    account_id=current_user.account_id,
                    project_allocations=project_allocations,
                    allocated_by=current_user.id
                )

                cross_util_request.status = 'submitted'

                logger.info(
                    f"  ✓ Allocations Created:\n"
                    f"    - Total Allocated: ₹{alloc_result.data.get('total_allocated', 0):,.2f}\n"
                    f"    - Allocations Count: {alloc_result.data.get('allocations_count', 0)}\n"
                    f"    - Request Status: submitted"
                )

                logger.info(
                    f"┌─────────────────────────────────────────────────────────┐\n"
                    f"│ ✅ INTERNAL CROSS-UTIL REQUEST CREATED SUCCESSFULLY     │\n"
                    f"├─────────────────────────────────────────────────────────┤\n"
                    f"│ Request ID: {cross_util_request_id}                     │\n"
                    f"│ Shortfall: ₹{budget_status.shortfall:,.2f}              │\n"
                    f"│ Selections: {len(initiator_selections)}                 │\n"
                    f"│ Status: submitted                                        │\n"
                    f"└─────────────────────────────────────────────────────────┘"
                )
            else:
                logger.warning(
                    f"  ⚠️  WARNING: No initiator selections provided\n"
                    f"    - Expected: cross_util_initiator_selections in submission_data\n"
                    f"    - Received: {submission_data.get('cross_util_initiator_selections')}\n"
                    f"    - Cross-util request created but no allocations"
                )

        elif proposal.cross_util_type == 'external':
            logger.info(f"🔄 Creating CrossUtilizationRequest BEFORE workflow for external cross-util")

            from core_platform.entities.finance.cross_utilization_request import CrossUtilizationRequest
            from uuid import uuid4
            from decimal import Decimal
            from core_platform.services.finance.capex.helpers.budget_check_helper import BudgetCheckHelper

            # Calculate the actual shortfall (what's needed beyond available budget)
            budget_checker = BudgetCheckHelper(session)
            budget_status = await budget_checker.check_proposal_budget(proposal.id)

            logger.info(
                f"💰 Budget check for cross-util: "
                f"Required={budget_status.required}, "
                f"Available={budget_status.available}, "
                f"Shortfall={budget_status.shortfall}"
            )

            cross_util_request = CrossUtilizationRequest(
                id=uuid4(),
                account_id=current_user.account_id,
                workspace_id=None,  # External cross-util is account-level
                playbook_id=proposal.playbook_id,

                # Link to proposal
                triggering_entity_type='CapExProposal',
                triggering_entity_id=proposal.id,

                # Link to department
                requesting_entity_type='Department',
                requesting_entity_id=proposal.department_id,

                # Type and amounts - Use the calculated SHORTFALL, not full amount
                type='external',
                requested_amount=budget_status.shortfall,  # Only request what's not available
                total_allocated=Decimal('0.00'),

                # Status
                status='draft',

                # Metadata
                justification=f"External cross-utilization for proposal: {proposal.name} (Shortfall: ₹{budget_status.shortfall:,.0f})",
                initiated_by=current_user.id
            )

            session.add(cross_util_request)
            await session.flush()
            cross_util_request_id = cross_util_request.id
            logger.info(f"✅ Created CrossUtilizationRequest: {cross_util_request_id} for shortfall amount: ₹{budget_status.shortfall:,.0f}")

        resolution_service = WorkflowResolutionService(session)

        try:
            # Resolve workflow definition dynamically
            # This will include cross-util steps if needed
            logger.info(f"🔍 Step 1: Resolving workflow for proposal {proposal_id}...")
            logger.info(f"   Proposal: amount={proposal.amount}, category={proposal.category}, cross_util={proposal.cross_util_type}")
            logger.info(f"   Account: {current_user.account_id}, Workspace: {proposal.workspace_id}")

            workflow_def = await resolution_service.resolve_workflow_for_proposal(proposal)

            logger.info(f"✅ Step 2: Workflow resolved successfully!")
            logger.info(f"   Matched Matrix: {workflow_def.get('matched_matrix_name', 'N/A')}")
            logger.info(f"   Approval Steps: {len([s for s in workflow_def.get('steps', []) if s.get('type') == 'approval'])}")

            # Log each approval step detail
            for step in workflow_def.get('steps', []):
                if step.get('type') == 'approval':
                    logger.info(f"   - Level {step.get('level_order')}: {step.get('business_role_code')} → {len(step.get('approver_user_ids', []))} approver(s)")
                    for email in step.get('approver_emails', []):
                        logger.info(f"     • {email}")

            # Create workflow definition entity for resolved workflow
            logger.info(f"🔨 Step 3: Creating workflow definition entity...")

            from core_platform.entities.workflow.workflow_definition import WorkflowDefinition
            from uuid import uuid4

            # Determine workspace_id - use current_user's workspace or proposal's workspace
            workflow_workspace_id = None
            if current_user.workspace_id:
                workflow_workspace_id = str(current_user.workspace_id)
            elif proposal.workspace_id:
                workflow_workspace_id = str(proposal.workspace_id)

            logger.info(f"   Workflow workspace_id: {workflow_workspace_id or 'Account-level (no workspace)'}")

            # Create a WorkflowDefinition entity
            workflow_definition = WorkflowDefinition(
                id=uuid4(),
                name=f"Approval: {proposal.name}",
                workflow_type='capex_approval',
                domain='finance',
                entity_type='capex_proposal',
                definition=workflow_def,
                is_active=True,
                account_id=str(current_user.account_id),
                workspace_id=workflow_workspace_id,
                created_by=current_user.id
            )

            session.add(workflow_definition)
            await session.flush()

            workflow_id = workflow_definition.id
            logger.info(f"✅ Workflow definition created: {workflow_id}")

            # Store workflow_id in proposal
            proposal.workflow_definition_id = workflow_id
            proposal.workflow_metadata = {
                'resolved_workflow': workflow_def,
                'resolved_at': datetime.utcnow().isoformat(),
                'resolved_by': str(current_user.id)
            }
            await session.flush()
            logger.info(f"✅ Workflow definition stored in proposal")

            logger.info(f"🚀 Step 4: Will execute workflow via Temporal...")

        except BusinessException as e:
            logger.error(f"Workflow resolution failed: {e}")

            # Handle specific error codes - raise HTTPException for proper status code
            error_code = getattr(e, 'code', 'WORKFLOW_RESOLUTION_FAILED')

            if error_code == "NO_APPROVAL_MATRIX":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "code": "NO_APPROVAL_MATRIX",
                        "message": str(e),
                        "errors": {
                            "proposal_amount": float(proposal.amount),
                            "proposal_category": proposal.category,
                            "workspace_id": str(proposal.workspace_id) if proposal.workspace_id else None,
                            "suggestion": "Please configure an approval matrix for this workspace before submitting proposals."
                        }
                    }
                )
            elif error_code == "NO_APPROVAL_CHAIN":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "code": "NO_APPROVAL_CHAIN",
                        "message": str(e),
                        "errors": {
                            "suggestion": "Please configure approval levels for the matched approval matrix."
                        }
                    }
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "code": "WORKFLOW_RESOLUTION_FAILED",
                        "message": f"Failed to resolve workflow: {str(e)}"
                    }
                )

    # If workflow_id exists, execute it
    from core_platform.services.workflow.execution.workflow_executor import WorkflowExecutor

    executor = WorkflowExecutor(session)
    amount_value = getattr(proposal, 'amount', 0)

    logger.info(f"📦 Executing workflow: {workflow_id}")

    workflow_result = await executor.execute_workflow(
        workflow_id=workflow_id,
        entity_type="capex_proposal",  # Changed from "proposal" to match workflow expectations
        entity_id=proposal_id,
        inputs={
            "submitter_id": str(current_user.id),
            "submitter_email": current_user.email,
            "amount": float(amount_value) if amount_value else 0,
            **submission_data
        },
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id or current_user.account_id,  # Fallback to account_id
        started_by=current_user.id
    )

    if workflow_result.success:
        workflow_run_id = workflow_result.data.get("workflow_run_id")
        logger.info(f"✅ Workflow execution SUCCESS: workflow_run_id={workflow_run_id}")

        # CRITICAL: Save workflow_run_id to proposal so it can be retrieved later
        if workflow_run_id:
            proposal.workflow_run_id = workflow_run_id
            await session.flush()

            # CrossUtilizationRequest already created above before workflow resolution

            await session.commit()
            logger.info(f"✅ Saved workflow_run_id to proposal: {proposal_id}")
    else:
        logger.warning(
            f"❌ Workflow execution FAILED for proposal {proposal_id}: {workflow_result.message}"
        )

    return handler.success_response(
        data={
            "proposal_id": str(proposal_id),
            "workflow_run_id": workflow_run_id,
            "status": "pending_approval",
            "workflow_triggered": workflow_run_id is not None
        },
        message="Proposal submitted for approval"
    )

# ============================================================================
# Upload Attachment - DEPRECATED - attachments uploaded via POST /proposals
# ============================================================================
@router.post("/{proposal_id}/attachments", deprecated=True)
async def upload_attachment(
    proposal_id: UUID,
    file: UploadFile = File(...),
    description: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("capex.proposal.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Upload an attachment to a proposal."""

    handler = ServiceHandler(session, current_user)

    # Execute with service
    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="upload_attachment",
        file=file,
        proposal_id=proposal_id,
        uploaded_by=current_user.id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        description=description
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPLOAD_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Attachment uploaded successfully",
        status_code=201
    )


# ============================================================================
# Download All Proposal Attachments
# ============================================================================
from fastapi import Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from core_platform.services.token_service import decode_token

# Create security instance for download endpoint
download_security = HTTPBearer(auto_error=False)

async def get_current_user_for_download(
    token: Optional[str] = Query(None, description="Bearer token for authentication (optional)"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(download_security),
    session: AsyncSession = Depends(get_async_session)
) -> CurrentUser:
    """
    Custom auth dependency for download endpoints.
    Accepts token from either Authorization header OR query parameter.
    """
    # Try to get token from Authorization header first
    actual_token = None
    if credentials:
        actual_token = credentials.credentials
    # Fall back to query parameter if no Authorization header
    elif token:
        actual_token = token

    if not actual_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(actual_token)

        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Validate required fields
        if not payload.get("account_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User must belong to an account",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_id = UUID(payload.get("sub") or payload.get("user_id"))

        # Get user's default workspace ID
        workspace_id = None
        try:
            from core_platform.entities.core.memberships import WorkspaceMembership
            from sqlalchemy import select

            stmt = select(WorkspaceMembership.workspace_id).where(
                WorkspaceMembership.user_id == user_id
            ).limit(1)
            result = await session.execute(stmt)
            first_result = result.first()
            workspace_id = first_result[0] if first_result else None
        except Exception:
            # If workspace lookup fails, continue without workspace_id
            workspace_id = None

        # Convert payload dict to CurrentUser object
        return CurrentUser(
            id=user_id,
            email=payload.get("email", ""),
            username=payload.get("username"),
            first_name=payload.get("first_name", ""),
            last_name=payload.get("last_name", ""),
            account_id=UUID(payload["account_id"]),
            workspace_id=workspace_id,
            role=payload.get("role"),
            roles=payload.get("roles", []),
            permissions=payload.get("permissions", [])
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

@router.get("/{proposal_id}/attachments/download")
async def download_proposal_attachments(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    token: Optional[str] = Query(None, description="Bearer token for authentication (optional)"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user_for_download)
):
    """
    Download all attachments for a proposal as a ZIP file.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}/attachments/download
    Playbook and workspace context automatically resolved from URL.

    Supports authentication via:
    - Authorization header (preferred)
    - Query parameter 'token' (for direct browser downloads)

    Returns a ZIP file containing all attachments for the specified proposal.
    """
    from fastapi.responses import StreamingResponse
    import zipfile
    import io
    import os

    # Check permissions
    from core_platform.services.core.permission_service import PermissionService
    permission_service = PermissionService(session)

    has_permission = await permission_service.check_permission(
        user_id=current_user.id,
        permission_key="proposal.read",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not has_permission.success or not has_permission.data:
        logger.warning(f"Permission denied for user {current_user.email} to download proposal {proposal_id}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Insufficient permissions",
                "code": "PERMISSION_DENIED",
                "required_permissions": ["proposal.read"]
            }
        )

    handler = ServiceHandler(session, current_user)

    logger.info(f"Download request for proposal {proposal_id} by user {current_user.email}")

    # Get all attachments for the proposal
    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="list_attachments",
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    logger.debug(f"Attachment service result: success={service_result.success}, data_type={type(service_result.data)}")

    if not service_result.success:
        logger.warning(f"Failed to get attachments for proposal {proposal_id}: {service_result.message}")
        return handler.error_response(
            message="Failed to get attachments",
            code="ATTACHMENT_ERROR"
        )

    # The service returns attachments directly in data, not nested
    attachments = service_result.data if service_result.data else []
    logger.info(f"Found {len(attachments)} attachments for proposal {proposal_id}")

    if not attachments:
        logger.info(f"No attachments found for proposal {proposal_id}")
        return handler.error_response(
            message="No attachments found for this proposal",
            code="NO_ATTACHMENTS"
        )

    # Create ZIP file in memory
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        files_added = 0
        for idx, attachment in enumerate(attachments):
            # Handle both entity objects and dictionaries
            if hasattr(attachment, 'file_path'):
                # Entity object
                file_path = attachment.file_path
                file_name = attachment.file_name if attachment.file_name else "attachment"
                attachment_id = attachment.id if hasattr(attachment, 'id') else 'unknown'
            else:
                # Dictionary
                file_path = attachment.get("file_path")
                file_name = attachment.get("file_name", "attachment")
                attachment_id = attachment.get('id', 'unknown')

            logger.debug(f"Processing attachment {idx+1}/{len(attachments)}: id={attachment_id}, name={file_name}, path={file_path}")

            if file_path and os.path.exists(file_path):
                # Add file to ZIP with original filename
                file_size = os.path.getsize(file_path)
                logger.debug(f"Adding file to ZIP: {file_name} ({file_size} bytes)")
                zip_file.write(file_path, arcname=file_name)
                files_added += 1
            else:
                logger.warning(f"Attachment file not found on disk: {file_path}")

        logger.info(f"Created ZIP with {files_added}/{len(attachments)} files")

    # Reset buffer position
    zip_buffer.seek(0)

    # Get proposal number for filename
    proposal_no = "proposal"
    proposal_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="get_proposal",
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    # The service returns the entity directly, not wrapped in ServiceResult
    if proposal_result:
        # Handle entity response
        if hasattr(proposal_result, 'proposal_no'):
            proposal_no = proposal_result.proposal_no or "proposal"
            logger.debug(f"Using proposal number: {proposal_no}")
        else:
            logger.debug("Proposal entity has no proposal_no attribute")
            proposal_no = "proposal"
    else:
        logger.warning(f"Could not fetch proposal details for {proposal_id}")

    # Calculate ZIP size
    zip_size = zip_buffer.tell()
    zip_buffer.seek(0)

    logger.info(f"Returning ZIP file: {proposal_no}_attachments.zip ({zip_size} bytes)")

    # Return ZIP file as streaming response
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename={proposal_no}_attachments.zip"
        }
    )


# ============================================================================
# Get Proposal Attachments
# ============================================================================
@router.get("/{proposal_id}/attachments")
async def get_proposal_attachments(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get all attachments for a proposal.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}/attachments
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="list_attachments",
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id  # From resolved context
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )

    # Service returns attachments directly in data, not nested
    attachments = service_result.data if service_result.data else []

    return handler.success_response(
        data=attachments,
        message=f"Found {len(attachments)} attachments"
    )


# ============================================================================
# Get Proposal Workflow Status
# ============================================================================
@router.get("/{proposal_id}/workflow-status")
async def get_workflow_status(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow status for a proposal.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}/workflow-status
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="get_workflow_status",
        proposal_id=proposal_id,
        account_id=current_user.account_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "STATUS_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Workflow status retrieved"
    )


# ============================================================================
# Get Proposal Timeline
# ============================================================================
@router.get("/{proposal_id}/timeline")
async def get_proposal_timeline(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get visual timeline of proposal lifecycle events.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}/timeline
    Playbook and workspace context automatically resolved from URL.

    Returns chronological list of all significant events in the proposal's history:
    - Creation
    - Submission for approval
    - Approval/rejection decisions
    - Status changes
    - Document uploads
    - Comments and notes

    Perfect for displaying a visual timeline in the frontend.
    """

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="get_proposal_timeline",
        proposal_id=proposal_id,
        account_id=current_user.account_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "TIMELINE_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Proposal timeline retrieved"
    )
