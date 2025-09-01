"""
Example: CapEx Proposal Router with Simple ServiceHandler

This demonstrates the new, clean pattern replacing UnifiedHandler.
Simple, explicit, and follows FastAPI best practices.
"""

from typing import Dict, Any, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex.proposal_service import CapExProposalService

router = APIRouter(prefix="/proposals-simple", tags=["proposals-simple"])


@router.get("/")
async def list_proposals_simple(
    # Standard FastAPI dependencies - clean and explicit
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("proposal.read")),
    
    # Query parameters
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page")
) -> Dict[str, Any]:
    """
    List proposals with simple ServiceHandler pattern.
    
    Clean, explicit, and easy to understand.
    """
    
    # Create handler - no async operations, no complex abstractions
    handler = ServiceHandler(session, current_user)
    
    # Use paginated response helper
    return await handler.paginated_response(
        service_class=CapExProposalService,
        method_name="list_proposals",
        page=page,
        page_size=page_size,
        # Service method arguments (matching the actual method signature)
        workspace_id=current_user.workspace_id,
        status=status_filter
    )


@router.get("/{proposal_id}")
async def get_proposal_simple(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("proposal.read"))
) -> Dict[str, Any]:
    """Get single proposal with simple pattern."""
    
    handler = ServiceHandler(session, current_user)
    
    try:
        # Execute service method
        proposal = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="get_proposal",
            proposal_id=proposal_id,
            account_id=current_user.account_id
        )
        
        if not proposal:
            handler.not_found("Proposal", proposal_id)
        
        return handler.success_response(
            data=proposal,
            message="Proposal retrieved successfully"
        )
        
    except Exception as e:
        # ServiceHandler already handles logging and error formatting
        raise


@router.post("/")
async def create_proposal_simple(
    proposal_data: Dict[str, Any],
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("proposal.create"))
) -> Dict[str, Any]:
    """Create proposal with simple pattern and transaction."""
    
    handler = ServiceHandler(session, current_user)
    
    # Validate required fields
    if not proposal_data.get("title"):
        handler.validation_error("Title is required", ["title: This field is required"])
    
    # Execute service method with transaction
    async with session.begin():
        proposal = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="create_proposal",
            proposal_data=proposal_data,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            created_by=current_user.id
        )
    
    return handler.success_response(
        data=proposal,
        message="Proposal created successfully"
    )