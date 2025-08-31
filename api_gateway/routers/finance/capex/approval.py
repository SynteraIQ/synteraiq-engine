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

from core_platform.services.finance.capex.approval_service import ApprovalService
from core_platform.services.finance.capex.approval_matrix_service import ApprovalMatrixService
from core_platform.services.workflow import WorkflowQueryService
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.interfaces.service_protocols import ServiceResultStatus
from api_gateway.middleware.authorization import (
    PermissionChecker,
    require_permission
)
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.read")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """List all approvals for the current user's workspace with optional filters."""
    
    logger.info(
        f"📋 LIST APPROVALS REQUEST: user={current_user.email}, page={page}, "
        f"page_size={page_size}, status={status_filter}, category={category}, "
        f"workspace_id={current_user.workspace_id}",
        extra={
            "user_id": str(current_user.id),
            "action": "list_approvals",
            "filters": {
                "status": status_filter,
                "category": category,
                "page": page,
                "page_size": page_size
            }
        }
    )
    
    try:
        # Get approvals from service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        logger.info(
            f"🚀 Calling approval_service.list_user_approvals with: "
            f"user_id={current_user.id}, workspace_id={current_user.workspace_id}, "
            f"status={status_filter}, category={category}, limit={page_size}, offset={page - 1} * {page_size}"
        )
        result = await approval_service.list_user_approvals(
            user_id=current_user.id,
            workspace_id=current_user.workspace_id,
            status=status_filter,
            category=category,
            limit=page_size,
            offset=(page - 1) * page_size
        )
        
        logger.info(f"📋 Service result: success={result.success}, message={result.message}")
        
        # Handle ServiceResult
        if not result.success:
            logger.error(
                f"❌ LIST APPROVALS SERVICE ERROR: {result.message}",
                extra={
                    "user_id": str(current_user.id),
                    "action": "list_approvals",
                    "errors": result.errors,
                    "service_result": result.success
                }
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": result.message,
                    "errors": result.errors,
                    "code": "SERVICE_ERROR"
                }
            )
        
        # Transform to response format using ApprovalMapper
        # The service already returns enhanced approval data with all fields
        data = result.data or {}
        approvals = data.get("approvals", [])
        logger.info(f"📦 Processing {len(approvals)} approvals from service")
        
        items = []
        for i, approval in enumerate(approvals):
            logger.debug(f"🔄 Mapping approval {i+1}/{len(approvals)}: {approval.get('id', 'unknown')}")
            # Use the ApprovalMapper to ensure consistent formatting
            mapped_approval = ApprovalMapper.to_approval_request_dict(approval)
            items.append(mapped_approval)
        
        response_data = {
            "items": items,
            "total": data.get("total_count", 0),
            "page": page,
            "page_size": page_size,
            "has_next": data.get("has_next", False),
            "has_prev": data.get("has_prev", False)
        }
        
        logger.info(
            f"✅ LIST APPROVALS SUCCESS: returned {len(items)} items out of {data.get('total_count', 0)} total",
            extra={
                "user_id": str(current_user.id),
                "action": "list_approvals",
                "items_count": len(items),
                "total_count": data.get("total_count", 0),
                "success": True
            }
        )
        
        return response_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"💥 UNEXPECTED ERROR listing approvals: {str(e)}",
            extra={
                "user_id": str(current_user.id),
                "action": "list_approvals",
                "error_type": type(e).__name__,
                "filters": {
                    "status": status_filter,
                    "category": category,
                    "page": page,
                    "page_size": page_size
                }
            },
            exc_info=True
        )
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.read")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List pending approvals for the current user.
    
    Returns proposals that are waiting for the user's approval based on their role.
    """
    try:
        logger.info(f"Listing pending approvals for user: {current_user.email}")
        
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
        result = await approval_service.get_approval_requests(
            account_id=current_user.account_id,
            user_id=current_user.id,
            status=validated_filters.get("status"),
            limit=validated_filters["page_size"],
            offset=(validated_filters["page"] - 1) * validated_filters["page_size"]
        )
        
        # Transform to response using mapper
        items = []
        # result is a List[Dict[str, Any]], not a dict with "approvals" key
        for approval_data in result:
            items.append(ApprovalMapper.to_approval_request_dict(approval_data))
        
        total = len(items)  # For now, use the returned items count
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size if total > 0 else 1,
            "has_next": page < ((total + page_size - 1) // page_size),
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
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.read")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval metadata and configuration."""
    try:
        logger.info(f"Getting approval metadata for user: {current_user.email}")
        
        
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.read")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval details for a specific proposal."""
    try:
        logger.info(f"Getting approval details for proposal: {proposal_id}")
        
        
        # Get approval details through service
        approval_service = ApprovalService(session)
        
        # Get workspace from current user
        workspace_id = current_user.workspace_id
        if not workspace_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "User not associated with a workspace",
                    "code": "NO_WORKSPACE"
                }
            )
        
        # Get account from workspace
        workspace_service = WorkspaceService(session)
        workspace = await workspace_service.get_workspace(workspace_id)
        
        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": "Workspace not found",
                    "code": "WORKSPACE_NOT_FOUND"
                }
            )
        
        # Call the get_approval_details method
        result = await approval_service.get_approval_details(
            proposal_id=proposal_id,
            user_id=current_user.id,
            account_id=workspace.account_id
        )
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "GET_DETAILS_FAILED",
                    "errors": result.errors
                }
            )
        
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("proposal.approve")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Approve a proposal."""
    try:
        logger.info(
            f"🔵 APPROVE REQUEST: proposal_id={proposal_id}, user={current_user.email}, "
            f"account_id={current_user.account_id}, workspace_id={current_user.workspace_id}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "approve",
                "request_body": request_body
            }
        )
        
        # Validate request
        logger.info(f"🔍 Validating approval request data: {request_body}")
        is_valid, validated_data, error_msg = ApprovalValidator.validate_approve_proposal(request_body)
        if not is_valid:
            logger.warning(
                f"❌ VALIDATION FAILED: {error_msg}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "error": error_msg,
                    "request_body": request_body
                }
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"✅ Validation successful, validated_data: {validated_data}")
        
        # Approve through service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        # Call the approve_proposal method
        logger.info(
            f"🚀 Calling approval_service.approve_proposal with: "
            f"proposal_id={proposal_id}, user_id={current_user.id}, "
            f"reason={validated_data.get('reason', 'Approved')}"
        )
        result = await approval_service.approve_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=validated_data.get("reason", "Approved"),
            metadata=validated_data.get("metadata", {})
        )
        
        logger.info(f"📋 Service result: status={result.status}, message={result.message}")
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            logger.info(
                f"✅ APPROVAL SUCCESS: proposal_id={proposal_id}, user={current_user.email}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "approve",
                    "success": True
                }
            )
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            logger.error(
                f"❌ APPROVAL FAILED: {result.message}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "approve",
                    "errors": result.errors,
                    "service_status": result.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "APPROVAL_FAILED",
                    "errors": result.errors
                }
            )
        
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
        logger.error(
            f"💥 UNEXPECTED ERROR approving proposal: {str(e)}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "approve",
                "error_type": type(e).__name__,
                "request_body": request_body
            },
            exc_info=True
        )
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("proposal.approve")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Reject a proposal."""
    try:
        logger.info(
            f"🔴 REJECT REQUEST: proposal_id={proposal_id}, user={current_user.email}, "
            f"account_id={current_user.account_id}, workspace_id={current_user.workspace_id}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "reject",
                "request_body": request_body
            }
        )
        
        # Validate request
        logger.info(f"🔍 Validating rejection request data: {request_body}")
        is_valid, validated_data, error_msg = ApprovalValidator.validate_reject_proposal(request_body)
        if not is_valid:
            logger.warning(
                f"❌ VALIDATION FAILED: {error_msg}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "error": error_msg,
                    "request_body": request_body
                }
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"✅ Rejection validation successful, validated_data: {validated_data}")
        
        # Reject through service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        # Call the reject_proposal method
        reason = validated_data.get("reason", "Rejected")
        return_to_step = validated_data.get("return_to_step")
        logger.info(
            f"🚀 Calling approval_service.reject_proposal with: "
            f"proposal_id={proposal_id}, user_id={current_user.id}, "
            f"reason='{reason}', return_to_step={return_to_step}"
        )
        result = await approval_service.reject_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=reason,
            return_to_step=return_to_step,
            metadata=validated_data.get("metadata", {})
        )
        
        logger.info(f"📋 Service result: status={result.status}, message={result.message}")
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            logger.info(
                f"✅ REJECTION SUCCESS: proposal_id={proposal_id}, user={current_user.email}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "reject",
                    "success": True
                }
            )
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            logger.error(
                f"❌ REJECTION FAILED: {result.message}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "reject",
                    "errors": result.errors,
                    "service_status": result.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "REJECTION_FAILED",
                    "errors": result.errors
                }
            )
        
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
        logger.error(
            f"💥 UNEXPECTED ERROR rejecting proposal: {str(e)}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "reject",
                "error_type": type(e).__name__,
                "request_body": request_body
            },
            exc_info=True
        )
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("proposal.review")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Return a proposal for revision."""
    try:
        logger.info(
            f"🟡 RETURN REQUEST: proposal_id={proposal_id}, user={current_user.email}, "
            f"account_id={current_user.account_id}, workspace_id={current_user.workspace_id}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "return",
                "request_body": request_body
            }
        )
        
        # Validate request
        logger.info(f"🔍 Validating return request data: {request_body}")
        is_valid, validated_data, error_msg = ApprovalValidator.validate_return_proposal(request_body)
        if not is_valid:
            logger.warning(
                f"❌ VALIDATION FAILED: {error_msg}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "error": error_msg,
                    "request_body": request_body
                }
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"✅ Return validation successful, validated_data: {validated_data}")
        
        # Return through service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        # Call the return_proposal method
        reason = validated_data.get("reason", "Returned for revision")
        return_to_user_id = validated_data.get("return_to_user_id")
        required_changes = validated_data.get("required_changes")
        logger.info(
            f"🚀 Calling approval_service.return_proposal with: "
            f"proposal_id={proposal_id}, user_id={current_user.id}, "
            f"reason='{reason}', return_to_user_id={return_to_user_id}, "
            f"required_changes={required_changes}"
        )
        result = await approval_service.return_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=reason,
            return_to_user_id=return_to_user_id,
            required_changes=required_changes,
            metadata=validated_data.get("metadata", {})
        )
        
        logger.info(f"📋 Service result: status={result.status}, message={result.message}")
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            logger.info(
                f"✅ RETURN SUCCESS: proposal_id={proposal_id}, user={current_user.email}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "return",
                    "success": True
                }
            )
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            logger.error(
                f"❌ RETURN FAILED: {result.message}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "return",
                    "errors": result.errors,
                    "service_status": result.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "RETURN_FAILED",
                    "errors": result.errors
                }
            )
        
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.manage")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Delegate approval to another user."""
    try:
        logger.info(
            f"🔄 DELEGATE REQUEST: proposal_id={proposal_id}, user={current_user.email}, "
            f"account_id={current_user.account_id}, workspace_id={current_user.workspace_id}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "delegate",
                "request_body": request_body
            }
        )
        
        # Validate request
        logger.info(f"🔍 Validating delegation request data: {request_body}")
        is_valid, validated_data, error_msg = ApprovalValidator.validate_delegate_approval(request_body)
        if not is_valid:
            logger.warning(
                f"❌ VALIDATION FAILED: {error_msg}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "error": error_msg,
                    "request_body": request_body
                }
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"✅ Validation successful, validated_data: {validated_data}")
        
        # Delegate through service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        # Call the delegate_approval method
        logger.info(
            f"🚀 Calling approval_service.delegate_approval with: "
            f"proposal_id={proposal_id}, from_user_id={current_user.id}, "
            f"to_user_id={validated_data.get('to_user_id')}"
        )
        result = await approval_service.delegate_approval(
            proposal_id=proposal_id,
            from_user_id=current_user.id,
            to_user_id=UUID(validated_data.get("to_user_id")),
            reason=validated_data.get("reason"),
            expires_at=validated_data.get("expires_at"),
            metadata=validated_data.get("metadata", {})
        )
        
        logger.info(f"📋 Service result: status={result.status}, message={result.message}")
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            logger.info(
                f"✅ DELEGATION SUCCESS: proposal_id={proposal_id}, "
                f"delegated to user_id={validated_data.get('to_user_id')}",
                extra={
                    "proposal_id": str(proposal_id),
                    "from_user_id": str(current_user.id),
                    "to_user_id": str(validated_data.get('to_user_id')),
                    "action": "delegate",
                    "success": True
                }
            )
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            logger.error(
                f"❌ DELEGATION FAILED: {result.message}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "delegate",
                    "errors": result.errors,
                    "service_status": result.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "DELEGATION_FAILED",
                    "errors": result.errors
                }
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"💥 UNEXPECTED ERROR delegating approval: {str(e)}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "delegate",
                "error_type": type(e).__name__,
                "request_body": request_body
            },
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to delegate approval",
                "code": "DELEGATE_ERROR"
            }
        )


