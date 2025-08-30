"""
CapEx Proposal Router - Clean Architecture Implementation

Clean architecture pattern:
- No Pydantic models in router signatures  
- All business logic in service layer
- No repository access from router
- Uses Dict[str, Any] for request/response
- Validator handles input validation
- Mapper transforms service results
"""

import json
import logging
from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request, Response, File, UploadFile, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.common import PaginationParams, SortParams, FilterParams, get_request_id, get_client_ip
from api_gateway.utils.security import validate_text_input, validate_file_upload, sanitize_html
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.utils.background import run_in_background
from api_gateway.validators.finance.capex import ProposalValidator
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from api_gateway.constants import MAX_NAME_LENGTH, MAX_DESCRIPTION_LENGTH, MAX_PROPOSAL_AMOUNT
from api_gateway.middleware.rate_limit import limiter, create_limit
from api_gateway.middleware.cache import add_cache_headers, CacheControl

from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.workflow.workflow_submission_service import WorkflowSubmissionService
from core_platform.services.core.rbac_service import RbacService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/proposals", tags=["proposals"])


# ============================================================================
# List Proposals
# ============================================================================

@router.get(
    "",
    summary="List proposals",
    description="Get paginated list of CapEx proposals with filtering and sorting"
)
async def list_proposals(
    pagination: PaginationParams = Depends(),
    sort: SortParams = Depends(),
    status: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    workspace_id: Optional[str] = Query(None, description="Filter by workspace"),
    request_id: str = Depends(get_request_id),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List proposals with filters and pagination."""
    
    logger.info(
        f"Listing proposals for user {current_user.email}",
        extra={"request_id": request_id, "user_id": str(current_user.id)}
    )
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    # Validate filters
    is_valid, validated_filters, error_msg = ProposalValidator.validate_list_filters(
        page=pagination.page,
        page_size=pagination.page_size,
        status=status,
        category=category,
        priority=priority
    )
    
    if not is_valid:
        logger.warning(
            f"Invalid filters: {error_msg}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    # Use workspace_id or current user's workspace
    ws_id = UUID(workspace_id) if workspace_id else current_user.workspace_id
    if not ws_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "Workspace ID is required", "code": "MISSING_WORKSPACE"}
        )
    
    # Get proposals from service
    service = CapExProposalService(session)
    result = await service.list_proposals(
        workspace_id=ws_id,
        status=validated_filters["status"],
        category=validated_filters["category"],
        limit=pagination.page_size,
        offset=pagination.skip
        # TODO: Add sort_by and sort_order support to service
    )
    
    logger.info(
        f"Retrieved {len(result.get('proposals', []))} proposals",
        extra={"request_id": request_id}
    )
    
    # Map to response format
    items = []
    for proposal_data in result['proposals']:
        items.append(CapExProposalMapper.to_list_item_dict(proposal_data))
    
    # Calculate pagination
    total_items = result['total_count']
    total_pages = (total_items + pagination.page_size - 1) // pagination.page_size if total_items > 0 else 1
    
    return {
        "items": items,
        "total": total_items,
        "page": pagination.page,
        "page_size": pagination.page_size,
        "total_pages": total_pages,
        "has_next": pagination.page < total_pages,
        "has_prev": pagination.page > 1
    }


# ============================================================================
# Get Dashboard Metrics
# ============================================================================

@router.get(
    "/dashboard",
    summary="Dashboard metrics",
    description="Get CapEx proposal dashboard metrics"
)
async def get_dashboard_metrics(
    workspace_id: Optional[str] = None,
    response: Response = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get dashboard metrics for proposals."""
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    ws_id = UUID(workspace_id) if workspace_id else current_user.workspace_id
    
    service = CapExProposalService(session)
    metrics = await service.get_dashboard_metrics(current_user.account_id, ws_id)
    
    # Add cache headers for dashboard (short cache)
    # if response:
        # add_cache_headers(
        #     response,
        #     cache_control=CacheControl.private(60)  # Cache for 1 minute
        # )
    
    return CapExProposalMapper.to_dashboard_metrics_dict(metrics)


# ============================================================================
# Validate AOP Project
# ============================================================================

@router.get("/validate-aop/{aop_project_id}")
async def validate_aop_project(
    aop_project_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Validate if an AOP project exists and is accessible."""
    
    service = CapExProposalService(session)
    return await service.validate_aop_project(aop_project_id, current_user.workspace_id)


# ============================================================================
# Get Single Proposal
# ============================================================================

@router.get(
    "/{proposal_id}",
    summary="Get proposal",
    description="Get detailed information about a specific proposal"
)
async def get_proposal(
    proposal_id: UUID,
    response: Response = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get a specific proposal by ID."""
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, current_user.workspace_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Proposal not found", "code": "NOT_FOUND"}
        )
    
    # Add cache headers with ETag
    # if response:
        from api_gateway.middleware.cache import generate_etag
        # add_cache_headers(
        #     response,
        #     cache_control=CacheControl.private(300),  # Cache for 5 minutes
        #     etag=generate_etag(proposal.id)
        # )
    
    return CapExProposalMapper.to_response_dict(proposal)


# ============================================================================
# Create Proposal
# ============================================================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create proposal",
    description="Create a new CapEx proposal with optional file attachments"
)
@limiter.limit("30 per minute")  # Rate limit for resource creation
async def create_proposal(
    request: Request,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Create a new proposal.
    
    Accepts either:
    1. JSON body directly (Content-Type: application/json)
    2. Multipart form data with 'data' field containing JSON and optional 'files'
    """
    
    logger.info(
        f"Creating proposal for user {current_user.email}",
        extra={"request_id": request_id, "user_id": str(current_user.id)}
    )
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.create"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    try:
        # Parse request based on content type
        content_type = request.headers.get("content-type", "")
        files = []
        
        if "multipart/form-data" in content_type:
            # Parse multipart form data
            form_data = await request.form()
            
            # Get JSON data from form field
            data = form_data.get("data")
            if not data:
                # Try to construct from individual form fields
                proposal_data = {}
                for key, value in form_data.items():
                    if key != "files" and not hasattr(value, "read"):
                        proposal_data[key] = value
                if not proposal_data:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={"message": "No proposal data provided", "code": "MISSING_DATA"}
                    )
            else:
                # Parse JSON from data field
                try:
                    proposal_data = json.loads(data)
                except json.JSONDecodeError as e:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={"message": f"Invalid JSON data: {str(e)}", "code": "INVALID_JSON"}
                    )
            
            # Validate and get files if any
            for key, value in form_data.items():
                if hasattr(value, "read"):
                    # Validate each file
                    validated_file = await validate_file_upload(
                        value,
                        required=False
                    )
                    if validated_file:
                        files.append(validated_file)
                        logger.info(
                            f"File attached: {validated_file.filename}",
                            extra={"request_id": request_id}
                        )
        else:
            # Parse JSON body directly
            try:
                body = await request.body()
                proposal_data = json.loads(body)
            except json.JSONDecodeError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"message": f"Invalid JSON data: {str(e)}", "code": "INVALID_JSON"}
                )
        
        # Validate request data
        is_valid, validated_data, error_msg = ProposalValidator.validate_create_proposal(proposal_data)
        if not is_valid:
            logger.warning(
                f"Validation failed: {error_msg}",
                extra={"request_id": request_id}
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"message": f"Validation error: {error_msg}", "code": "VALIDATION_ERROR"}
            )
        
        # Sanitize text inputs
        if validated_data.get('project_name'):
            validated_data['project_name'] = validate_text_input(
                validated_data['project_name'],
                'project_name',
                max_length=MAX_NAME_LENGTH
            )
        
        if validated_data.get('description'):
            validated_data['description'] = validate_text_input(
                validated_data['description'],
                'description',
                max_length=MAX_DESCRIPTION_LENGTH
            )
        
        # Validate amount
        if validated_data.get('total_amount', 0) > MAX_PROPOSAL_AMOUNT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": f"Amount exceeds maximum allowed: {MAX_PROPOSAL_AMOUNT}",
                    "code": "AMOUNT_TOO_LARGE",
                    "max_amount": MAX_PROPOSAL_AMOUNT
                }
            )
        
        # Set workspace_id if not provided
        workspace_id = validated_data.get('workspace_id')
        if workspace_id:
            workspace_uuid = UUID(workspace_id)
        else:
            workspace_uuid = current_user.workspace_id
        
        # Validate AOP project if budgeted
        if validated_data.get('category') == 'budgeted' and validated_data.get('aop_project_id'):
            service = CapExProposalService(session)
            aop_validation = await service.validate_aop_project(
                UUID(validated_data['aop_project_id']),
                workspace_uuid
            )
            if not aop_validation['valid']:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "message": aop_validation['message'],
                        "code": aop_validation['code'],
                        "field": "aop_project_id"
                    }
                )
        
        # Create proposal through service
        service = CapExProposalService(session)
        proposal = await service.create_proposal(
            session=session,
            name=validated_data['name'],
            description=validated_data.get('description', ''),
            requested_amount=validated_data['amount'],
            category=validated_data['category'],
            priority=validated_data.get('priority', 'medium'),
            justification=validated_data.get('justification', ''),
            workspace_id=workspace_uuid,
            created_by=current_user.id,
            aop_project_id=UUID(validated_data['aop_project_id']) if validated_data.get('aop_project_id') else None,
            department_id=UUID(validated_data['department_id']) if validated_data.get('department_id') else None,
            department_name=validated_data.get('department_name'),
            proposal_no=validated_data.get('proposal_no'),
            payback_roi=validated_data.get('payback_roi'),
            notes_for_approval=validated_data.get('notes_for_approval'),
            expected_completion_date=validated_data.get('expected_completion_date'),
            cost_breakdown=validated_data.get('cost_breakdown')
        )
        
        await session.commit()
        logger.info(
            f"Proposal created with ID: {proposal.id}",
            extra={"request_id": request_id, "user_id": str(current_user.id)}
        )
        
        # Audit log the proposal creation
        audit_logger.log(
            action=AuditAction.PROPOSAL_CREATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="proposal",
            entity_id=proposal.id,
            ip_address=client_ip,
            request_id=request_id,
            details={
                "name": proposal.name,
                "amount": float(proposal.amount) if proposal.amount else 0,
                "category": proposal.category,
                "workspace_id": str(workspace_uuid)
            }
        )
        
        # Handle file uploads in background if provided
        if files:
            # Process files asynchronously to avoid timeout
            task_id = await run_in_background(
                _handle_file_uploads,
                files, proposal.id, current_user, session, proposal_data,
                task_name="proposal_file_upload",
                user_id=current_user.id
            )
            logger.info(
                f"File upload task started: {task_id}",
                extra={"request_id": request_id, "proposal_id": str(proposal.id)}
            )
        
        return CapExProposalMapper.to_response_dict(proposal)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating proposal: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to create proposal",
                "code": "CREATION_FAILED",
                "error": str(e) if logger.isEnabledFor(logging.DEBUG) else None
            }
        )


# ============================================================================
# Update Proposal
# ============================================================================

@router.put("/{proposal_id}")
async def update_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update an existing proposal (only unlocked draft proposals can be updated)."""
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.update"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    # Validate request data
    is_valid, validated_data, error_msg = ProposalValidator.validate_update_proposal(request_body)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": f"Validation error: {error_msg}", "code": "VALIDATION_ERROR"}
        )
    
    service = CapExProposalService(session)
    
    # Check proposal exists and is editable
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Proposal not found", "code": "NOT_FOUND"}
        )
    
    if existing.is_locked:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Proposal is locked and cannot be modified",
                "code": "PROPOSAL_LOCKED"
            }
        )
    
    if existing.status not in ['draft', 'returned']:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"Cannot update proposal in {existing.status} status",
                "code": "INVALID_STATUS"
            }
        )
    
    # Update proposal
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        **validated_data
    )
    
    return CapExProposalMapper.to_response_dict(proposal)


