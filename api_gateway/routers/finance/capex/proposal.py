"""
CapEx Proposal Router - Clean Version

Simplified CapEx proposal management endpoints.
"""

import logging
from typing import Optional
from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex import CapExProposalService
from api_gateway.dependencies import get_current_user, CurrentUser

# Import contracts
from api_gateway.contracts.v1.finance.capex.proposal import (
    CreateProposalRequest,
    UpdateProposalRequest,
    ProposalResponse,
    ProposalListResponse,
    DashboardMetricsResponse
)

# Import mapper
# TODO: Create mapper in v1/mappers
# from api_gateway.contracts.v1.mappers.proposal_mapper import ProposalContractMapper

# Internal schemas for service layer
from core_platform.schemas.finance.capex import (
    CapExProposalCreate,
    CapExProposalUpdate
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/proposals", tags=["proposals"])

# ============================================================================
# Endpoints
# ============================================================================

@router.get("", response_model=ProposalListResponse)
async def list_proposals(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """List proposals with filters and pagination."""
    service = CapExProposalService(session)

    # Convert string status/category to enums if needed
    from core_platform.entities.finance import ProposalStatus, ProposalCategory

    proposal_status = None
    if status:
        proposal_status = ProposalStatus[status.upper()]

    proposal_category = None
    if category:
        proposal_category = ProposalCategory.BUDGETED if category.lower() == "budgeted" else ProposalCategory.UNBUDGETED

    # Calculate offset from page
    offset = (page - 1) * page_size

    result = await service.list_proposals(
        account_id=current_user.account_id,
        status=proposal_status,
        category=proposal_category,
        limit=page_size,
        offset=offset
    )

    # The service should return a properly formatted result with all needed data
    # For now, create a simple response
    from api_gateway.contracts.v1.finance.capex.proposal import ProposalListResponse, ProposalListItemResponse

    # Map proposals to list items (simplified view)
    items = []
    for proposal in result:
        items.append(ProposalListItemResponse(
            id=proposal.id,
            proposal_no=proposal.proposal_no,
            name=proposal.name,
            category=proposal.category,
            status=proposal.status,
            priority=proposal.priority,
            workspace_name=None,  # TODO: Load from relationship
            aop_project_id=proposal.aop_project_id,
            aop_project_name=None,  # TODO: Load from relationship
            is_budgeted=proposal.category == 'BUDGETED',
            budget_base=proposal.budget_base or proposal.budget_requested,
            base_currency='INR',  # Should come from account config
            original_currency=proposal.currency,
            total_cost=proposal.budget_base or proposal.budget_requested,  # Simplified for now
            submitter_name=None,  # TODO: Load from user relationship
            submitted_at=proposal.submitted_at,
            workflow_instance_id=getattr(proposal, 'workflow_instance_id', None),  # Include workflow ID
            created_at=proposal.created_at,
            updated_at=proposal.updated_at
        ))

    total_items = len(result)  # TODO: Get actual count from service
    total_pages = (total_items + page_size - 1) // page_size if total_items > 0 else 1

    return ProposalListResponse(
        items=items,
        total=total_items,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1
    )

@router.get("/dashboard", response_model=DashboardMetricsResponse)
async def get_dashboard_metrics(
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get dashboard metrics for proposals."""
    service = CapExProposalService(session)
    metrics = await service.get_dashboard_metrics(current_user.account_id, workspace_id)
    return ProposalContractMapper.dashboard_schema_to_response(metrics)

@router.get("/{proposal_id}", response_model=ProposalResponse)
async def get_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get a specific proposal by ID."""
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, current_user.account_id)

    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    return ProposalContractMapper.schema_to_response(proposal)

@router.post("", response_model=ProposalResponse, status_code=status.HTTP_201_CREATED)
async def create_proposal(
    request: CreateProposalRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Create a new proposal."""
    try:
        # Log the incoming request
        logger.info(f"Creating proposal - Raw request: {request.model_dump()}")
        logger.info(f"User: {current_user.email}, Account: {current_user.account_id}")
        
        service = CapExProposalService(session)

        # Convert contract to schema
        create_schema = ProposalContractMapper.create_request_to_schema(request)
        logger.info(f"Converted to schema: {create_schema.model_dump()}")

        # Create proposal with account and user context
        proposal = await service.create_proposal(
            account_id=current_user.account_id,
            user_id=current_user.id,
            data=create_schema
        )

        return ProposalContractMapper.schema_to_response(proposal)
    except Exception as e:
        logger.error(f"Error creating proposal: {str(e)}", exc_info=True)
        raise

@router.put("/{proposal_id}", response_model=ProposalResponse)
async def update_proposal(
    proposal_id: UUID,
    request: UpdateProposalRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Update an existing proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to account
    existing = await service.get_proposal(proposal_id, current_user.account_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Convert contract to schema
    update_schema = ProposalContractMapper.update_request_to_schema(request)

    # Update proposal with account and user context
    proposal = await service.update_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id,
        data=update_schema
    )

    return ProposalContractMapper.schema_to_response(proposal)

@router.delete("/{proposal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Delete a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to account
    existing = await service.get_proposal(proposal_id, current_user.account_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Delete proposal with account context
    await service.delete_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id
    )

@router.post("/{proposal_id}/submit", response_model=ProposalResponse)
async def submit_proposal(
    proposal_id: UUID,
    notes: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Submit a proposal for approval."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to account
    existing = await service.get_proposal(proposal_id, current_user.account_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Submit proposal with account and user context
    from core_platform.schemas.finance.capex import CapExProposalSubmit
    submit_data = CapExProposalSubmit(notes=notes)

    proposal = await service.submit_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id,
        data=submit_data
    )

    return ProposalContractMapper.schema_to_response(proposal)

@router.post("/{proposal_id}/approve", response_model=ProposalResponse)
async def approve_proposal(
    proposal_id: UUID,
    comments: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Approve a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to account
    existing = await service.get_proposal(proposal_id, current_user.account_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Approve proposal with account and user context
    from core_platform.schemas.finance.capex import CapExProposalApprove
    approve_data = CapExProposalApprove(approval_notes=comments)

    proposal = await service.approve_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id,
        data=approve_data
    )

    return ProposalContractMapper.schema_to_response(proposal)

@router.post("/{proposal_id}/reject", response_model=ProposalResponse)
async def reject_proposal(
    proposal_id: UUID,
    reason: str,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Reject a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to account
    existing = await service.get_proposal(proposal_id, current_user.account_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Reject proposal with account and user context
    from core_platform.schemas.finance.capex import CapExProposalReject
    reject_data = CapExProposalReject(rejection_reason=reason)

    proposal = await service.reject_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id,
        data=reject_data
    )

    return ProposalContractMapper.schema_to_response(proposal)
