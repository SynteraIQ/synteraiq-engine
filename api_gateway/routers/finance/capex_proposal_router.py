"""
CapEx Proposal Router for API Gateway

Handles CapEx proposal management endpoints with multi-currency support.
All monetary values in responses are in account's base currency unless specified.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request, File, UploadFile
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.finance import ProposalCategory, ProposalStatus
from core_platform.services.token_service import decode_token
from assistants.finance.services import CapExProposalService
from assistants.finance.services.finance_config_service import get_finance_config_service
from assistants.finance.schemas.capex_proposal_schema import (
    CapExProposalCreate,
    CapExProposalUpdate,
    CapExProposalResponse,
    CapExProposalListItem,
    CapExProposalListResponse,
    CapExProposalDashboardMetrics,
    CapExProposalSubmit,
    CapExProposalApprove,
    CapExProposalReject,
    CapExProposalFilter
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/capex/proposals", tags=["CapEx Proposals"])
security = HTTPBearer()


# ============================================================================
# Dependencies
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Get current user from JWT token.
    
    Args:
        credentials: Bearer token from Authorization header
        
    Returns:
        Decoded JWT payload
        
    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        return payload
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )


async def get_account_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
    """
    Extract account ID from current user.
    
    Args:
        current_user: Decoded JWT payload
        
    Returns:
        Account UUID
        
    Raises:
        HTTPException: If account_id not in token
    """
    account_id = current_user.get("account_id")
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No account associated with user"
        )
    return UUID(account_id)


async def get_user_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
    """
    Extract user ID from current user.
    
    Args:
        current_user: Decoded JWT payload
        
    Returns:
        User UUID
        
    Raises:
        HTTPException: If user_id not in token
    """
    user_id = current_user.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No user ID in authentication token"
        )
    return UUID(user_id)


# ============================================================================
# Dashboard and Static Endpoints (before dynamic routes)
# ============================================================================

@router.get(
    "/dashboard",
    response_model=CapExProposalDashboardMetrics,
    summary="Dashboard Summary",
    description="Get dashboard summary with counts by status. All monetary values in base currency."
)
async def get_dashboard_metrics(
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get dashboard metrics for CapEx proposals.
    
    All monetary values are computed in account's base currency.
    
    Args:
        department_id: Optional department filter
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        Dashboard metrics with counts and totals
    """
    service = CapExProposalService(session)
    
    # Get statistics
    stats = await service.get_proposal_statistics(account_id, department_id)
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    # Build metrics response
    metrics = CapExProposalDashboardMetrics(
        base_currency=base_currency,
        currency_note=f"All monetary values are in {base_currency}",
        total_proposals=stats.get('total_proposals', 0),
        by_status=stats.get('by_status', {}),
        by_category=stats.get('by_category', {}),
        total_budget_requested=Decimal(str(stats.get('total_budget_requested', 0))),
        budget_by_status={
            k: Decimal(str(v)) 
            for k, v in stats.get('total_budget_by_status', {}).items()
        },
        budget_by_category={
            k: Decimal(str(v)) 
            for k, v in stats.get('total_budget_by_category', {}).items()
        }
    )
    
    # Set specific counts
    for status_name, count in metrics.by_status.items():
        if status_name == ProposalStatus.DRAFT.value:
            metrics.draft_count = count
        elif status_name == ProposalStatus.SUBMITTED.value:
            metrics.submitted_count = count
        elif status_name == ProposalStatus.PENDING_APPROVAL.value:
            metrics.pending_approval_count = count
        elif status_name == ProposalStatus.APPROVED.value:
            metrics.approved_count = count
        elif status_name == ProposalStatus.REJECTED.value:
            metrics.rejected_count = count
        elif status_name == ProposalStatus.ON_HOLD.value:
            metrics.on_hold_count = count
        elif status_name == ProposalStatus.CANCELLED.value:
            metrics.cancelled_count = count
    
    # Set category counts
    metrics.budgeted_count = metrics.by_category.get(ProposalCategory.BUDGETED.value, 0)
    metrics.unbudgeted_count = metrics.by_category.get(ProposalCategory.UNBUDGETED.value, 0)
    
    # Calculate totals by status
    metrics.total_budget_approved = metrics.budget_by_status.get(
        ProposalStatus.APPROVED.value, Decimal("0")
    )
    metrics.total_budget_pending = metrics.budget_by_status.get(
        ProposalStatus.PENDING_APPROVAL.value, Decimal("0")
    )
    
    return metrics


