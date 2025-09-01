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

from fastapi import APIRouter, Depends, Query, Body, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.finance.capex import ProposalValidator
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams,
    SearchParams,
    PaginationMeta
)

from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.finance.capex.attachment_service import AttachmentService
from core_platform.services.workflow.execution.submission_service import WorkflowSubmissionService

router = APIRouter(prefix="/proposals", tags=["Proposals"])


# ============================================================================
# List Proposals
# ============================================================================
@router.get("")
async def list_proposals(
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List proposals with filters and pagination."""
    
    handler = ServiceHandler(session, current_user)
    
    # Use pagination params properties
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="list_proposals",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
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
    
    # Transform to response format
    items = []
    for proposal in service_result.data.get("items", []):
        item_response = CapExProposalMapper.to_list_item_response(proposal)
        # Convert to dict and remove response metadata fields
        item_dict = item_response.model_dump()
        # Remove response metadata that shouldn't be in list items
        for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
            item_dict.pop(field, None)
        items.append(item_dict)
    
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
# Get Single Proposal
# ============================================================================
@router.get("/{proposal_id}")
async def get_proposal(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get detailed proposal information."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="get_proposal",
        proposal_id=proposal_id,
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
    
    return handler.success_response(
        data=CapExProposalMapper.to_detail_response(service_result.data),
        message="Proposal retrieved successfully"
    )


# ============================================================================
# Create Proposal
# ============================================================================
@router.post("")
async def create_proposal(
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a new CapEx proposal."""
    
    handler = ServiceHandler(session, current_user)
    
    # Validate request
    validated_data = ProposalValidator.validate_creation(request_body)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="create_proposal",
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            user_id=current_user.id,
            **validated_data
        )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
        )
    
    return handler.success_response(
        data=CapExProposalMapper.to_detail_response(service_result.data),
        message="Proposal created successfully",
        status_code=201
    )


# ============================================================================
# Update Proposal
# ============================================================================
@router.patch("/{proposal_id}")
async def update_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update proposal details."""
    
    handler = ServiceHandler(session, current_user)
    
    # Validate update data
    validated_data = ProposalValidator.validate_update(request_body)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="update_proposal",
            proposal_id=proposal_id,
            account_id=current_user.account_id,
            user_id=current_user.id,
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
    
    return handler.success_response(
        data=CapExProposalMapper.to_detail_response(service_result.data),
        message="Proposal updated successfully"
    )


# ============================================================================
# Delete Proposal
# ============================================================================
@router.delete("/{proposal_id}")
async def delete_proposal(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Soft delete a proposal."""
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="delete_proposal",
            proposal_id=proposal_id,
            account_id=current_user.account_id,
            user_id=current_user.id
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
# Submit Proposal for Approval
# ============================================================================
@router.post("/{proposal_id}/submit")
async def submit_proposal(
    proposal_id: UUID,
    submission_data: Dict[str, Any] = Body({}),
    _: bool = Depends(PermissionChecker("proposal.submit")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Submit a proposal for approval workflow."""
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        # First, update proposal status
        service_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="update_proposal_status",
            proposal_id=proposal_id,
            account_id=current_user.account_id,
            status="submitted",
            user_id=current_user.id
        )
        
        if not service_result.success:
            handler.error_response(
                message=service_result.message,
                code="SUBMIT_ERROR"
            )
        
        # Then start workflow
        workflow_result = await handler.execute_service(
            service_class=WorkflowSubmissionService,
            method_name="submit_proposal",
            proposal_id=proposal_id,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            submitted_by=current_user.id,
            **submission_data
        )
        
        if not workflow_result.success:
            handler.error_response(
                message=workflow_result.message,
                code="WORKFLOW_ERROR"
            )
    
    return handler.success_response(
        data={
            "proposal_id": str(proposal_id),
            "workflow_run_id": workflow_result.data.get("workflow_run_id"),
            "status": "submitted"
        },
        message="Proposal submitted for approval"
    )


# ============================================================================
# Upload Attachment
# ============================================================================
@router.post("/{proposal_id}/attachments")
async def upload_attachment(
    proposal_id: UUID,
    file: UploadFile = File(...),
    description: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("proposal.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Upload an attachment to a proposal."""
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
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
# Get Proposal Attachments
# ============================================================================
@router.get("/{proposal_id}/attachments")
async def get_proposal_attachments(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get all attachments for a proposal."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="list_attachments",
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data.get("attachments", []),
        message=f"Found {len(service_result.data.get('attachments', []))} attachments"
    )


# ============================================================================
# Get Proposal Workflow Status
# ============================================================================
@router.get("/{proposal_id}/workflow-status")
async def get_workflow_status(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workflow status for a proposal."""
    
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