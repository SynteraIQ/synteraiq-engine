"""
FastAPI router for CapEx workflow management.

Provides endpoints for creating and managing CapEx proposal workflows.
"""
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from core_platform.db.async_session import get_async_session
from core_platform.auth.dependencies import get_current_user_account
from api_gateway.routers.finance.capex.models import (
    CapExProposalRequest,
    WorkflowRunResponse,
    WorkflowStatusResponse
)
from api_gateway.services.capex_workflow_service import CapExWorkflowService

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(
    prefix="/capex",
    tags=["capex-workflows"],
    responses={
        404: {"description": "Not found"},
        401: {"description": "Unauthorized"},
        500: {"description": "Internal server error"}
    }
)


# Dependency injection for service
async def get_capex_service(
    session: AsyncSession = Depends(get_async_session)
) -> CapExWorkflowService:
    """
    Dependency injection for CapEx workflow service.
    """
    return CapExWorkflowService(session)


@router.post(
    "/proposals/workflow",
    response_model=WorkflowRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create CapEx Proposal Workflow",
    description="Creates a dynamic workflow for a CapEx proposal based on amount and business rules"
)
async def create_capex_workflow(
    proposal: CapExProposalRequest,
    current_user: dict = Depends(get_current_user_account),
    service: CapExWorkflowService = Depends(get_capex_service)
) -> WorkflowRunResponse:
    """
    Create and start a workflow for a CapEx proposal.
    
    This endpoint:
    1. Accepts CapEx proposal details
    2. Dynamically constructs a workflow based on business rules
    3. Creates workflow run in database
    4. Starts Temporal workflow for orchestration
    5. Returns workflow run details
    
    Business Rules:
    - Amount < 10K: Single approval from department manager
    - Amount 10K-100K: Department manager + Finance manager
    - Amount > 100K: Department + Finance + CFO approval
    - Critical priority: Additional VP approval
    
    Args:
        proposal: CapEx proposal details
        current_user: Authenticated user information
        service: CapEx workflow service (injected)
        
    Returns:
        WorkflowRunResponse with workflow ID and status
        
    Raises:
        HTTPException: On validation or processing errors
    """
    try:
        # Validate user authorization
        account_id = current_user.get("account_id")
        # JWT tokens have user_id in the 'sub' (subject) field
        user_id = current_user.get("sub") or current_user.get("user_id")
        
        if not account_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account ID not found in user context"
            )
        
        # Override user_id from token
        proposal.user_id = user_id
        
        logger.info(
            f"Creating workflow for CapEx proposal {proposal.proposal_id}",
            extra={
                "proposal_id": proposal.proposal_id,
                "user_id": user_id,
                "amount": proposal.amount,
                "department": proposal.department
            }
        )
        
        # Create workflow via service
        response = await service.create_workflow_for_proposal(
            proposal=proposal,
            account_id=account_id
        )
        
        logger.info(
            f"Successfully created workflow {response.workflow_run_id} for proposal {proposal.proposal_id}"
        )
        
        return response
        
    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Failed to create workflow: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create workflow: {str(e)}"
        )


@router.get(
    "/workflows/{workflow_run_id}/status",
    response_model=WorkflowStatusResponse,
    summary="Get Workflow Status",
    description="Get the current status of a CapEx workflow"
)
async def get_workflow_status(
    workflow_run_id: str,
    current_user: dict = Depends(get_current_user_account),
    session: AsyncSession = Depends(get_async_session)
) -> WorkflowStatusResponse:
    """
    Get the status of a workflow run.
    
    Args:
        workflow_run_id: The workflow run identifier
        current_user: Authenticated user
        session: Database session
        
    Returns:
        WorkflowStatusResponse with current status and progress
    """
    # Implementation would query database for workflow status
    # For now, return mock response
    from datetime import datetime, timezone
    
    return WorkflowStatusResponse(
        workflow_run_id=workflow_run_id,
        proposal_id="PROP-001",
        status="running",
        progress_percentage=50,
        completed_steps=2,
        total_steps=5,
        current_step="Finance Manager Approval",
        started_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
        completed_at=None
    )


@router.get(
    "/proposals/{proposal_id}/workflows",
    response_model=List[WorkflowRunResponse],
    summary="List Workflows for Proposal",
    description="Get all workflows associated with a CapEx proposal"
)
async def list_proposal_workflows(
    proposal_id: str,
    current_user: dict = Depends(get_current_user_account),
    session: AsyncSession = Depends(get_async_session),
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0)
) -> List[WorkflowRunResponse]:
    """
    List all workflows for a specific proposal.
    
    Args:
        proposal_id: The proposal identifier
        current_user: Authenticated user
        session: Database session
        limit: Maximum number of results
        offset: Pagination offset
        
    Returns:
        List of workflow runs
    """
    # Implementation would query database
    return []


@router.post(
    "/workflows/{workflow_run_id}/cancel",
    summary="Cancel Workflow",
    description="Cancel a running CapEx workflow"
)
async def cancel_workflow(
    workflow_run_id: str,
    reason: Optional[str] = None,
    current_user: dict = Depends(get_current_user_account)
) -> dict:
    """
    Cancel a running workflow.
    
    Args:
        workflow_run_id: The workflow to cancel
        reason: Optional cancellation reason
        current_user: Authenticated user
        
    Returns:
        Cancellation confirmation
    """
    from flow.temporal.client import get_temporal_client
    
    try:
        client = await get_temporal_client()
        handle = await client.get_workflow_handle(workflow_run_id)
        await handle.signal("cancel")
        
        logger.info(
            f"Workflow {workflow_run_id} cancelled by {current_user.get('user_id')}",
            extra={"reason": reason}
        )
        
        return {
            "workflow_run_id": workflow_run_id,
            "status": "cancelled",
            "cancelled_by": current_user.get("user_id"),
            "reason": reason
        }
        
    except Exception as e:
        logger.error(f"Failed to cancel workflow: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel workflow: {str(e)}"
        )


@router.post(
    "/workflows/{workflow_run_id}/retry",
    summary="Retry Failed Workflow",
    description="Retry a failed CapEx workflow from the last successful step"
)
async def retry_workflow(
    workflow_run_id: str,
    current_user: dict = Depends(get_current_user_account),
    service: CapExWorkflowService = Depends(get_capex_service)
) -> WorkflowRunResponse:
    """
    Retry a failed workflow from the last successful step.
    
    Args:
        workflow_run_id: The workflow to retry
        current_user: Authenticated user
        service: CapEx workflow service
        
    Returns:
        New workflow run response
    """
    # Implementation would check workflow state and restart
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Workflow retry not yet implemented"
    )


# Health check endpoint
@router.get(
    "/health",
    summary="Health Check",
    description="Check if CapEx workflow service is healthy"
)
async def health_check() -> dict:
    """
    Health check endpoint for monitoring.
    
    Returns:
        Health status
    """
    return {
        "status": "healthy",
        "service": "capex-workflows",
        "version": "1.0.0"
    }