@router.get(
    "/pending-approvals",
    response_model=List[CapExProposalListItem],
    summary="Get Pending Approvals",
    description="Get proposals pending approval for current user"
)
async def get_pending_approvals(
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Get proposals pending approval for the current user.
    
    Args:
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        List of proposals pending approval
    """
    service = CapExProposalService(session)
    proposals = await service.get_pending_approvals(account_id, user_id)
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return [
        CapExProposalListItem.from_entity(p, base_currency) 
        for p in proposals
    ]


# ============================================================================
# Proposal CRUD Endpoints
# ============================================================================

@router.post(
    "/",
    response_model=CapExProposalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create CapEx Proposal",
    description="Create a new CapEx proposal with multi-currency support. "
                "Currency defaults to account base currency if not specified."
)
async def create_proposal(
    proposal: CapExProposalCreate,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Create a new CapEx proposal.
    
    Multi-Currency Behavior:
    - Currency defaults to account base currency if not specified
    - Exchange rate REQUIRED for foreign currencies
    - Amount in base currency auto-computed if not provided
    - All monetary values in response are in base currency
    
    Args:
        proposal: Proposal creation data
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Created CapEx proposal with all relationships
        
    Raises:
        HTTPException: If validation fails or AOP project not found
    """
    try:
        service = CapExProposalService(session)
        created_proposal = await service.create_proposal(
            account_id=account_id,
            user_id=user_id,
            data=proposal
        )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(created_proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Validation error creating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error creating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create proposal"
        )


@router.get(
    "/{proposal_id}",
    response_model=CapExProposalResponse,
    summary="Get CapEx Proposal",
    description="Get a specific CapEx proposal by ID"
)
async def get_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get a CapEx proposal by ID.
    
    All monetary values in response are in account's base currency.
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        CapEx proposal with all relationships
        
    Raises:
        HTTPException: If proposal not found
    """
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, account_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_id} not found"
        )
    
    # Get base currency for response
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return CapExProposalResponse.from_entity(proposal, base_currency)


@router.get(
    "/by-number/{proposal_no}",
    response_model=CapExProposalResponse,
    summary="Get Proposal by Number",
    description="Get a specific CapEx proposal by proposal number"
)
async def get_proposal_by_number(
    proposal_no: str,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get a CapEx proposal by proposal number.
    
    Args:
        proposal_no: Proposal number
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        CapEx proposal with all relationships
        
    Raises:
        HTTPException: If proposal not found
    """
    service = CapExProposalService(session)
    proposal = await service.get_proposal_by_number(proposal_no, account_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_no} not found"
        )
    
    # Get base currency for response
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return CapExProposalResponse.from_entity(proposal, base_currency)


@router.patch(
    "/{proposal_id}",
    response_model=CapExProposalResponse,
    summary="Update CapEx Proposal",
    description="Update a CapEx proposal. Only DRAFT proposals can be updated."
)
async def update_proposal(
    proposal_id: UUID,
    proposal: CapExProposalUpdate,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Update a CapEx proposal.
    
    Only allows updates when status is DRAFT.
    Validates currency conversion if currency fields are updated.
    
    Args:
        proposal_id: Proposal UUID
        proposal: Update data
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Updated CapEx proposal
        
    Raises:
        HTTPException: If proposal not found or not editable
    """
    try:
        service = CapExProposalService(session)
        updated_proposal = await service.update_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=proposal
        )
        
        if not updated_proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(updated_proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Validation error updating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update proposal"
        )


@router.delete(
    "/{proposal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete CapEx Proposal",
    description="Soft delete a CapEx proposal. Only DRAFT proposals can be deleted."
)
async def delete_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Soft delete a CapEx proposal.
    
    Only allows deletion of DRAFT proposals.
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Raises:
        HTTPException: If proposal not found or cannot be deleted
    """
    try:
        service = CapExProposalService(session)
        deleted = await service.delete_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id
        )
        
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
            
    except ValueError as e:
        logger.error(f"Cannot delete proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete proposal"
        )


# ============================================================================
# List and Filter Endpoints
# ============================================================================

