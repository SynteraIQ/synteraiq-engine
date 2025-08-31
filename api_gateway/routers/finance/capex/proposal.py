"""
CapEx Proposal Router - Fully Migrated to UnifiedHandler

Complete refactor using UnifiedHandler for:
- Clean, consistent code
- Automatic error handling
- Built-in pagination, caching, transactions
- Simplified service access
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Body, File, UploadFile

from api_gateway.dependencies.unified_handler import (
    UnifiedHandler,
    PaginationParams,
    OperationMode,
    IsolationLevel,
    get_handler,
    readonly_handler,
    transactional_handler,
    cached_handler,
    get_pagination
)
from api_gateway.validators.finance.capex import ProposalValidator
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.finance.capex.attachment_service import AttachmentService
from core_platform.services.workflow.execution.submission_service import WorkflowSubmissionService

router = APIRouter(prefix="/proposals", tags=["Proposals"])


# ============================================================================
# List Proposals
# ============================================================================
@router.get("")
async def list_proposals(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """List proposals with filters and pagination."""
    
    return await handler.paginate(
        operation=handler.service(CapExProposalService).list_proposals,
        pagination=pagination,
        mapper=CapExProposalMapper.to_list_response,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        status=status_filter,
        category=category,
        priority=priority
    )


# ============================================================================
# Get Single Proposal
# ============================================================================
@router.get("/{proposal_id}")
async def get_proposal(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(cached_handler(ttl=60))
) -> Dict[str, Any]:
    """Get detailed proposal information with caching."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).get_proposal,
        operation_name="get_proposal",
        with_cache=True,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        handler.not_found("Proposal", proposal_id)
    
    return CapExProposalMapper.to_detail_response(result)


# ============================================================================
# Create Proposal
# ============================================================================
@router.post("")
async def create_proposal(
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create a new CapEx proposal."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_body,
        validator=ProposalValidator.validate_create
    )
    
    # Execute creation in transaction
    result = await handler.execute(
        operation=handler.service(CapExProposalService).create_proposal,
        operation_name="create_proposal",
        with_transaction=True,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        created_by=handler.current_user.id,
        **validated_data
    )
    
    return handler.success(
        data=CapExProposalMapper.to_detail_response(result),
        message="Proposal created successfully",
        proposal_id=str(result.get("id"))
    )


# ============================================================================
# Update Proposal
# ============================================================================
@router.put("/{proposal_id}")
async def update_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update an existing proposal."""
    
    # Validate update data
    is_valid, validated_data, errors = handler.validate(
        data=request_body,
        validator=ProposalValidator.validate_update
    )
    
    # Execute update
    result = await handler.execute(
        operation=handler.service(CapExProposalService).update_proposal,
        operation_name="update_proposal",
        with_transaction=True,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id,
        updated_by=handler.current_user.id,
        **validated_data
    )
    
    return handler.success(
        data=CapExProposalMapper.to_detail_response(result),
        message="Proposal updated successfully"
    )


# ============================================================================
# Delete Proposal
# ============================================================================
@router.delete("/{proposal_id}")
async def delete_proposal(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.delete")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Soft delete a proposal."""
    
    await handler.execute(
        operation=handler.service(CapExProposalService).delete_proposal,
        operation_name="delete_proposal",
        with_transaction=True,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id,
        deleted_by=handler.current_user.id
    )
    
    return handler.success(
        message="Proposal deleted successfully",
        proposal_id=str(proposal_id)
    )


# ============================================================================
# Submit Proposal to Workflow
# ============================================================================
@router.post("/{proposal_id}/submit")
async def submit_proposal(
    proposal_id: UUID,
    workflow_notes: Optional[str] = Body(None),
    _: bool = Depends(PermissionChecker("proposal.submit")),
    handler: UnifiedHandler = Depends(transactional_handler(IsolationLevel.READ_COMMITTED))
) -> Dict[str, Any]:
    """Submit proposal to approval workflow."""
    
    async with handler.transaction(savepoint=True):
        # Get proposal
        proposal = await handler.execute(
            operation=handler.service(CapExProposalService).get_proposal,
            proposal_id=proposal_id,
            account_id=handler.current_user.account_id
        )
        
        if not proposal:
            handler.not_found("Proposal", proposal_id)
        
        if proposal.get("status") != "draft":
            handler.error("Only draft proposals can be submitted", "INVALID_STATUS")
        
        # Submit to workflow
        workflow_result = await handler.execute(
            operation=handler.service(WorkflowSubmissionService).submit_proposal,
            proposal_id=proposal_id,
            submitted_by=handler.current_user.id,
            notes=workflow_notes
        )
        
        # Update proposal status
        await handler.execute(
            operation=handler.service(CapExProposalService).update_status,
            proposal_id=proposal_id,
            status="submitted",
            workflow_id=workflow_result.get("workflow_id")
        )
    
    return handler.success(
        data={
            "proposal_id": str(proposal_id),
            "workflow_id": workflow_result.get("workflow_id"),
            "status": "submitted"
        },
        message="Proposal submitted to workflow successfully"
    )