# ============================================================================
# Delete Proposal
# ============================================================================

@router.delete("/{proposal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Delete a proposal (only draft proposals can be deleted)."""
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.delete"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    service = CapExProposalService(session)
    
    # Check proposal exists
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Proposal not found", "code": "NOT_FOUND"}
        )
    
    # Only draft proposals can be deleted
    if existing.status != 'draft':
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Only draft proposals can be deleted",
                "code": "INVALID_STATUS"
            }
        )
    
    # Soft delete by updating status
    await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='deleted'
    )


# ============================================================================
# Check if Proposal is Editable
# ============================================================================

@router.get("/{proposal_id}/is-editable")
async def check_proposal_editable(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Check if a proposal can be edited."""
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    service = CapExProposalService(session)
    return await service.check_proposal_editable(proposal_id, current_user.workspace_id)


# ============================================================================
# Submit Proposal for Approval
# ============================================================================

@router.post("/{proposal_id}/submit")
async def submit_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Submit a proposal for approval workflow."""
    
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, _, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.submit"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
        )
    
    # Validate submission request
    notes = request_body.get('notes')
    is_valid, validated_data, error_msg = ProposalValidator.validate_submit_proposal(notes)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    # Get proposal
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, current_user.workspace_id, session=session)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Proposal not found", "code": "NOT_FOUND"}
        )
    
    # Submit to workflow
    workflow_service = WorkflowSubmissionService(session)
    result = await workflow_service.submit_proposal_to_workflow(
        proposal=proposal,
        current_user_id=current_user.id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        notes=validated_data['notes']
    )
    
    if not result['success']:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Failed to submit proposal", "code": "SUBMISSION_FAILED"}
        )
    
    return CapExProposalMapper.to_response_dict(proposal)