# ============================================================================
# Hold Proposal
# ============================================================================

@router.post("/{proposal_id}/hold")
async def hold_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("proposal.approve")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Put a proposal on hold."""
    try:
        logger.info(
            f"⏸️ HOLD REQUEST: proposal_id={proposal_id}, user={current_user.email}, "
            f"account_id={current_user.account_id}, workspace_id={current_user.workspace_id}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "hold",
                "request_body": request_body
            }
        )
        
        # Extract reason from request body
        reason = request_body.get("reason", "On hold")
        metadata = request_body.get("metadata", {})
        
        logger.info(f"🔍 Hold reason: {reason}")
        
        # Hold through service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        # Call the hold_proposal method
        logger.info(
            f"🚀 Calling approval_service.hold_proposal with: "
            f"proposal_id={proposal_id}, user_id={current_user.id}, reason={reason}"
        )
        result = await approval_service.hold_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=reason,
            metadata=metadata
        )
        
        logger.info(f"📋 Service result: status={result.status}, message={result.message}")
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            logger.info(
                f"✅ HOLD SUCCESS: proposal_id={proposal_id}, user={current_user.email}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "hold",
                    "success": True
                }
            )
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            logger.error(
                f"❌ HOLD FAILED: {result.message}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "hold",
                    "errors": result.errors,
                    "service_status": result.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "HOLD_FAILED",
                    "errors": result.errors
                }
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"💥 UNEXPECTED ERROR holding proposal: {str(e)}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "hold",
                "error_type": type(e).__name__,
                "request_body": request_body
            },
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to hold proposal",
                "code": "HOLD_ERROR"
            }
        )


# ============================================================================
# Release Proposal
# ============================================================================

@router.post("/{proposal_id}/release")
async def release_proposal(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("proposal.approve")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Release a proposal from hold."""
    try:
        logger.info(
            f"▶️ RELEASE REQUEST: proposal_id={proposal_id}, user={current_user.email}, "
            f"account_id={current_user.account_id}, workspace_id={current_user.workspace_id}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "release",
                "request_body": request_body
            }
        )
        
        # Extract reason from request body
        reason = request_body.get("reason", "Released from hold")
        metadata = request_body.get("metadata", {})
        
        logger.info(f"🔍 Release reason: {reason}")
        
        # Release through service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        # Call the release_proposal method
        logger.info(
            f"🚀 Calling approval_service.release_proposal with: "
            f"proposal_id={proposal_id}, user_id={current_user.id}, reason={reason}"
        )
        result = await approval_service.release_proposal(
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=reason,
            metadata=metadata
        )
        
        logger.info(f"📋 Service result: status={result.status}, message={result.message}")
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            logger.info(
                f"✅ RELEASE SUCCESS: proposal_id={proposal_id}, user={current_user.email}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "release",
                    "success": True
                }
            )
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            logger.error(
                f"❌ RELEASE FAILED: {result.message}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "release",
                    "errors": result.errors,
                    "service_status": result.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "RELEASE_FAILED",
                    "errors": result.errors
                }
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"💥 UNEXPECTED ERROR releasing proposal: {str(e)}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "release",
                "error_type": type(e).__name__,
                "request_body": request_body
            },
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to release proposal",
                "code": "RELEASE_ERROR"
            }
        )


