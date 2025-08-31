"""
Approval Router - Migrated to UnifiedHandler

Complete migration to the new UnifiedHandler pattern.
Cleaner, more powerful, and standardized across all routers.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Body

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
from api_gateway.validators.finance.capex.approval import ApprovalValidator
from api_gateway.mappers.finance.capex.approval import ApprovalMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.finance.capex.approval_service import ApprovalService
from core_platform.services.finance.capex.approval_matrix_service import ApprovalMatrixService
from core_platform.services.workflow import WorkflowQueryService
from core_platform.services.finance.capex import CapExProposalService

router = APIRouter(prefix="/approvals", tags=["Approvals"])


# ============================================================================
# List All Approvals
# ============================================================================
@router.get("/")
async def list_all_approvals(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("approval.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """List all approvals for the current user's workspace with filters and pagination."""
    
    return await handler.paginate(
        operation=handler.service(ApprovalService).list_user_approvals,
        pagination=pagination,
        mapper=ApprovalMapper.to_approval_request_dict,
        user_id=handler.current_user.id,
        workspace_id=handler.current_user.workspace_id,
        status=status_filter,
        category=category
    )


# ============================================================================
# List Pending Approvals
# ============================================================================
@router.get("/pending")
async def list_pending_approvals(
    status_filter: Optional[str] = Query(None, alias="status"),
    category: Optional[str] = Query(None),
    amount_min: Optional[float] = Query(None, description="Minimum amount filter"),
    amount_max: Optional[float] = Query(None, description="Maximum amount filter"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("approval.read")),
    handler: UnifiedHandler = cached_handler(ttl=60)
) -> Dict[str, Any]:
    """List pending approvals for the current user with caching."""
    
    # Validate filters
    if amount_min and amount_max and amount_min > amount_max:
        handler.error("Minimum amount cannot be greater than maximum amount", "INVALID_FILTER")
    
    result = await handler.execute(
        operation=handler.service(ApprovalService).get_approval_requests,
        operation_name="get_pending_approvals",
        with_cache=True,
        account_id=handler.current_user.account_id,
        user_id=handler.current_user.id,
        status=status_filter or "pending",
        amount_min=amount_min,
        amount_max=amount_max,
        limit=pagination.limit,
        offset=pagination.offset
    )
    
    items = [ApprovalMapper.to_approval_request_dict(item) for item in result]
    
    return {
        "items": items,
        "total": len(items),
        "page": pagination.page,
        "page_size": pagination.size,
        "total_pages": (len(items) + pagination.size - 1) // pagination.size if items else 1,
        "has_next": False,  # Would need total count from service
        "has_prev": pagination.page > 1
    }


# ============================================================================
# Get Approval Metadata
# ============================================================================
@router.get("/metadata")
async def get_approval_metadata(
    _: bool = Depends(PermissionChecker("approval.read")),
    handler: UnifiedHandler = Depends(cached_handler(ttl=300))
) -> Dict[str, Any]:
    """Get approval metadata and configuration with caching."""
    
    result = await handler.execute(
        operation=handler.service(ApprovalService).get_approval_metadata,
        operation_name="get_approval_metadata",
        with_cache=True,
        workspace_id=handler.current_user.workspace_id
    )
    
    return handler.success(
        data=result,
        message="Metadata retrieved successfully",
        cached=handler.get_metrics()["cache_hits"] > 0
    )


