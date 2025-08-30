"""
Approval Router - Clean Architecture Implementation

Clean architecture pattern:
- No Pydantic models in router signatures
- All business logic in service layer
- Uses Dict[str, Any] for request/response
- Validator handles input validation
- Mapper transforms service results
"""

import logging
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session
from api_gateway.validators.finance.capex.approval import ApprovalValidator
from api_gateway.mappers.finance.capex.approval import ApprovalMapper

from core_platform.services.workflow.approval_service import ApprovalService
from core_platform.services.workflow.approval_matrix_service import ApprovalMatrixService
from core_platform.services.workflow.query_service import WorkflowQueryService
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.core.rbac_service import RbacService
from core_platform.exceptions.business import (
    ResourceNotFoundException,
    ValidationException,
    UnauthorizedException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/approvals", tags=["Approvals"])


# ============================================================================
# List All Approvals (Base Route)
# ============================================================================

@router.get("/")
async def list_all_approvals(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status (pending, approved, rejected)"),
    category: Optional[str] = Query(None, description="Filter by category"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """List all approvals for the current user's workspace with optional filters."""
    
    logger.info(f"Listing approvals for user {current_user.email}")
    
    try:
        # Check permission
        rbac_service = RbacService(session=session, current_user_id=current_user.id)
        has_permission, _, message = await rbac_service.check_user_permission(
            user_id=current_user.id,
            permission_key="approval.read"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"message": f"Access denied. {message}", "code": "PERMISSION_DENIED"}
            )
        
        # Get approvals from service
        approval_service = ApprovalService(session)
        result = await approval_service.list_user_approvals(
            user_id=current_user.id,
            workspace_id=current_user.workspace_id,
            status=status_filter,
            category=category,
            limit=page_size,
            offset=(page - 1) * page_size
        )
        
        # Transform to response format
        items = []
        for approval in result.get("approvals", []):
            items.append({
                "proposal_id": approval.get("proposal_id", approval.get("id")),
                "proposal_name": approval.get("name", "Untitled Proposal"),
                "title": approval.get("name", "Untitled Proposal"),  # Backward compatibility
                "amount": approval.get("amount", 0),
                "category": approval.get("category", ""),
                "status": approval.get("status", ""),
                "priority": approval.get("priority", "medium"),
                "submitted_at": approval.get("submitted_at") or approval.get("created_at", ""),
                "approver": approval.get("requester_name", "Unknown"),
                "current_level": approval.get("current_step", "Pending")
            })
        
        return {
            "items": items,
            "total": result.get("total_count", 0),
            "page": page,
            "page_size": page_size,
            "has_next": result.get("has_next", False),
            "has_prev": result.get("has_prev", False)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing approvals: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Failed to list approvals", "code": "INTERNAL_ERROR"}
        )


# ============================================================================
# List Pending Approvals
# ============================================================================

@router.get("/pending")
async def list_pending_approvals(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    amount_min: Optional[float] = Query(None, description="Minimum amount filter"),
    amount_max: Optional[float] = Query(None, description="Maximum amount filter"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List pending approvals for the current user.
    
    Returns proposals that are waiting for the user's approval based on their role.
    """
    try:
        logger.info(f"Listing pending approvals for user: {current_user.email}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.read"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view approvals",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate filters
        is_valid, validated_filters, error_msg = ApprovalValidator.validate_list_filters(
            status=status_filter,
            category=category,
            amount_min=amount_min,
            amount_max=amount_max,
            page=page,
            page_size=page_size
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": error_msg,
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Get pending approvals through service
        approval_service = ApprovalService(session)
        result = await approval_service.get_pending_approvals(
            user_id=current_user.id,
            workspace_id=current_user.workspace_id,
            filters=validated_filters,
            limit=validated_filters["page_size"],
            offset=(validated_filters["page"] - 1) * validated_filters["page_size"]
        )
        
        # Transform to response using mapper
        items = []
        for approval_data in result.get("approvals", []):
            items.append(ApprovalMapper.to_approval_request_dict(approval_data))
        
        return {
            "items": items,
            "total": result.get("total", 0),
            "page": page,
            "page_size": page_size,
            "total_pages": (result.get("total", 0) + page_size - 1) // page_size if result.get("total", 0) > 0 else 1,
            "has_next": page < ((result.get("total", 0) + page_size - 1) // page_size),
            "has_prev": page > 1
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing pending approvals: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to list pending approvals",
                "code": "LIST_ERROR"
            }
        )


# ============================================================================
# Get Approval Metadata
# ============================================================================

@router.get("/metadata")
async def get_approval_metadata(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval metadata and configuration."""
    try:
        logger.info(f"Getting approval metadata for user: {current_user.email}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.read"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view approval metadata",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        return {
            "status_options": [
                {"value": "pending", "label": "Pending Approval", "description": "Waiting for approval"},
                {"value": "approved", "label": "Approved", "description": "Approved by all required approvers"},
                {"value": "rejected", "label": "Rejected", "description": "Rejected by an approver"}
            ],
            "category_options": [
                {"value": "budgeted", "label": "Budgeted", "description": "Part of approved budget/AOP"},
                {"value": "unbudgeted", "label": "Unbudgeted", "description": "Additional request outside budget"}
            ],
            "priority_levels": [
                {"value": "low", "label": "Low", "description": "Standard processing"},
                {"value": "medium", "label": "Medium", "description": "Normal priority"},
                {"value": "high", "label": "High", "description": "Expedited processing"},
                {"value": "critical", "label": "Critical", "description": "Urgent approval required"}
            ],
            "approval_actions": [
                {"value": "approve", "label": "Approve", "description": "Approve this proposal"},
                {"value": "reject", "label": "Reject", "description": "Reject this proposal"},
                {"value": "return", "label": "Return for Revision", "description": "Return to submitter for changes"},
                {"value": "delegate", "label": "Delegate", "description": "Delegate to another approver"}
            ],
            "user_context": {
                "user_id": str(current_user.id),
                "email": current_user.email,
                "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
                "permissions": current_user.permissions
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting approval metadata: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get approval metadata",
                "code": "METADATA_ERROR"
            }
        )


# ============================================================================
# Get Approval Details
# ============================================================================

@router.get("/{proposal_id}")
async def get_approval_details(
    proposal_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval details for a specific proposal."""
    try:
        logger.info(f"Getting approval details for proposal: {proposal_id}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.read"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view approval details",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Get approval details through service
        approval_service = ApprovalService(session)
        approval_data = await approval_service.get_approval_details(
            proposal_id=proposal_id,
            user_id=current_user.id
        )
        
        if not approval_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": f"Approval not found for proposal {proposal_id}",
                    "code": "APPROVAL_NOT_FOUND"
                }
            )
        
        # Transform to response using mapper
        return ApprovalMapper.to_approval_request_dict(approval_data)
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error getting approval details: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get approval details",
                "code": "GET_ERROR"
            }
        )


# ============================================================================
# Approve Proposal
# ============================================================================

@router.post("/{proposal_id}/approve")
async def approve_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Approve a proposal."""
    try:
        logger.info(f"Approving proposal {proposal_id} by user {current_user.email}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.approve"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to approve proposals",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = ApprovalValidator.validate_approve_proposal(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Approve through service
        approval_service = ApprovalService(session)
        result = await approval_service.approve_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            comments=validated_data.get("comments"),
            conditions=validated_data.get("conditions", []),
            metadata=validated_data.get("metadata", {})
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.get("message", "Failed to approve proposal"),
                    "code": "APPROVAL_FAILED"
                }
            )
        
        logger.info(f"Proposal {proposal_id} approved successfully")
        
        return {
            "success": True,
            "message": "Proposal approved successfully",
            "workflow_status": result.get("workflow_status"),
            "next_step": result.get("next_step"),
            "metadata": result.get("metadata", {})
        }
        
    except HTTPException:
        raise
    except UnauthorizedException as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": str(e),
                "code": "UNAUTHORIZED"
            }
        )
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error approving proposal: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to approve proposal",
                "code": "APPROVE_ERROR"
            }
        )