@router.get(
    "/",
    response_model=CapExProposalListResponse,
    summary="List CapEx Proposals",
    description="List CapEx proposals with optional filters. All monetary values are in base currency."
)
async def list_proposals(
    status: Optional[ProposalStatus] = Query(None, description="Filter by status"),
    category: Optional[ProposalCategory] = Query(None, description="Filter by category"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    aop_project_id: Optional[UUID] = Query(None, description="Filter by AOP project"),
    submitted_by: Optional[UUID] = Query(None, description="Filter by submitter"),
    min_budget: Optional[Decimal] = Query(None, description="Min budget in BASE CURRENCY"),
    max_budget: Optional[Decimal] = Query(None, description="Max budget in BASE CURRENCY"),
    from_date: Optional[datetime] = Query(None, description="From submission date"),
    to_date: Optional[datetime] = Query(None, description="To submission date"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    List CapEx proposals with optional filters.
    
    All budget filters and values are in account's base currency.
    
    Args:
        Various filter parameters
        page: Page number (1-indexed)
        page_size: Items per page
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        Paginated list of proposals with summary metrics
    """
    service = CapExProposalService(session)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    # Get proposals
    proposals = await service.list_proposals(
        account_id=account_id,
        status=status,
        category=category,
        department_id=department_id,
        aop_project_id=aop_project_id,
        submitted_by=submitted_by,
        min_budget=min_budget,
        max_budget=max_budget,
        from_date=from_date,
        to_date=to_date,
        limit=page_size,
        offset=offset
    )
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    # Convert to list items
    proposal_items = [
        CapExProposalListItem.from_entity(p, base_currency) 
        for p in proposals
    ]
    
    # Calculate totals
    total_budget = sum(p.budget_requested_in_base for p in proposal_items)
    
    # Count by status
    by_status = {}
    by_category = {}
    by_priority = {}
    
    for p in proposal_items:
        by_status[p.status.value] = by_status.get(p.status.value, 0) + 1
        by_category[p.category.value] = by_category.get(p.category.value, 0) + 1
        by_priority[p.priority] = by_priority.get(p.priority, 0) + 1
    
    # Get total count (simplified - in production use proper count query)
    total = len(proposals)
    total_pages = (total + page_size - 1) // page_size
    
    return CapExProposalListResponse(
        proposals=proposal_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        base_currency=base_currency,
        currency_note=f"All monetary values are in {base_currency}",
        total_budget_requested=total_budget,
        by_status=by_status,
        by_category=by_category,
        by_priority=by_priority
    )


# ============================================================================
# Workflow Endpoints
# ============================================================================

@router.post(
    "/{proposal_id}/submit",
    response_model=CapExProposalResponse,
    summary="Submit Proposal for Approval",
    description="Submit a proposal for approval workflow. Locks the proposal and triggers workflow."
)
async def submit_proposal(
    proposal_id: UUID,
    data: CapExProposalSubmit,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Submit a proposal for approval.
    
    Changes status from DRAFT/REJECTED to SUBMITTED.
    
    Args:
        proposal_id: Proposal UUID
        data: Submission data with optional notes
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Updated proposal with SUBMITTED status
        
    Raises:
        HTTPException: If proposal not found or invalid status
    """
    try:
        service = CapExProposalService(session)
        proposal = await service.submit_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=data
        )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Cannot submit proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error submitting proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to submit proposal"
        )


@router.post(
    "/{proposal_id}/approve",
    response_model=CapExProposalResponse,
    summary="Approve Proposal",
    description="Approve a proposal that is pending approval"
)
async def approve_proposal(
    proposal_id: UUID,
    data: CapExProposalApprove,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Approve a proposal.
    
    Changes status from PENDING_APPROVAL to APPROVED.
    
    Args:
        proposal_id: Proposal UUID
        data: Approval data with optional notes
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token (must have approval authority)
        
    Returns:
        Updated proposal with APPROVED status
        
    Raises:
        HTTPException: If proposal not found or invalid status
    """
    try:
        service = CapExProposalService(session)
        proposal = await service.approve_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=data
        )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Cannot approve proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error approving proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to approve proposal"
        )


@router.post(
    "/{proposal_id}/reject",
    response_model=CapExProposalResponse,
    summary="Reject Proposal",
    description="Reject a proposal that is pending approval or on hold"
)
async def reject_proposal(
    proposal_id: UUID,
    data: CapExProposalReject,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Reject a proposal.
    
    Changes status from PENDING_APPROVAL/ON_HOLD to REJECTED.
    
    Args:
        proposal_id: Proposal UUID
        data: Rejection data with required reason
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token (must have rejection authority)
        
    Returns:
        Updated proposal with REJECTED status
        
    Raises:
        HTTPException: If proposal not found or invalid status
    """
    try:
        service = CapExProposalService(session)
        proposal = await service.reject_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=data
        )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Cannot reject proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error rejecting proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reject proposal"
        )


# ============================================================================
# Additional Analytics Endpoints
# ============================================================================


@router.get(
    "/by-aop/{aop_project_id}",
    response_model=List[CapExProposalListItem],
    summary="Get Proposals by AOP Project",
    description="Get all proposals linked to a specific AOP project"
)
async def get_proposals_by_aop(
    aop_project_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get all proposals linked to an AOP project.
    
    Args:
        aop_project_id: AOP project UUID
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        List of linked proposals
    """
    service = CapExProposalService(session)
    proposals = await service.get_proposals_by_aop(aop_project_id, account_id)
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return [
        CapExProposalListItem.from_entity(p, base_currency) 
        for p in proposals
    ]


# ============================================================================
# Budget Validation Endpoint
# ============================================================================

@router.post(
    "/{proposal_id}/validate-budget",
    response_model=Dict[str, Any],
    summary="Validate Budget Against AOP",
    description="Validate proposal budget against AOP allocation"
)
async def validate_budget(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Validate proposal budget against AOP allocation.
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        Validation result with budget details
        
    Raises:
        HTTPException: If proposal not found
    """
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, account_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_id} not found"
        )
    
    # Validate budget
    is_valid = await service.validate_budget_against_aop(proposal)
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return {
        "proposal_id": str(proposal_id),
        "proposal_no": proposal.proposal_no,
        "is_budgeted": proposal.is_budgeted,
        "budget_requested_in_base": float(proposal.budget_requested_in_base),
        "base_currency": base_currency,
        "is_within_aop_budget": is_valid,
        "validation_note": "Budget validation against AOP allocation" if proposal.is_budgeted else "Unbudgeted proposal - no AOP validation required"
    }