# ============================================================================
# Get Single Approval Request
# ============================================================================
@router.get("/requests/{proposal_id}")
async def get_approval_request(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("approval.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get detailed approval request for a specific proposal."""
    
    result = await handler.execute(
        operation=handler.service(ApprovalService).get_approval_request_details,
        proposal_id=proposal_id,
        user_id=handler.current_user.id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        handler.not_found("Approval request", proposal_id)
    
    return ApprovalMapper.to_detail_response(result)


# ============================================================================
# Get Approval Chain
# ============================================================================
@router.get("/{proposal_id}/chain")
async def get_approval_chain(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("approval.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get the complete approval chain for a proposal."""
    
    result = await handler.execute(
        operation=handler.service(ApprovalService).get_approval_chain,
        proposal_id=proposal_id,
        account_id=handler.current_user.account_id
    )
    
    return {
        "proposal_id": str(proposal_id),
        "chain": result.get("chain", []),
        "current_level": result.get("current_level"),
        "total_levels": result.get("total_levels"),
        "status": result.get("status")
    }


# ============================================================================
# Approve Proposal
# ============================================================================
@router.post("/{proposal_id}/approve")
async def approve_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("proposal.approve")),
    handler: UnifiedHandler = Depends(transactional_handler(IsolationLevel.READ_COMMITTED))
) -> Dict[str, Any]:
    """Approve a proposal with transaction safety."""
    
    # Validate request
    is_valid, validated_data, errors = handler.validate(
        data=request_body,
        validator=ApprovalValidator.validate_approve_proposal
    )
    
    # Execute approval
    result = await handler.execute(
        operation=handler.service(ApprovalService).approve_proposal,
        operation_name="approve_proposal",
        with_transaction=True,
        with_retry=True,
        proposal_id=proposal_id,
        user_id=handler.current_user.id,
        reason=validated_data.get("reason", "Approved"),
        metadata=validated_data.get("metadata", {})
    )
    
    return handler.success(
        data=result,
        message="Proposal approved successfully",
        proposal_id=str(proposal_id),
        approved_at=datetime.now().isoformat()
    )


# ============================================================================
# Reject Proposal
# ============================================================================
@router.post("/{proposal_id}/reject")
async def reject_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.approve")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Reject a proposal."""
    
    # Validate
    is_valid, validated_data, errors = handler.validate(
        data=request_body,
        validator=ApprovalValidator.validate_reject_proposal
    )
    
    if not validated_data.get("reason"):
        handler.error("Rejection reason is required", "MISSING_REASON")
    
    # Execute rejection
    result = await handler.execute(
        operation=handler.service(ApprovalService).reject_proposal,
        operation_name="reject_proposal",
        with_transaction=True,
        proposal_id=proposal_id,
        user_id=handler.current_user.id,
        reason=validated_data["reason"],
        metadata=validated_data.get("metadata", {})
    )
    
    return handler.success(
        data=result,
        message="Proposal rejected",
        proposal_id=str(proposal_id),
        rejected_at=datetime.now().isoformat()
    )


# ============================================================================
# Request Changes
# ============================================================================
@router.post("/{proposal_id}/request-changes")
async def request_changes(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.approve")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Request changes to a proposal."""
    
    # Validate
    is_valid, validated_data, errors = handler.validate(
        data=request_body,
        validator=ApprovalValidator.validate_request_changes
    )
    
    if not validated_data.get("changes_requested"):
        handler.error("Changes description is required", "MISSING_CHANGES")
    
    result = await handler.execute(
        operation=handler.service(ApprovalService).request_changes,
        operation_name="request_changes",
        proposal_id=proposal_id,
        user_id=handler.current_user.id,
        changes_requested=validated_data["changes_requested"],
        metadata=validated_data.get("metadata", {})
    )
    
    return handler.success(
        data=result,
        message="Changes requested successfully",
        proposal_id=str(proposal_id)
    )


# ============================================================================
# Escalate Approval
# ============================================================================
@router.post("/{proposal_id}/escalate")
async def escalate_approval(
    proposal_id: UUID,
    escalation_reason: str = Body(...),
    _: bool = Depends(PermissionChecker("proposal.escalate")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Escalate an approval to higher authority."""
    
    result = await handler.execute(
        operation=handler.service(ApprovalService).escalate_approval,
        operation_name="escalate_approval",
        proposal_id=proposal_id,
        user_id=handler.current_user.id,
        reason=escalation_reason
    )
    
    return handler.success(
        data=result,
        message="Approval escalated successfully",
        proposal_id=str(proposal_id)
    )


# ============================================================================
# Delegate Approval
# ============================================================================
@router.post("/{proposal_id}/delegate")
async def delegate_approval(
    proposal_id: UUID,
    delegate_to: UUID = Body(..., description="User ID to delegate to"),
    note: Optional[str] = Body(None, description="Delegation note"),
    _: bool = Depends(PermissionChecker("proposal.delegate")),
    handler: UnifiedHandler = Depends(transactional_handler(IsolationLevel.SERIALIZABLE))
) -> Dict[str, Any]:
    """Delegate approval to another user."""
    
    async with handler.transaction(savepoint=True):
        # Verify current user has approval rights
        approval = await handler.execute(
            operation=handler.service(ApprovalService).get_user_approval,
            proposal_id=proposal_id,
            user_id=handler.current_user.id
        )
        
        if not approval:
            handler.not_found("Approval", proposal_id)
        
        # Delegate
        result = await handler.execute(
            operation=handler.service(ApprovalService).delegate_approval,
            proposal_id=proposal_id,
            from_user_id=handler.current_user.id,
            to_user_id=delegate_to,
            note=note
        )
    
    return handler.success(
        data=result,
        message="Approval delegated successfully",
        delegated_to=str(delegate_to)
    )


# ============================================================================
# Bulk Operations
# ============================================================================
@router.post("/bulk-approve")
async def bulk_approve_proposals(
    proposal_ids: List[UUID] = Body(..., description="List of proposal IDs"),
    reason: str = Body("Bulk approved"),
    _: bool = Depends(PermissionChecker("proposal.approve")),
    handler: UnifiedHandler = Depends(get_handler(mode=OperationMode.BULK))
) -> Dict[str, Any]:
    """Approve multiple proposals at once."""
    
    async def approve_single(proposal_id: UUID) -> Dict[str, Any]:
        return await handler.service(ApprovalService).approve_proposal(
            proposal_id=proposal_id,
            user_id=handler.current_user.id,
            reason=reason
        )
    
    results = await handler.bulk_execute(
        items=proposal_ids,
        operation=approve_single,
        batch_size=50,
        stop_on_error=False,
        parallel=True,
        max_parallel=5
    )
    
    return {
        "success": results["failed"] == 0,
        "message": f"Processed {results['processed']} proposals",
        "summary": {
            "total": results["total"],
            "approved": results["succeeded"],
            "failed": results["failed"],
            "errors": results["errors"][:10] if results["errors"] else []
        }
    }


@router.post("/bulk-reject")
async def bulk_reject_proposals(
    proposal_ids: List[UUID] = Body(...),
    reason: str = Body(..., description="Rejection reason"),
    _: bool = Depends(PermissionChecker("proposal.approve")),
    handler: UnifiedHandler = Depends(get_handler(mode=OperationMode.BULK))
) -> Dict[str, Any]:
    """Reject multiple proposals at once."""
    
    async def reject_single(proposal_id: UUID) -> Dict[str, Any]:
        return await handler.service(ApprovalService).reject_proposal(
            proposal_id=proposal_id,
            user_id=handler.current_user.id,
            reason=reason
        )
    
    results = await handler.bulk_execute(
        items=proposal_ids,
        operation=reject_single,
        batch_size=50,
        stop_on_error=False,
        parallel=True,
        max_parallel=5
    )
    
    return {
        "success": results["failed"] == 0,
        "message": f"Processed {results['processed']} proposals",
        "summary": {
            "total": results["total"],
            "rejected": results["succeeded"],
            "failed": results["failed"],
            "errors": results["errors"][:10]
        }
    }


# ============================================================================
# Approval Matrix Management
# ============================================================================
@router.get("/matrix")
async def get_approval_matrix(
    category: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("approval.read")),
    handler: UnifiedHandler = Depends(cached_handler(ttl=3600))
) -> Dict[str, Any]:
    """Get approval matrix configuration with heavy caching."""
    
    result = await handler.execute(
        operation=handler.service(ApprovalMatrixService).get_matrix,
        operation_name="get_approval_matrix",
        with_cache=True,
        cache_key=f"matrix_{handler.current_user.workspace_id}_{category}",
        workspace_id=handler.current_user.workspace_id,
        category=category
    )
    
    return handler.success(
        data=result,
        message="Approval matrix retrieved",
        cached=handler.get_metrics()["cache_hits"] > 0,
        cache_ttl=3600
    )


@router.put("/matrix")
async def update_approval_matrix(
    matrix_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("approval.admin")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update approval matrix configuration."""
    
    is_valid, validated_data, errors = handler.validate(
        data=matrix_data,
        validator=ApprovalValidator.validate_matrix_update
    )
    
    result = await handler.execute(
        operation=handler.service(ApprovalMatrixService).update_matrix,
        operation_name="update_approval_matrix",
        with_transaction=True,
        workspace_id=handler.current_user.workspace_id,
        updated_by=handler.current_user.id,
        **validated_data
    )
    
    return handler.success(
        data=result,
        message="Approval matrix updated successfully"
    )


@router.delete("/matrix/{matrix_id}")
async def delete_approval_matrix(
    matrix_id: UUID,
    _: bool = Depends(PermissionChecker("approval.admin")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Delete approval matrix configuration."""
    
    await handler.execute(
        operation=handler.service(ApprovalMatrixService).delete_matrix,
        matrix_id=matrix_id,
        workspace_id=handler.current_user.workspace_id
    )
    
    return handler.success(
        message="Approval matrix deleted successfully",
        matrix_id=str(matrix_id)
    )


# ============================================================================
# Analytics & Reporting
# ============================================================================
@router.get("/analytics")
async def get_approval_analytics(
    period: str = Query("month", regex="^(week|month|quarter|year)$"),
    _: bool = Depends(PermissionChecker("approval.analytics")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get approval analytics and trends."""
    
    async with handler.transaction():
        stats = await handler.execute(
            operation=handler.service(ApprovalService).get_approval_stats,
            workspace_id=handler.current_user.workspace_id,
            period=period
        )
        
        trends = await handler.execute(
            operation=handler.service(ApprovalService).get_approval_trends,
            workspace_id=handler.current_user.workspace_id,
            period=period
        )
        
        bottlenecks = await handler.execute(
            operation=handler.service(ApprovalService).identify_bottlenecks,
            workspace_id=handler.current_user.workspace_id
        )
    
    return {
        "period": period,
        "statistics": stats,
        "trends": trends,
        "bottlenecks": bottlenecks,
        "generated_at": datetime.now().isoformat(),
        "performance": handler.get_metrics()
    }


@router.get("/history")
async def get_approval_history(
    days: int = Query(30, ge=1, le=365),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("approval.read")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Get approval history for the user."""
    
    result = await handler.paginate(
        operation=handler.service(ApprovalService).get_approval_history,
        pagination=pagination,
        mapper=ApprovalMapper.to_history_item,
        user_id=handler.current_user.id,
        workspace_id=handler.current_user.workspace_id,
        days=days
    )
    
    result["performance"] = handler.get_metrics()
    return result