# ============================================================================
# Approve Proposal
# ============================================================================

@router.post("/{proposal_id}/approve")
async def approve_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Approve a proposal."""
    
    # Validate request
    comments = request_body.get('comments')
    is_valid, validated_data, error_msg = ProposalValidator.validate_approve_proposal(comments)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    service = CapExProposalService(session)
    
    # Check proposal exists
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Proposal not found", "code": "NOT_FOUND"}
        )
    
    # Update proposal status
    from datetime import datetime, timezone
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='approved',
        approved_by=current_user.id,
        approved_at=datetime.now(timezone.utc),
        approval_notes=validated_data['comments']
    )
    
    return CapExProposalMapper.to_response_dict(proposal)


# ============================================================================
# Reject Proposal
# ============================================================================

@router.post("/{proposal_id}/reject")
async def reject_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Reject a proposal."""
    
    # Validate request
    reason = request_body.get('reason')
    is_valid, validated_data, error_msg = ProposalValidator.validate_reject_proposal(reason)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    service = CapExProposalService(session)
    
    # Check proposal exists
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Proposal not found", "code": "NOT_FOUND"}
        )
    
    # Update proposal status
    from datetime import datetime, timezone
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='rejected',
        rejection_reason=validated_data['reason'],
        approved_by=current_user.id,  # Track who rejected
        approved_at=datetime.now(timezone.utc)  # Track when rejected
    )
    
    return CapExProposalMapper.to_response_dict(proposal)


