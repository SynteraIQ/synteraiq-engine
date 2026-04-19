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
import os

from fastapi import APIRouter, Depends, Query, Body, File, UploadFile, Form, Response, HTTPException, status
from api_gateway.validators.playbook_validator import validate_playbook
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user, get_current_user_for_download
from api_gateway.dependencies.context_resolver import resolve_context, resolve_context_for_download, ResolvedContext
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
from core_platform.exceptions import BusinessException, ResourceNotFoundException
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from api_gateway.mappers.finance.capex.attachment import AttachmentMapper
from api_gateway.utils.pagination_helper import build_paginated_response
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams,
    SearchParams,
    PaginationMeta
)
from core_platform.services.finance.capex import CapExProposalService, WorkflowSubmissionService, AttachmentService
from core_platform.services.finance.capex.proposal.attachment_service import (
    DEFAULT_MAX_FILE_SIZE as _DEFAULT_ATTACHMENT_MAX_BYTES,
)
from core_platform.services.core.user_context_service import UserContextService
from api_gateway.dependencies.department_access import resolve_department_access

logger = logging.getLogger(__name__)

# Same limit as AttachmentService.upload_attachment (env MAX_ATTACHMENT_SIZE, default 100MB)
_PROPOSAL_CREATE_FILE_MAX_BYTES = int(
    os.environ.get("MAX_ATTACHMENT_SIZE", str(_DEFAULT_ATTACHMENT_MAX_BYTES))
)

router = APIRouter(prefix="/playbooks/{playbook_slug}/proposals", tags=["Proposals"])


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
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search proposals with query parameters.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/search
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    # Log search context
    logger.info(f"[SEARCH_PROPOSALS] Context - playbook_slug: {ctx.playbook_slug}, playbook_id: {ctx.playbook_id}, workspace_id: {ctx.workspace_id}")
    logger.info(f"[SEARCH_PROPOSALS] Filters - status: {status}, priority: {priority}, department_id: {department_id}, page: {page}, page_size: {page_size}")

    # Enforce department access: admin sees all; non-admin restricted to their memberships
    effective_dept_id, effective_dept_ids = await resolve_department_access(
        session, current_user.id, department_id
    )

    # ✅ Use CapExProposalService.list_proposals (SINGLE service for all proposal operations)
    # This ensures consistent enrichment for both list and search
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="list_proposals",
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,
        status=status,
        priority=priority,
        search_term=search,
        department_id=effective_dept_id,
        department_ids=effective_dept_ids,
        amount_min=amount_min,
        amount_max=amount_max,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=page_size,
        offset=(page - 1) * page_size
    )

    logger.info(f"[SEARCH_PROPOSALS] Search result success: {service_result.success}")

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code="SEARCH_ERROR"
        )

    # Get enriched items from service
    enriched_items = service_result.data.get("items", [])
    total = service_result.data.get("total", 0)

    logger.info(f"[SEARCH_PROPOSALS] Got {len(enriched_items)} enriched proposals")

    # Transform enriched results using mapper
    transformed_items = CapExProposalMapper.transform_entities_to_response_list(enriched_items)

    logger.info(f"[SEARCH_PROPOSALS] Transformed {len(transformed_items)} proposals")

    # Build filters_applied metadata
    filters_applied = {}
    if status:
        filters_applied["status"] = status
    if priority:
        filters_applied["priority"] = priority
    if department_id:
        filters_applied["department_id"] = str(department_id)
    if amount_min or amount_max:
        filters_applied["amount_range"] = {
            "min": amount_min,
            "max": amount_max
        }
    if date_from or date_to:
        filters_applied["date_range"] = {
            "from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None
        }
    if search:
        filters_applied["search"] = search

    return build_paginated_response(
        handler=handler,
        data=transformed_items,
        message=f"Found {len(transformed_items)} proposals",
        page=page,
        page_size=page_size,
        total=total,
        filters_applied=filters_applied
    )