# ============================================================================
# Escalate Approval
# ============================================================================

@router.post("/{proposal_id}/escalate")
async def escalate_approval(
    proposal_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.manage")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Escalate approval to higher authority."""
    try:
        logger.info(
            f"⬆️ ESCALATE REQUEST: proposal_id={proposal_id}, user={current_user.email}, "
            f"account_id={current_user.account_id}, workspace_id={current_user.workspace_id}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "escalate",
                "request_body": request_body
            }
        )
        
        # Validate request
        logger.info(f"🔍 Validating escalation request data: {request_body}")
        is_valid, validated_data, error_msg = ApprovalValidator.validate_escalate_approval(request_body)
        if not is_valid:
            logger.warning(
                f"❌ VALIDATION FAILED: {error_msg}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "error": error_msg,
                    "request_body": request_body
                }
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"✅ Validation successful, validated_data: {validated_data}")
        
        # Escalate through service
        logger.info(f"🔧 Creating ApprovalService with session: {type(session)}")
        approval_service = ApprovalService(session)
        
        # Call the escalate_approval method
        logger.info(
            f"🚀 Calling approval_service.escalate_approval with: "
            f"proposal_id={proposal_id}, user_id={current_user.id}, "
            f"escalate_to_role={validated_data.get('escalate_to_role')}"
        )
        result = await approval_service.escalate_approval(
            proposal_id=proposal_id,
            user_id=current_user.id,
            escalate_to_role=validated_data.get("escalate_to_role"),
            reason=validated_data.get("reason"),
            urgent=validated_data.get("urgent", False),
            metadata=validated_data.get("metadata", {})
        )
        
        logger.info(f"📋 Service result: status={result.status}, message={result.message}")
        
        # Check result and return appropriate response
        if result.status == ServiceResultStatus.SUCCESS:
            logger.info(
                f"✅ ESCALATION SUCCESS: proposal_id={proposal_id}, "
                f"escalated to role={validated_data.get('escalate_to_role')}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "escalate_to_role": validated_data.get('escalate_to_role'),
                    "action": "escalate",
                    "success": True
                }
            )
            return {
                "success": True,
                "message": result.message,
                "data": result.data,
                "metadata": result.metadata
            }
        else:
            # Handle failure
            logger.error(
                f"❌ ESCALATION FAILED: {result.message}",
                extra={
                    "proposal_id": str(proposal_id),
                    "user_id": str(current_user.id),
                    "action": "escalate",
                    "errors": result.errors,
                    "service_status": result.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result.message,
                    "code": "ESCALATION_FAILED",
                    "errors": result.errors
                }
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"💥 UNEXPECTED ERROR escalating approval: {str(e)}",
            extra={
                "proposal_id": str(proposal_id),
                "user_id": str(current_user.id),
                "action": "escalate",
                "error_type": type(e).__name__,
                "request_body": request_body
            },
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to escalate approval",
                "code": "ESCALATE_ERROR"
            }
        )


# ============================================================================
# Get Approval History
# ============================================================================

@router.get("/{proposal_id}/history")
async def get_approval_history(
    proposal_id: UUID,
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.read")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval history for a proposal."""
    try:
        logger.info(f"Getting approval history for proposal: {proposal_id}")
        
        
        # Get history through service
        approval_service = ApprovalService(session)
        # TODO: Implement get_approval_history in ApprovalService
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail={"message": "Get approval history not yet implemented", "code": "NOT_IMPLEMENTED"}
        )
        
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.read")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Get approval matrix for a workspace."""
    try:
        logger.info(f"Getting approval matrix for workspace: {workspace_id}")
        
        
        # Get matrix through service
        matrix_service = ApprovalMatrixService(session)
        # TODO: Implement get_approval_matrix in ApprovalMatrixService
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail={"message": "Get approval matrix not yet implemented", "code": "NOT_IMPLEMENTED"}
        )
        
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
    
    # Authorization handled by dependency
    _: bool = Depends(PermissionChecker("approval.manage")),
    
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Create a new approval rule."""
    try:
        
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
        # TODO: Implement create_approval_rule in ApprovalMatrixService
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail={"message": "Create approval rule not yet implemented", "code": "NOT_IMPLEMENTED"}
        )
        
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