# ============================================================================
# Reject Proposal
# ============================================================================

@router.post("/{proposal_id}/reject")
async def reject_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Reject a proposal."""
    try:
        logger.info(f"Rejecting proposal {proposal_id} by user {current_user.email}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.reject"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to reject proposals",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = ApprovalValidator.validate_reject_proposal(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Reject through service
        approval_service = ApprovalService(session)
        result = await approval_service.reject_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=validated_data["reason"],
            return_to_step=validated_data.get("return_to_step"),
            metadata=validated_data.get("metadata", {})
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.get("message", "Failed to reject proposal"),
                    "code": "REJECTION_FAILED"
                }
            )
        
        logger.info(f"Proposal {proposal_id} rejected successfully")
        
        return {
            "success": True,
            "message": "Proposal rejected successfully",
            "workflow_status": result.get("workflow_status"),
            "metadata": result.get("metadata", {})
        }
        
    except HTTPException:
        raise
    except UnauthorizedException as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": str(e),
                "code": "UNAUTHORIZED"
            }
        )
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error rejecting proposal: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to reject proposal",
                "code": "REJECT_ERROR"
            }
        )


# ============================================================================
# Return Proposal for Revision
# ============================================================================

@router.post("/{proposal_id}/return")
async def return_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Return a proposal for revision."""
    try:
        logger.info(f"Returning proposal {proposal_id} by user {current_user.email}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.return"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to return proposals",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = ApprovalValidator.validate_return_proposal(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Return through service
        approval_service = ApprovalService(session)
        result = await approval_service.return_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=validated_data["reason"],
            return_to_user_id=validated_data.get("return_to_user_id"),
            required_changes=validated_data.get("required_changes", []),
            metadata=validated_data.get("metadata", {})
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.get("message", "Failed to return proposal"),
                    "code": "RETURN_FAILED"
                }
            )
        
        logger.info(f"Proposal {proposal_id} returned for revision")
        
        return {
            "success": True,
            "message": "Proposal returned for revision",
            "returned_to": result.get("returned_to"),
            "workflow_status": result.get("workflow_status"),
            "metadata": result.get("metadata", {})
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error returning proposal: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to return proposal",
                "code": "RETURN_ERROR"
            }
        )