# ============================================================================
# Metadata Endpoint - Slug-based routing
# ============================================================================
@router.get("/metadata")
async def get_metadata(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get metadata for filtering and displaying proposals.

    Returns:
    - Departments (with code and name)
    - Statuses (with counts)
    - Priorities (with counts)
    - Categories (with counts)
    - Cross-util types (with counts)
    - Amount range (min/max)
    - Summary statistics
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(f"Fetching proposal metadata for playbook: {playbook_slug}")

        user_ctx = UserContextService(session)
        metadata_department_ids = await user_ctx.get_user_accessible_departments(current_user.id)

        service_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="get_metadata",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id,
            department_ids=metadata_department_ids,
        )

        if not service_result.success:
            return handler.error_response(
                message=service_result.message,
                code="METADATA_ERROR"
            )

        return handler.success_response(
            data=service_result.data,
            message="Proposal metadata retrieved successfully"
        )

    except Exception as e:
        logger.error(f"Unexpected error fetching proposal metadata: {str(e)}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred while fetching proposal metadata",
            code="INTERNAL_ERROR"
        )


# ============================================================================
# Get Single Proposal - Slug-based routing
# ============================================================================
@router.get("/{proposal_id}")
async def get_proposal(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get detailed proposal information.

    Uses path-based routing: /playbooks/{playbook_slug}/proposals/{proposal_id}
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    user_ctx = UserContextService(session)
    restrict_to_department_ids = await user_ctx.get_user_accessible_departments(current_user.id)

    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="get_proposal_with_result",
        proposal_id=proposal_id,
        workspace_id=ctx.workspace_id,  # From resolved context
        account_id=current_user.account_id,
        restrict_to_department_ids=restrict_to_department_ids,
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

    # Transform using mapper for consistency
    transformed_data = CapExProposalMapper.transform_entity_to_response_dict(service_result.data)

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

    # Debug: Log raw request_data BEFORE Pydantic validation
    logger.info(f"🔍 [API-CREATE] RAW request_data keys: {list(request_data.keys())}")
    if 'cross_util_initiator_selections' in request_data:
        logger.info(f"🔍 [API-CREATE] RAW cross_util_initiator_selections: {request_data['cross_util_initiator_selections']}")
    else:
        logger.info(f"🔍 [API-CREATE] RAW request_data does NOT contain cross_util_initiator_selections")

    # Validate request data using Pydantic contract directly
    try:
        from api_gateway.contracts.v1.finance.capex.proposal import CreateProposalRequest
        contract = CreateProposalRequest(**request_data)
        validated_data = contract.to_service_dict(exclude_unset=False)

        # Debug: Log what to_service_dict() returned
        logger.info(f"🔍 [API-CREATE] to_service_dict() returned keys: {list(validated_data.keys())}")
        if 'cross_util_initiator_selections' in validated_data:
            logger.info(f"🔍 [API-CREATE] cross_util_initiator_selections from to_service_dict: {validated_data['cross_util_initiator_selections']}")
    except Exception as e:
        handler.error_response(
            message=f"Validation error: {str(e)}",
            code="VALIDATION_ERROR",
            status_code=400
        )

    # Add required fields for service
    validated_data["workspace_id"] = ctx.workspace_id  # From resolved context
    validated_data["created_by"] = current_user.id
    validated_data["account_id"] = current_user.account_id
    validated_data["playbook_id"] = ctx.playbook_id  # From resolved context

    # Explicitly validate playbook (ensure it's active and belongs to account)
    # This follows the Playbook Validation Rollout plan for data integrity
    from api_gateway.validators.playbook_validator import validate_playbook
    try:
        await validate_playbook(
            playbook_id=ctx.playbook_id,
            account_id=current_user.account_id,
            session=session,
            require_active=True  # Only active playbooks can be used
        )
        logger.info(f"✅ Playbook validated: {ctx.playbook_id} (slug: {ctx.playbook_slug})")
    except HTTPException:
        raise  # Re-raise HTTPException from validator
    except Exception as e:
        logger.error(f"Playbook validation error: {e}", exc_info=True)
        handler.error_response(
            message=f"Playbook validation failed: {str(e)}",
            code="PLAYBOOK_VALIDATION_ERROR",
            status_code=400
        )

    # Log context and validated data for debugging
    logger.info(f"[CREATE_PROPOSAL] Context - playbook_slug: {ctx.playbook_slug}, playbook_id: {ctx.playbook_id}, workspace_id: {ctx.workspace_id}")
    logger.info(f"[CREATE_PROPOSAL] User - id: {current_user.id}, account_id: {current_user.account_id}")
    logger.info(f"[CREATE_PROPOSAL] Validated data keys: {list(validated_data.keys())}")
    logger.info(f"[CREATE_PROPOSAL] Category: {validated_data.get('category')}, Amount: {validated_data.get('amount')}")
    logger.info(f"[CREATE_PROPOSAL] Playbook ID in data: {validated_data.get('playbook_id')}")

    # Ensure amount and total_budget are Decimals
    if "amount" in validated_data:
        from decimal import Decimal
        validated_data["amount"] = Decimal(str(validated_data["amount"]))

    if "total_budget" in validated_data and validated_data["total_budget"] is not None:
        from decimal import Decimal
        validated_data["total_budget"] = Decimal(str(validated_data["total_budget"]))

    # Debug: Log cross_util_initiator_selections at API layer
    if 'cross_util_initiator_selections' in validated_data:
        logger.info(f"🔍 [API-CREATE] cross_util_initiator_selections in validated_data: {validated_data['cross_util_initiator_selections']}")
    else:
        logger.info(f"🔍 [API-CREATE] cross_util_initiator_selections NOT in validated_data. Keys: {list(validated_data.keys())}")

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
    proposal_data = service_result.data.get("proposal", {})

    logger.info(f"[CREATE_PROPOSAL] Service result success: {service_result.success}")
    logger.info(f"[CREATE_PROPOSAL] Created proposal ID: {proposal_id}")
    logger.info(f"[CREATE_PROPOSAL] Created proposal data keys: {list(proposal_data.keys())}")
    logger.info(f"[CREATE_PROPOSAL] Created proposal playbook_id: {proposal_data.get('playbook_id')}")
    logger.info(f"[CREATE_PROPOSAL] Created proposal workspace_id: {proposal_data.get('workspace_id')}")
    logger.info(f"[CREATE_PROPOSAL] Created proposal category: {proposal_data.get('category')}")

    if not proposal_id:
        handler.error_response(
            message="Failed to get created proposal ID",
            code="PROPOSAL_ID_MISSING"
        )

    # Note: Transaction is automatically managed by ServiceHandler
    # The proposal creation is already committed when service returns
    logger.info(f"[CREATE_PROPOSAL] SUCCESS - Proposal created with ID: {proposal_id}")

    # Handle file attachments if provided
    uploaded_attachments = []
    if files and len(files) > 0:
        for attachment in files:
            if attachment.filename:
                # Validate file
                content = await attachment.read()
                if len(content) > _PROPOSAL_CREATE_FILE_MAX_BYTES:
                    max_mb = max(1, _PROPOSAL_CREATE_FILE_MAX_BYTES // (1024 * 1024))
                    handler.error_response(
                        message=f"File {attachment.filename} exceeds maximum size ({max_mb}MB)",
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
                    uploaded_attachments.append(CapExProposalMapper.ensure_json_serializable(attachment_dict))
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
        "data": CapExProposalMapper.ensure_json_serializable(response_data),
        "message": f"Proposal created successfully with {len(uploaded_attachments)} attachment(s)",
        "timestamp": datetime.now().isoformat()
    }

    try:
        json_content = json.dumps(final_response)
        return Response(
            content=json_content,
            status_code=200,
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
            status_code=200,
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

    # Validate update data using Pydantic contract directly
    try:
        from api_gateway.contracts.v1.finance.capex.proposal import UpdateProposalRequest
        contract = UpdateProposalRequest(**request_body)
        validated_data = contract.to_service_dict(exclude_unset=True)
    except Exception as e:
        handler.error_response(
            message=f"Validation error: {str(e)}",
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

    # Validate playbook is active (for data integrity)
    # Note: playbook_id comes from context (resolved from URL slug), not from request body
    try:
        await validate_playbook(
            playbook_id=ctx.playbook_id,
            account_id=current_user.account_id,
            session=session,
            require_active=True
        )
        logger.info(f"✅ Playbook validated for update: {ctx.playbook_id}")
    except HTTPException:
        raise  # Re-raise HTTPException from validator
    except Exception as e:
        logger.error(f"Playbook validation error during update: {e}", exc_info=True)
        handler.error_response(
            message=f"Playbook validation failed: {str(e)}",
            code="PLAYBOOK_VALIDATION_ERROR",
            status_code=400
        )

    # Ensure amount and total_budget are Decimals if provided
    if "amount" in validated_data and validated_data["amount"] is not None:
        from decimal import Decimal
        validated_data["amount"] = Decimal(str(validated_data["amount"]))

    if "total_budget" in validated_data and validated_data["total_budget"] is not None:
        from decimal import Decimal
        validated_data["total_budget"] = Decimal(str(validated_data["total_budget"]))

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

    # Transform using mapper for consistency
    transformed_data = CapExProposalMapper.transform_entity_to_response_dict(service_result.data)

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
        elif "INVALID_STATUS" in (service_result.errors[0] if service_result.errors else ""):
            # Validation error - cannot delete proposal in this status
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "VALIDATION_ERROR",
                status_code=400
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "DELETE_ERROR",
                status_code=500
            )

    return handler.success_response(
        data={"deleted": True},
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
    2. Handle cross-utilization (if needed)
    3. Resolve workflow definition
    4. Start workflow execution via Temporal
    5. Create audit trail

    Note: All business logic handled by service layer.
    """

    handler = ServiceHandler(session, current_user)

    # ALL business logic delegated to service layer
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="submit_proposal",
        proposal_id=proposal_id,
        submission_data=submission_data,
        submitted_by=current_user.id
    )

    if not service_result.success:
        # Use 400 for business/validation errors, 500 for system errors
        metadata = service_result.metadata or {}
        is_business_error = metadata.get("business_error") or metadata.get("validation_error")
        status_code = 400 if is_business_error else 500
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SUBMIT_ERROR",
            status_code=status_code
        )

    return handler.success_response(
        data=service_result.data,
        message="Proposal submitted for approval"
    )

# Note: Old submit_proposal implementation (400+ lines) has been removed.
# All business logic moved to CapExProposalService.submit_proposal() and helper methods.


@router.post("/{proposal_id}/unlock")
async def force_unlock_proposal(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    unlock_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.proposal.admin")),  # Admin permission required
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Manually unlock a stuck proposal (admin only).

    Use this endpoint to recover proposals stuck in 'submitted' state
    due to workflow failures or timeouts.

    Body:
        reason: str - Reason for manual unlock (required)

    Security:
        Requires 'capex.proposal.admin' permission

    Returns:
        200: Proposal unlocked successfully
        400: Proposal is not locked
        404: Proposal not found
    """
    from core_platform.services.finance.capex.workflow import WorkflowRecoveryService

    handler = ServiceHandler(session, current_user)

    # Extract reason from body
    reason = unlock_data.get('reason')
    if not reason:
        handler.error_response(
            message="Unlock reason is required",
            code="INVALID_INPUT"
        )

    # Execute unlock
    service_result = await handler.execute_service(
        service_class=WorkflowRecoveryService,
        method_name="force_unlock_proposal",
        proposal_id=proposal_id,
        unlocked_by=current_user.id,
        reason=reason
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UNLOCK_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


@router.post("/{proposal_id}/attachments")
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

    attachment_dict = AttachmentMapper.to_attachment_dict(service_result.data)
    return handler.success_response(
        data=attachment_dict,
        message="Attachment uploaded successfully"
    )


# ============================================================================
# Download All Proposal Attachments
# ============================================================================

@router.get("/{proposal_id}/attachments/download")
async def download_proposal_attachments(
    proposal_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context_for_download),
    session: AsyncSession = Depends(get_async_session)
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

    # Get current user from resolved context
    current_user = ctx.current_user

    # Authentication only - READ is public to all authenticated users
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
