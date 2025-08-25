"""
CapEx Proposal Router - Clean Version

Simplified CapEx proposal management endpoints.
"""

import logging
from typing import Optional
from uuid import UUID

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

    # Status and category are now string literals
    proposal_status = status
    proposal_category = category

    # Calculate offset from page
    offset = (page - 1) * page_size

    # Use provided workspace_id or current user's workspace
    ws_id = workspace_id if workspace_id else current_user.workspace_id
    if not ws_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace ID is required"
        )
    
    result = await service.list_proposals(
        workspace_id=ws_id,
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
            budget_base=proposal.amount,
            base_currency='INR',  # Should come from account config
            original_currency='INR',  # Single currency for MVP
            total_cost=proposal.amount,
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
    # Direct conversion from metrics to response
    return DashboardMetricsResponse(**metrics)

@router.get("/{proposal_id}", response_model=ProposalResponse)
async def get_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get a specific proposal by ID."""
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, current_user.workspace_id)

    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Direct conversion from entity to response
    return ProposalResponse.from_entity(proposal)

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

        # Direct call to service with request fields (note: entity uses 'name' not 'title')
        proposal = await service.create_proposal(
            session=session,
            name=request.name,  # Entity field is 'name' not 'title'
            description=request.description,
            requested_amount=request.amount,
            category=request.category,
            priority=request.priority,
            justification=request.justification,
            workspace_id=current_user.workspace_id,
            created_by=current_user.id,
            aop_project_id=request.aop_project_id,
            payback_roi=request.payback_roi,
            notes_for_approval=request.notes_for_approval
        )

        # Direct conversion from entity to response
        return ProposalResponse.from_entity(proposal)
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

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Direct update with request fields
    update_data = {}
    if request.name is not None:
        update_data['name'] = request.name  # Entity field is 'name' not 'title'
    if request.description is not None:
        update_data['description'] = request.description
    if request.amount is not None:
        update_data['amount'] = request.amount  # Entity field is 'amount'
    if request.category is not None:
        update_data['category'] = request.category
    if request.priority is not None:
        update_data['priority'] = request.priority
    if request.justification is not None:
        update_data['justification'] = request.justification
    if request.expected_completion_date is not None:
        update_data['expected_completion_date'] = request.expected_completion_date
    if request.aop_project_id is not None:
        update_data['aop_project_id'] = request.aop_project_id

    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        **update_data
    )

    return ProposalResponse.from_entity(proposal)

@router.delete("/{proposal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Delete a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Soft delete or hard delete based on status
    if existing.status != 'draft':
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft proposals can be deleted"
        )
    
    # Update status to deleted
    await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='deleted'
    )

@router.post("/{proposal_id}/submit", response_model=ProposalResponse)
async def submit_proposal(
    proposal_id: UUID,
    notes: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Submit a proposal for approval."""
    logger.info(f"Submitting proposal {proposal_id} for approval")
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id, session=session)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )
    
    logger.info(f"Found proposal with current status: {existing.status}")

    # Import required modules
    from flow.flows.finance.capex.capex_default_builder import get_default_capex_workflow
    from uuid import uuid4
    from datetime import datetime, timezone
    from sqlalchemy import select
    from core_platform.entities.workflow import WorkflowDefinition
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    
    # Check if a workflow definition already exists for this workspace
    stmt = select(WorkflowDefinition).where(
        WorkflowDefinition.workspace_id == current_user.workspace_id,
        WorkflowDefinition.workflow_type == 'capex_approval',
        WorkflowDefinition.is_active == True,
        WorkflowDefinition.deleted_at.is_(None)
    )
    result = await session.execute(stmt)
    workflow_def = result.scalar_one_or_none()
    
    if not workflow_def:
        logger.info(f"Creating new CapEx workflow definition for workspace {current_user.workspace_id}")
        
        # Get the default CapEx workflow schema
        workflow_schema = get_default_capex_workflow(account_id=current_user.account_id)
        
        # Create workflow definition
        workflow_def = WorkflowDefinition(
            id=uuid4(),
            workspace_id=current_user.workspace_id,
            account_id=current_user.account_id,
            name="CapEx Approval Workflow",
            description="Standard CapEx proposal approval workflow",
            workflow_type="capex_approval",
            definition=workflow_schema,
            settings={
                "auto_approve_threshold": 50000,
                "require_cfo_above": 1000000,
                "sla_days": 10
            },
            created_by=current_user.id,
            is_active=True
        )
        session.add(workflow_def)
        await session.flush()
        logger.info(f"Created workflow definition: {workflow_def.id}")
    else:
        logger.info(f"Using existing workflow definition: {workflow_def.id}")

    # Create workflow run for this proposal (skipping for now due to entity mismatch)
    # TODO: Fix WorkflowRun entity to match database schema
    logger.info(f"Skipping workflow run creation - entity has fields that don't exist in DB")

    # Update proposal status to pending_approval and link to workflow definition
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='pending_approval',  # Correct status value
        submitted_by=current_user.id,
        submitted_at=datetime.now(timezone.utc).replace(tzinfo=None),  # Database expects naive datetime
        notes_for_approval=notes,
        workflow_definition_id=workflow_def.id  # Link the workflow definition
    )
    
    logger.info(f"Proposal updated, new status: {proposal.status if proposal else 'None'}")

    return ProposalResponse.from_entity(proposal)

@router.post("/{proposal_id}/approve", response_model=ProposalResponse)
async def approve_proposal(
    proposal_id: UUID,
    comments: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Approve a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Update proposal status to approved
    from datetime import datetime
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='approved',
        approved_by=current_user.id,
        approved_at=datetime.now(timezone.utc),
        approval_notes=comments
    )

    return ProposalResponse.from_entity(proposal)

@router.post("/{proposal_id}/reject", response_model=ProposalResponse)
async def reject_proposal(
    proposal_id: UUID,
    reason: str,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Reject a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Update proposal status to rejected
    from datetime import datetime
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='rejected',
        rejection_reason=reason,
        approved_by=current_user.id,  # Track who rejected
        approved_at=datetime.now(timezone.utc)  # Track when rejected
    )

    return ProposalResponse.from_entity(proposal)