# ============================================================================
# Helper Functions
# ============================================================================

async def _handle_file_uploads(
    files: List[UploadFile],
    proposal_id: UUID,
    current_user: CurrentUser,
    session: AsyncSession,
    proposal_data: Dict[str, Any]
):
    """Handle file uploads for a proposal."""
    
    valid_files = [f for f in files if f and f.filename and f.size and f.size > 0]
    
    if not valid_files:
        return
    
    logger.info(f"Processing {len(valid_files)} file uploads")
    
    try:
        from core_platform.services.finance.capex.attachment_service import AttachmentService
        attachment_service = AttachmentService(session)
        
        context = proposal_data.get('context', 'Uploaded with proposal creation')
        uploaded_attachments = []
        
        for file in valid_files:
            try:
                logger.info(f"Uploading file: {file.filename} ({file.size} bytes)")
                
                attachment = await attachment_service.upload_attachment(
                    file=file,
                    proposal_id=proposal_id,
                    uploaded_by=current_user.id,
                    account_id=current_user.account_id,
                    workspace_id=current_user.workspace_id,
                    description=context,
                    attachment_type="proposal_document"
                )
                
                uploaded_attachments.append(attachment)
                logger.info(f"File uploaded successfully: {attachment.file_name}")
                
            except Exception as e:
                logger.error(f"Failed to upload file {file.filename}: {e}")
                # Continue with other files
        
        if uploaded_attachments:
            await session.commit()
            logger.info(f"All {len(uploaded_attachments)} attachments uploaded successfully")
            
    except Exception as e:
        logger.error(f"Failed to initialize attachment service: {e}")
        # Don't fail proposal creation if attachment service fails


