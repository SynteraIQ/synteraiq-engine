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
from api_gateway.contracts.finance.capex.proposal import (
    CreateProposalRequest,
    UpdateProposalRequest,
    ProposalResponse,
    ProposalListResponse,
    DashboardMetricsResponse
)

# Import mapper
from api_gateway.contracts.mappers.proposal_mapper import ProposalContractMapper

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

@router.get("/", response_model=ProposalListResponse)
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
    
    filters = {
        "account_id": current_user.account_id,
        "status": status,
        "category": category,
        "priority": priority,
        "workspace_id": workspace_id
    }
    filters = {k: v for k, v in filters.items() if v is not None}
    
    result = await service.list_proposals(
        filters=filters,
        page=page,
        page_size=page_size
    )
    
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.schema_list_to_response(result, config.base_currency)


@router.get("/dashboard", response_model=DashboardMetricsResponse)
async def get_dashboard_metrics(
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get dashboard metrics for proposals."""
    service = CapExProposalService(session)
    metrics = await service.get_dashboard_metrics(current_user.account_id, workspace_id)
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.dashboard_schema_to_response(metrics, config.base_currency)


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
    
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.schema_to_response(proposal, config.base_currency)


@router.post("/", response_model=ProposalResponse, status_code=status.HTTP_201_CREATED)
async def create_proposal(
    request: CreateProposalRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Create a new proposal."""
    service = CapExProposalService(session)
    
    # Convert contract to schema
    create_schema = ProposalContractMapper.create_request_to_schema(request)
    
    # Create proposal with account and user context
    proposal = await service.create_proposal(
        account_id=current_user.account_id,
        user_id=current_user.id,
        data=create_schema
    )
    
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.schema_to_response(proposal, config.base_currency)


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
    
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.schema_to_response(proposal, config.base_currency)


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
    proposal = await service.submit_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id
    )
    
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.schema_to_response(proposal, config.base_currency)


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
    proposal = await service.approve_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id,
        comments=comments
    )
    
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.schema_to_response(proposal, config.base_currency)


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
    proposal = await service.reject_proposal(
        proposal_id=proposal_id,
        account_id=current_user.account_id,
        user_id=current_user.id,
        reason=reason
    )
    
    # Need to get base currency for response
    from core_platform.services.finance import get_finance_config_service
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(current_user.account_id)
    
    return ProposalContractMapper.schema_to_response(proposal, config.base_currency)