# ============================================================================
# Delegate Approval
# ============================================================================

@router.post("/{proposal_id}/delegate")
async def delegate_approval(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Delegate approval to another user."""
    try:
        logger.info(f"Delegating approval for proposal {proposal_id} by user {current_user.email}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.delegate"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to delegate approvals",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = ApprovalValidator.validate_delegate_approval(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Delegate through service
        approval_service = ApprovalService(session)
        result = await approval_service.delegate_approval(
            proposal_id=proposal_id,
            from_user_id=current_user.id,
            to_user_id=validated_data["delegate_to_user_id"],
            reason=validated_data.get("reason"),
            expires_at=validated_data.get("expires_at"),
            metadata=validated_data.get("metadata", {})
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.get("message", "Failed to delegate approval"),
                    "code": "DELEGATION_FAILED"
                }
            )
        
        logger.info(f"Approval delegated successfully for proposal {proposal_id}")
        
        return {
            "success": True,
            "message": "Approval delegated successfully",
            "delegated_to": result.get("delegated_to"),
            "expires_at": result.get("expires_at"),
            "metadata": result.get("metadata", {})
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error delegating approval: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to delegate approval",
                "code": "DELEGATE_ERROR"
            }
        )


# ============================================================================
# Get Approval History
# ============================================================================

@router.get("/{proposal_id}/history")
async def get_approval_history(
    proposal_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval history for a proposal."""
    try:
        logger.info(f"Getting approval history for proposal: {proposal_id}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.read"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view approval history",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Get history through service
        approval_service = ApprovalService(session)
        history = await approval_service.get_approval_history(proposal_id)
        
        # Transform to response using mapper
        return ApprovalMapper.to_approval_history_dict(history)
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error getting approval history: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get approval history",
                "code": "HISTORY_ERROR"
            }
        )


# ============================================================================
# Get Approval Matrix
# ============================================================================

@router.get("/matrix/{workspace_id}")
async def get_approval_matrix(
    workspace_id: UUID,
    category: Optional[str] = Query(None, description="Filter by category"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval matrix for a workspace."""
    try:
        logger.info(f"Getting approval matrix for workspace: {workspace_id}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.matrix.read"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view approval matrix",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Get matrix through service
        matrix_service = ApprovalMatrixService(session)
        matrix_data = await matrix_service.get_approval_matrix(
            workspace_id=workspace_id,
            category=category
        )
        
        if not matrix_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": "Approval matrix not found",
                    "code": "MATRIX_NOT_FOUND"
                }
            )
        
        # Transform to response using mapper
        return ApprovalMapper.to_approval_matrix_dict(matrix_data)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting approval matrix: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get approval matrix",
                "code": "MATRIX_ERROR"
            }
        )


# ============================================================================
# Create Approval Rule
# ============================================================================

@router.post("/rules", status_code=status.HTTP_201_CREATED)
async def create_approval_rule(
    request_body: Dict[str, Any] = Body(...),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Create a new approval rule."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission(
            user_id=current_user.id,
            permission_key="approval.matrix.create"
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to create approval rules",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = ApprovalValidator.validate_create_rule(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"Creating approval rule: {validated_data['name']}")
        
        # Create rule through service
        matrix_service = ApprovalMatrixService(session)
        rule = await matrix_service.create_approval_rule(
            workspace_id=current_user.workspace_id,
            rule_data=validated_data,
            created_by=current_user.id
        )
        
        logger.info(f"Approval rule created successfully: {rule.name}")
        
        # Transform to response using mapper
        return ApprovalMapper.to_approval_rule_dict(rule)
        
    except HTTPException:
        raise
    except ValidationException as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Error creating approval rule: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to create approval rule",
                "code": "CREATE_ERROR"
            }
        )