# ============================================================================
# Clean Architecture Example Endpoints using ServiceResult
# ============================================================================

@router.post("/v2/proposals", 
    summary="Create proposal (Clean Architecture)",
    description="Example endpoint demonstrating ServiceResult pattern",
    response_model=Dict[str, Any]
)
async def create_proposal_v2(
    data: Dict[str, Any],
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Create a new proposal using clean architecture patterns.
    
    This endpoint demonstrates:
    1. Router receives Dict from contract validation
    2. Service returns ServiceResult
    3. Router handles success/error cases
    4. Returns appropriate HTTP response
    """
    logger.info(
        f"Creating proposal via v2 endpoint",
        extra={"request_id": request_id, "user_id": str(current_user.id)}
    )
    
    # Add user context to data
    data['created_by'] = current_user.id
    data['workspace_id'] = current_user.workspace_id
    
    # Call service with clean architecture pattern
    service = CapExProposalService(session)
    result = await service.create_proposal_v2(data)
    
    # Handle ServiceResult
    if result.success:
        logger.info(
            f"Proposal created successfully: {result.metadata.get('proposal_no')}",
            extra={"request_id": request_id}
        )
        return {
            "success": True,
            "message": result.message,
            "data": result.data,
            "metadata": result.metadata
        }
    else:
        # Handle different error types
        if result.metadata and result.metadata.get("validation_error"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": result.message,
                    "errors": result.errors,
                    "code": "VALIDATION_ERROR"
                }
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": result.message,
                    "errors": result.errors,
                    "code": "SYSTEM_ERROR"
                }
            )


@router.get("/v2/proposals/{proposal_id}",
    summary="Get proposal (Clean Architecture)",
    description="Example endpoint demonstrating ServiceResult pattern",
    response_model=Dict[str, Any]
)
async def get_proposal_v2(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Get a proposal by ID using clean architecture patterns.
    
    This endpoint demonstrates:
    1. Service returns ServiceResult with data or error
    2. Router handles different result statuses
    3. Appropriate HTTP responses for each case
    """
    logger.info(
        f"Retrieving proposal {proposal_id} via v2 endpoint",
        extra={"request_id": request_id, "user_id": str(current_user.id)}
    )
    
    # Call service
    service = CapExProposalService(session)
    result = await service.get_proposal_v2(proposal_id, current_user.workspace_id)
    
    # Handle ServiceResult
    if result.success:
        return {
            "success": True,
            "message": result.message,
            "data": result.data,
            "metadata": result.metadata
        }
    else:
        # Check specific error type
        if "PROPOSAL_NOT_FOUND" in result.errors:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": result.message,
                    "code": "NOT_FOUND"
                }
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": result.message,
                    "errors": result.errors,
                    "code": "SYSTEM_ERROR"
                }
            )


@router.get("/v2/proposals",
    summary="List proposals (Clean Architecture)",
    description="Example endpoint demonstrating ServiceResult pattern with filters",
    response_model=Dict[str, Any]
)
async def list_proposals_v2(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List proposals using clean architecture patterns.
    
    This endpoint demonstrates:
    1. Building filter criteria from query params
    2. Service returns ServiceResult with list data
    3. Handling pagination metadata
    """
    logger.info(
        f"Listing proposals via v2 endpoint",
        extra={"request_id": request_id, "user_id": str(current_user.id)}
    )
    
    # Build filters
    filters = {
        "workspace_id": current_user.workspace_id,
        "limit": limit,
        "offset": offset
    }
    
    if status:
        filters["status"] = status
    if category:
        filters["category"] = category
    
    # Call service
    service = CapExProposalService(session)
    result = await service.list_proposals_v2(filters)
    
    # Handle ServiceResult
    if result.success:
        return {
            "success": True,
            "message": result.message,
            "data": result.data,
            "metadata": result.metadata,
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": result.metadata.get("total_count", 0)
            }
        }
    else:
        if result.metadata and result.metadata.get("validation_error"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "errors": result.errors,
                    "code": "VALIDATION_ERROR"
                }
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": result.message,
                    "errors": result.errors,
                    "code": "SYSTEM_ERROR"
                }
            )