# ============================================================================
# Withdraw Proposal
# ============================================================================
@router.post("/{proposal_id}/withdraw")
async def withdraw_proposal(
    proposal_id: UUID,
    reason: str = Body(...),
    _: bool = Depends(PermissionChecker("proposal.withdraw")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Withdraw a submitted proposal."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).withdraw_proposal,
        operation_name="withdraw_proposal",
        with_transaction=True,
        proposal_id=proposal_id,
        withdrawn_by=handler.current_user.id,
        reason=reason
    )
    
    return handler.success(
        data=result,
        message="Proposal withdrawn successfully"
    )


# ============================================================================
# Clone Proposal
# ============================================================================
@router.post("/{proposal_id}/clone")
async def clone_proposal(
    proposal_id: UUID,
    title_suffix: str = Body(" (Copy)"),
    _: bool = Depends(PermissionChecker("proposal.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Clone an existing proposal."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).clone_proposal,
        operation_name="clone_proposal",
        with_transaction=True,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id,
        created_by=handler.current_user.id,
        title_suffix=title_suffix
    )
    
    return handler.success(
        data=CapExProposalMapper.to_detail_response(result),
        message="Proposal cloned successfully",
        original_id=str(proposal_id),
        new_id=str(result.get("id"))
    )


# ============================================================================
# Attachments
# ============================================================================
@router.post("/{proposal_id}/attachments")
async def upload_attachment(
    proposal_id: UUID,
    file: UploadFile = File(...),
    _: bool = Depends(PermissionChecker("proposal.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Upload attachment to proposal."""
    
    # Validate file
    if file.size > 10 * 1024 * 1024:  # 10MB limit
        handler.error("File size exceeds 10MB limit", "FILE_TOO_LARGE")
    
    # Upload file
    result = await handler.execute(
        operation=handler.service(AttachmentService).upload_attachment,
        operation_name="upload_attachment",
        proposal_id=proposal_id,
        file=file,
        uploaded_by=handler.current_user.id
    )
    
    return handler.success(
        data=result,
        message="Attachment uploaded successfully"
    )


@router.get("/{proposal_id}/attachments")
async def list_attachments(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """List all attachments for a proposal."""
    
    result = await handler.execute(
        operation=handler.service(AttachmentService).list_attachments,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id
    )
    
    return {
        "proposal_id": str(proposal_id),
        "attachments": result,
        "total": len(result)
    }


@router.delete("/{proposal_id}/attachments/{attachment_id}")
async def delete_attachment(
    proposal_id: UUID,
    attachment_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Delete an attachment."""
    
    await handler.execute(
        operation=handler.service(AttachmentService).delete_attachment,
        attachment_id=attachment_id,
        proposal_id=proposal_id,
        deleted_by=handler.current_user.id
    )
    
    return handler.success(
        message="Attachment deleted successfully",
        attachment_id=str(attachment_id)
    )


# ============================================================================
# AOP Linkage
# ============================================================================
@router.post("/{proposal_id}/link-aop")
async def link_to_aop(
    proposal_id: UUID,
    aop_project_id: UUID = Body(...),
    _: bool = Depends(PermissionChecker("proposal.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Link proposal to AOP project."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).link_to_aop,
        operation_name="link_to_aop",
        with_transaction=True,
        proposal_id=proposal_id,
        aop_project_id=aop_project_id,
        linked_by=handler.current_user.id
    )
    
    return handler.success(
        data=result,
        message="Proposal linked to AOP project successfully"
    )


@router.delete("/{proposal_id}/link-aop")
async def unlink_from_aop(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Unlink proposal from AOP project."""
    
    await handler.execute(
        operation=handler.service(CapExProposalService).unlink_from_aop,
        proposal_id=proposal_id,
        unlinked_by=handler.current_user.id
    )
    
    return handler.success(
        message="Proposal unlinked from AOP project",
        proposal_id=str(proposal_id)
    )


# ============================================================================
# Bulk Operations
# ============================================================================
@router.post("/bulk-create")
async def bulk_create_proposals(
    proposals: List[Dict[str, Any]] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.create")),
    handler: UnifiedHandler = Depends(get_handler(mode=OperationMode.BULK))
) -> Dict[str, Any]:
    """Create multiple proposals at once."""
    
    # Validate all proposals
    validated_proposals = []
    validation_errors = []
    
    for idx, proposal_data in enumerate(proposals):
        is_valid, validated_data, errors = handler.validate(
            data=proposal_data,
            validator=ProposalValidator.validate_create,
            raise_on_error=False
        )
        
        if is_valid:
            validated_proposals.append(validated_data)
        else:
            validation_errors.append({
                "index": idx,
                "errors": errors
            })
    
    if validation_errors:
        return {
            "success": False,
            "message": f"{len(validation_errors)} proposals failed validation",
            "validation_errors": validation_errors
        }
    
    # Create proposals
    async def create_single(proposal_data: Dict[str, Any]) -> Dict[str, Any]:
        return await handler.service(CapExProposalService).create_proposal(
            account_id=handler.current_user.account_id,
            workspace_id=handler.current_user.workspace_id,
            created_by=handler.current_user.id,
            **proposal_data
        )
    
    results = await handler.bulk_execute(
        items=validated_proposals,
        operation=create_single,
        batch_size=50,
        stop_on_error=False,
        parallel=False  # Sequential for transaction safety
    )
    
    return {
        "success": results["failed"] == 0,
        "message": f"Created {results['succeeded']} proposals",
        "summary": {
            "total": results["total"],
            "created": results["succeeded"],
            "failed": results["failed"],
            "errors": results["errors"][:10]
        }
    }


@router.put("/bulk-update-status")
async def bulk_update_status(
    proposal_ids: List[UUID] = Body(...),
    status: str = Body(...),
    reason: Optional[str] = Body(None),
    _: bool = Depends(PermissionChecker("proposal.update")),
    handler: UnifiedHandler = Depends(get_handler(mode=OperationMode.BULK))
) -> Dict[str, Any]:
    """Update status for multiple proposals."""
    
    # Validate status
    valid_statuses = ["draft", "submitted", "approved", "rejected", "on_hold", "cancelled"]
    if status not in valid_statuses:
        handler.error(f"Invalid status. Must be one of: {', '.join(valid_statuses)}", "INVALID_STATUS")
    
    async def update_single(proposal_id: UUID) -> Dict[str, Any]:
        return await handler.service(CapExProposalService).update_status(
            proposal_id=proposal_id,
            status=status,
            updated_by=handler.current_user.id,
            reason=reason
        )
    
    results = await handler.bulk_execute(
        items=proposal_ids,
        operation=update_single,
        batch_size=100,
        parallel=True,
        max_parallel=10
    )
    
    return {
        "success": results["failed"] == 0,
        "message": f"Updated {results['succeeded']} proposals",
        "summary": results
    }


# ============================================================================
# Search & Analytics
# ============================================================================
@router.get("/search")
async def search_proposals(
    q: str = Query(..., min_length=3, description="Search query"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(cached_handler(ttl=30))
) -> Dict[str, Any]:
    """Search proposals by text."""
    
    result = await handler.paginate(
        operation=handler.service(CapExProposalService).search_proposals,
        pagination=pagination,
        mapper=CapExProposalMapper.to_list_response,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        search_query=q
    )
    
    result["search_query"] = q
    return result


@router.get("/analytics/summary")
async def get_proposal_analytics(
    period: str = Query("month", regex="^(day|week|month|quarter|year)$"),
    _: bool = Depends(PermissionChecker("proposal.analytics")),
    handler: UnifiedHandler = Depends(cached_handler(ttl=300))
) -> Dict[str, Any]:
    """Get proposal analytics and summary statistics."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).get_analytics,
        operation_name="get_analytics",
        with_cache=True,
        workspace_id=handler.current_user.workspace_id,
        period=period
    )
    
    return {
        "period": period,
        "analytics": result,
        "generated_at": datetime.now().isoformat(),
        "cached": handler.get_metrics()["cache_hits"] > 0
    }


@router.get("/analytics/trends")
async def get_proposal_trends(
    days: int = Query(30, ge=7, le=365),
    _: bool = Depends(PermissionChecker("proposal.analytics")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get proposal submission and approval trends."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).get_trends,
        workspace_id=handler.current_user.workspace_id,
        days=days
    )
    
    return {
        "days": days,
        "trends": result,
        "performance": handler.get_metrics()
    }


# ============================================================================
# Workflow Status
# ============================================================================
@router.get("/{proposal_id}/workflow-status")
async def get_workflow_status(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get workflow status for a proposal."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowSubmissionService).get_proposal_workflow_status,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return {
            "proposal_id": str(proposal_id),
            "workflow_status": "not_submitted",
            "message": "Proposal has not been submitted to workflow"
        }
    
    return {
        "proposal_id": str(proposal_id),
        "workflow_status": result.get("status"),
        "workflow_id": result.get("workflow_id"),
        "current_step": result.get("current_step"),
        "progress": result.get("progress"),
        "approvers": result.get("approvers", [])
    }


# ============================================================================
# Comments & Activity
# ============================================================================
@router.post("/{proposal_id}/comments")
async def add_comment(
    proposal_id: UUID,
    comment: str = Body(..., min_length=1, max_length=1000),
    _: bool = Depends(PermissionChecker("proposal.comment")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Add a comment to a proposal."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).add_comment,
        proposal_id=proposal_id,
        user_id=handler.current_user.id,
        comment=comment
    )
    
    return handler.success(
        data=result,
        message="Comment added successfully"
    )


@router.get("/{proposal_id}/comments")
async def get_comments(
    proposal_id: UUID,
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get comments for a proposal."""
    
    return await handler.paginate(
        operation=handler.service(CapExProposalService).get_comments,
        pagination=pagination,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id
    )


@router.get("/{proposal_id}/activity")
async def get_activity_log(
    proposal_id: UUID,
    days: int = Query(30, ge=1, le=365),
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get activity log for a proposal."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).get_activity_log,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id,
        days=days
    )
    
    return {
        "proposal_id": str(proposal_id),
        "activities": result,
        "days": days,
        "total": len(result)
    }


# ============================================================================
# Export & Import
# ============================================================================
@router.get("/export")
async def export_proposals(
    format: str = Query("csv", regex="^(csv|excel|json)$"),
    status: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("proposal.export")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Export proposals to file."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).export_proposals,
        workspace_id=handler.current_user.workspace_id,
        format=format,
        status_filter=status,
        exported_by=handler.current_user.id
    )
    
    return handler.success(
        data={
            "file_url": result.get("file_url"),
            "file_name": result.get("file_name"),
            "format": format,
            "record_count": result.get("count")
        },
        message="Export completed successfully"
    )


@router.post("/import")
async def import_proposals(
    file: UploadFile = File(...),
    _: bool = Depends(PermissionChecker("proposal.import")),
    handler: UnifiedHandler = Depends(get_handler(mode=OperationMode.BULK))
) -> Dict[str, Any]:
    """Import proposals from file."""
    
    # Validate file type
    if not file.filename.endswith(('.csv', '.xlsx', '.xls')):
        handler.error("Invalid file format. Supported: CSV, Excel", "INVALID_FORMAT")
    
    # Parse file
    content = await file.read()
    proposals_data = await handler.execute(
        operation=handler.service(CapExProposalService).parse_import_file,
        file_content=content,
        file_name=file.filename
    )
    
    # Validate and create
    validated_proposals = []
    validation_errors = []
    
    for idx, data in enumerate(proposals_data):
        is_valid, validated_data, errors = handler.validate(
            data=data,
            validator=ProposalValidator.validate_import,
            raise_on_error=False
        )
        
        if is_valid:
            validated_proposals.append(validated_data)
        else:
            validation_errors.append({
                "row": idx + 2,  # +2 for header and 0-index
                "errors": errors
            })
    
    if validation_errors:
        return {
            "success": False,
            "message": "Import validation failed",
            "validation_errors": validation_errors[:50],  # Limit errors shown
            "total_errors": len(validation_errors)
        }
    
    # Import proposals
    async def import_single(proposal_data: Dict[str, Any]) -> Dict[str, Any]:
        return await handler.service(CapExProposalService).create_proposal(
            account_id=handler.current_user.account_id,
            workspace_id=handler.current_user.workspace_id,
            created_by=handler.current_user.id,
            imported=True,
            **proposal_data
        )
    
    results = await handler.bulk_execute(
        items=validated_proposals,
        operation=import_single,
        batch_size=100,
        parallel=False
    )
    
    return {
        "success": results["failed"] == 0,
        "message": f"Imported {results['succeeded']} proposals",
        "summary": {
            "total_rows": len(proposals_data),
            "validated": len(validated_proposals),
            "imported": results["succeeded"],
            "failed": results["failed"],
            "errors": results["errors"][:10]
        }
    }


# ============================================================================
# Templates
# ============================================================================
@router.get("/templates")
async def list_templates(
    category: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(cached_handler(ttl=3600))
) -> Dict[str, Any]:
    """List available proposal templates."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).list_templates,
        operation_name="list_templates",
        with_cache=True,
        workspace_id=handler.current_user.workspace_id,
        category=category
    )
    
    return {
        "templates": result,
        "total": len(result),
        "cached": handler.get_metrics()["cache_hits"] > 0
    }


@router.post("/from-template")
async def create_from_template(
    template_id: UUID = Body(...),
    overrides: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("proposal.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create proposal from template."""
    
    result = await handler.execute(
        operation=handler.service(CapExProposalService).create_from_template,
        operation_name="create_from_template",
        with_transaction=True,
        template_id=template_id,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        created_by=handler.current_user.id,
        overrides=overrides
    )
    
    return handler.success(
        data=CapExProposalMapper.to_detail_response(result),
        message="Proposal created from template successfully",
        template_id=str(template_id)
    )