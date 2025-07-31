"""
CapEx Proposals Router

This module provides FastAPI endpoints for CapEx proposals management.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Optional, Any
import logging
from datetime import datetime
from pydantic import BaseModel
import uuid

from apps.api.db.database import get_db
from apps.api.middleware.auth import get_current_user, User
from apps.api.models.capex import CapExProposal, AOPProject, ApprovalStatus, ProjectType, RiskLevel, ApprovalLevel
from apps.api.utils.pagination import PaginationParams, PaginationResponse, PaginationFilters, PaginationHelper, apply_sorting, apply_search
from apps.api.services.temporal_client import temporal_client
from apps.api.models.workflow import WorkflowRequest, WorkflowType, WorkflowStatus
from sqlalchemy import and_

logger = logging.getLogger(__name__)

router = APIRouter(tags=["CapEx Proposals"])


class CapExProposalCreate(BaseModel):
    """Model for creating a CapEx proposal"""
    project_name: str
    department: str
    amount: float
    description: Optional[str] = None
    aop_project_id: Optional[str] = None
    project_type: Optional[ProjectType] = None
    category: Optional[str] = None  # "budgeted" or "unbudgeted"
    risk_level: Optional[RiskLevel] = None
    timeline_months: Optional[int] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    business_case: Optional[str] = None
    expected_roi: Optional[float] = None  # ROI percentage
    cost_details: Optional[Dict[str, Any]] = None  # Detailed cost breakdown
    attachments: Optional[List[Dict[str, Any]]] = None  # File attachments


class CapExProposalUpdate(BaseModel):
    """Model for updating a CapEx proposal"""
    project_name: Optional[str] = None
    department: Optional[str] = None
    amount: Optional[float] = None
    description: Optional[str] = None
    aop_project_id: Optional[str] = None
    project_type: Optional[ProjectType] = None
    category: Optional[str] = None
    risk_level: Optional[RiskLevel] = None
    timeline_months: Optional[int] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    business_case: Optional[str] = None
    expected_roi: Optional[float] = None
    cost_details: Optional[Dict[str, Any]] = None
    attachments: Optional[List[Dict[str, Any]]] = None
    approval_status: Optional[ApprovalStatus] = None


class CapExProposalResponse(BaseModel):
    """Response model for CapEx proposal"""
    id: str
    proposal_id: str
    project_name: str
    department: str
    amount: float
    description: Optional[str] = None
    aop_project_id: Optional[str] = None
    project_type: Optional[str] = None
    category: Optional[str] = None
    risk_level: Optional[str] = None
    timeline_months: Optional[int] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    approval_status: str
    approval_level: Optional[str] = None
    business_case: Optional[str] = None
    expected_roi: Optional[float] = None
    cost_details: Optional[Dict[str, Any]] = None
    attachments: Optional[List[Dict[str, Any]]] = None
    created_at: str
    updated_at: str
    created_by: str


@router.post("/")
async def create_capex_proposal(
    proposal: CapExProposalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create a new CapEx proposal and trigger approval workflow
    
    Args:
        proposal: Proposal data
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Created proposal details with workflow information
    """
    try:
        # Check if linked AOP project exists and is not approved
        if proposal.aop_project_id:
            aop_project = db.query(AOPProject).filter(
                and_(
                    AOPProject.id == proposal.aop_project_id,
                    AOPProject.account_id == current_user.account_id,
                    AOPProject.organization_id == current_user.organization_id
                )
            ).first()
            
            if not aop_project:
                raise HTTPException(
                    status_code=404,
                    detail="Linked AOP project not found"
                )
        
        # Create new proposal
        new_proposal = CapExProposal(
            proposal_id=f"CAPEX-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}",
            project_name=proposal.project_name,
            department=proposal.department,
            amount=proposal.amount,
            description=proposal.description,
            aop_project_id=proposal.aop_project_id,
            project_type=proposal.project_type,
            category=proposal.category,
            risk_level=proposal.risk_level,
            timeline_months=proposal.timeline_months,
            start_date=proposal.start_date,
            end_date=proposal.end_date,
            business_case=proposal.business_case,
            expected_roi=proposal.expected_roi,
            cost_details=proposal.cost_details,
            attachments=proposal.attachments,
            approval_status=ApprovalStatus.DRAFT,
            account_id=current_user.account_id,
            organization_id=current_user.organization_id,
            created_by=current_user.id
        )
        
        db.add(new_proposal)
        db.commit()
        db.refresh(new_proposal)
        
        # Create workflow request record
        workflow_request = WorkflowRequest(
            id=uuid.uuid4(),
            account_id=current_user.account_id,
            organization_id=current_user.organization_id,
            created_by=current_user.id,
            workflow_type=WorkflowType.CAPEX_APPROVAL,
            status=WorkflowStatus.PENDING,
            title=f"CapEx Approval: {proposal.project_name}",
            description=proposal.description or "",
            amount=str(proposal.amount),
            currency="USD",
            workflow_metadata={
                "department": proposal.department,
                "project_type": proposal.project_type.value if proposal.project_type else None,
                "risk_level": proposal.risk_level.value if proposal.risk_level else None,
                "aop_project_id": proposal.aop_project_id
            },
            workflow_data={
                "proposal_id": str(new_proposal.id),
                "proposal_id_display": new_proposal.proposal_id
            }
        )
        
        db.add(workflow_request)
        db.commit()
        db.refresh(workflow_request)
        logger.info(f"POST /capex/proposals - Workflow request created successfully")
        
        # Trigger Temporal workflow
        workflow_id = f"capex-approval-{uuid.uuid4().hex[:8]}"
        logger.info(f"POST /capex/proposals - Starting Temporal workflow with ID: {workflow_id}")
        
        try:
            print("alooo")
            logger.info(f"POST /capex/proposals - Connecting to Temporal client")
            await temporal_client.connect()
            logger.info(f"POST /capex/proposals - Connected to Temporal client successfully")
            
            logger.info(f"POST /capex/proposals - Starting CapExApprovalWorkflow for proposal: {new_proposal.id}")
            handle = await temporal_client.client.start_workflow(
                "CapExApprovalWorkflow",
                str(new_proposal.id),  # Pass proposal ID as workflow input
                id=workflow_id,
                task_queue="CAPEX_TASK_QUEUE",
            )
            
            logger.info(f"POST /capex/proposals - Temporal workflow started successfully: {workflow_id} for proposal: {new_proposal.proposal_id}")
            
            response = {
                "success": True,
                "message": "CapEx proposal created and approval workflow started",
                "proposal": {
                    "id": str(new_proposal.id),
                    "proposal_id": new_proposal.proposal_id,
                    "project_name": new_proposal.project_name,
                    "department": new_proposal.department,
                    "amount": float(new_proposal.amount),
                    "approval_status": new_proposal.approval_status.value,
                    "created_at": new_proposal.created_at.isoformat()
                },
                "workflow": {
                    "workflow_id": workflow_id,
                    "status": "STARTED",
                    "workflow_request_id": str(workflow_request.id)
                }
            }
            logger.info(f"POST /capex/proposals - Returning successful response for proposal: {new_proposal.proposal_id}")
            return response
            
        except Exception as workflow_error:
            print(workflow_error)
            logger.error(f"POST /capex/proposals - Failed to start Temporal workflow: {workflow_error}", exc_info=True)
            # Don't fail the proposal creation if workflow fails
            response = {
                "success": True,
                "message": "CapEx proposal created successfully (workflow failed to start)",
                "proposal": {
                    "id": str(new_proposal.id),
                    "proposal_id": new_proposal.proposal_id,
                    "project_name": new_proposal.project_name,
                    "department": new_proposal.department,
                    "amount": float(new_proposal.amount),
                    "approval_status": new_proposal.approval_status.value,
                    "created_at": new_proposal.created_at.isoformat()
                },
                "workflow": {
                    "error": "Failed to start approval workflow"
                }
            }
            logger.warning(f"POST /capex/proposals - Returning partial success response due to workflow failure")
            return response
        
    except HTTPException as http_exc:
        print(http_exc)
        logger.error(f"POST /capex/proposals - HTTP Exception occurred: {http_exc.detail}", exc_info=True)
        raise
    except Exception as e:
        logger.error(f"POST /capex/proposals - Unexpected error creating CapEx proposal: {str(e)}", exc_info=True)
        logger.error(f"POST /capex/proposals - Error type: {type(e).__name__}")
        logger.error(f"POST /capex/proposals - Rolling back database transaction")
        db.rollback()
        
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create CapEx proposal: {str(e)}"
        )


@router.get("/", response_model=PaginationResponse[CapExProposalResponse])
async def get_capex_proposals(
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=1000, description="Number of items per page"),
    
    # Filter parameters
    status: Optional[ApprovalStatus] = Query(None, description="Filter by approval status"),
    department: Optional[str] = Query(None, description="Filter by department"),
    aop_project_id: Optional[str] = Query(None, description="Filter by AOP project"),
    project_type: Optional[ProjectType] = Query(None, description="Filter by project type"),
    risk_level: Optional[RiskLevel] = Query(None, description="Filter by risk level"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in project name, description, and department"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (project_name, amount, created_at, updated_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get paginated CapEx proposals for the current organization
    
    Args:
        page: Page number (1-based)
        page_size: Number of items per page
        status: Optional approval status filter
        department: Optional department filter
        aop_project_id: Optional AOP project filter
        project_type: Optional project type filter
        risk_level: Optional risk level filter
        search: Optional search term
        sort_by: Sort field
        sort_order: Sort order
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Paginated list of CapEx proposals
    """
    try:
        # Build base query
        query = db.query(CapExProposal).filter(
            and_(
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id
            )
        )
        
        # Apply filters
        if status:
            query = query.filter(CapExProposal.approval_status == status)
        
        if department:
            query = query.filter(CapExProposal.department.ilike(f"%{department}%"))
        
        if aop_project_id:
            query = query.filter(CapExProposal.aop_project_id == aop_project_id)
            
        if project_type:
            query = query.filter(CapExProposal.project_type == project_type)
            
        if risk_level:
            query = query.filter(CapExProposal.risk_level == risk_level)
        
        # Apply search
        if search:
            search_conditions = [
                CapExProposal.project_name.ilike(f"%{search}%"),
                CapExProposal.description.ilike(f"%{search}%"),
                CapExProposal.department.ilike(f"%{search}%"),
                CapExProposal.category.ilike(f"%{search}%")
            ]
            from sqlalchemy import or_
            query = query.filter(or_(*search_conditions))
        
        # Apply sorting
        allowed_sort_fields = ["project_name", "amount", "created_at", "updated_at", "department", "approval_status"]
        if sort_by in allowed_sort_fields:
            sort_column = getattr(CapExProposal, sort_by)
            if sort_order and sort_order.lower() == "desc":
                query = query.order_by(sort_column.desc())
            else:
                query = query.order_by(sort_column.asc())
        else:
            # Default sorting by created_at desc
            query = query.order_by(CapExProposal.created_at.desc())
        
        # Apply pagination
        total = query.count()
        offset = (page - 1) * page_size
        proposals = query.offset(offset).limit(page_size).all()
        
        # Convert to response format
        proposal_list = []
        for proposal in proposals:
            proposal_dict = {
                "id": str(proposal.id),
                "proposal_id": proposal.proposal_id,
                "project_name": proposal.project_name,
                "department": proposal.department,
                "amount": float(proposal.amount),
                "description": proposal.description,
                "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                "project_type": proposal.project_type.value if proposal.project_type else None,
                "category": proposal.category,
                "risk_level": proposal.risk_level.value if proposal.risk_level else None,
                "timeline_months": proposal.timeline_months,
                "start_date": proposal.start_date.isoformat() if proposal.start_date else None,
                "end_date": proposal.end_date.isoformat() if proposal.end_date else None,
                "approval_status": proposal.approval_status.value,
                "approval_level": proposal.approval_level.value if proposal.approval_level else None,
                "business_case": proposal.business_case,
                "expected_roi": float(proposal.expected_roi) if proposal.expected_roi else None,
                "cost_details": proposal.cost_details,
                "attachments": proposal.attachments,
                "created_at": proposal.created_at.isoformat(),
                "updated_at": proposal.updated_at.isoformat(),
                "created_by": str(proposal.created_by)
            }
            proposal_list.append(CapExProposalResponse(**proposal_dict))
        
        # Return paginated response
        return PaginationResponse.create(
            items=proposal_list,
            total=total,
            page=page,
            page_size=page_size
        )
        
    except Exception as e:
        logger.error(f"Error fetching CapEx proposals: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch CapEx proposals: {str(e)}"
        )


@router.get("/{proposal_id}")
async def get_capex_proposal(
    proposal_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get a specific CapEx proposal by ID
    
    Args:
        proposal_id: ID of the proposal to retrieve
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        CapEx proposal details
    """
    try:
        proposal = db.query(CapExProposal).filter(
            and_(
                CapExProposal.id == proposal_id,
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id
            )
        ).first()
        
        if not proposal:
            raise HTTPException(
                status_code=404,
                detail="CapEx proposal not found"
            )
        
        proposal_dict = {
            "id": str(proposal.id),
            "proposal_id": proposal.proposal_id,
            "project_name": proposal.project_name,
            "department": proposal.department,
            "amount": float(proposal.amount),
            "description": proposal.description,
            "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
            "project_type": proposal.project_type.value if proposal.project_type else None,
            "category": proposal.category,
            "risk_level": proposal.risk_level.value if proposal.risk_level else None,
            "timeline_months": proposal.timeline_months,
            "start_date": proposal.start_date.isoformat() if proposal.start_date else None,
            "end_date": proposal.end_date.isoformat() if proposal.end_date else None,
            "approval_status": proposal.approval_status.value,
            "approval_level": proposal.approval_level.value if proposal.approval_level else None,
            "business_case": proposal.business_case,
            "expected_roi": float(proposal.expected_roi) if proposal.expected_roi else None,
            "cost_details": proposal.cost_details,
            "attachments": proposal.attachments,
            "validation_result": proposal.validation_result,
            "budget_result": proposal.budget_result,
            "aop_match_result": proposal.aop_match_result,
            "overall_status": proposal.overall_status,
            "recommendations": proposal.recommendations,
            "compliance_notes": proposal.compliance_notes,
            "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
            "updated_at": proposal.updated_at.isoformat() if proposal.updated_at else None
        }
        
        return {
            "success": True,
            "proposal": proposal_dict
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving CapEx proposal: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve CapEx proposal: {str(e)}"
        )


@router.put("/{proposal_id}")
async def update_capex_proposal(
    proposal_id: str,
    proposal_update: CapExProposalUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update a CapEx proposal
    
    Args:
        proposal_id: ID of the proposal to update
        proposal_update: Updated proposal data
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Updated proposal details
    """
    try:
        # Get existing proposal
        proposal = db.query(CapExProposal).filter(
            and_(
                CapExProposal.id == proposal_id,
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id
            )
        ).first()
        
        if not proposal:
            raise HTTPException(
                status_code=404,
                detail="CapEx proposal not found"
            )
        
        # Check if proposal is approved (should not allow editing)
        if proposal.approval_status == ApprovalStatus.APPROVED:
            raise HTTPException(
                status_code=400,
                detail="Cannot edit approved proposals"
            )
        
        # Update fields
        update_data = proposal_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(proposal, field, value)
        
        proposal.updated_at = datetime.utcnow()
        
        db.commit()
        db.refresh(proposal)
        
        return {
            "success": True,
            "message": "CapEx proposal updated successfully",
            "proposal": {
                "id": str(proposal.id),
                "proposal_id": proposal.proposal_id,
                "project_name": proposal.project_name,
                "approval_status": proposal.approval_status.value,
                "updated_at": proposal.updated_at.isoformat()
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating CapEx proposal: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update CapEx proposal: {str(e)}"
        )


@router.delete("/{proposal_id}")
async def delete_capex_proposal(
    proposal_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Delete a CapEx proposal
    
    Args:
        proposal_id: ID of the proposal to delete
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Success message
    """
    try:
        # Get existing proposal
        proposal = db.query(CapExProposal).filter(
            and_(
                CapExProposal.id == proposal_id,
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id
            )
        ).first()
        
        if not proposal:
            raise HTTPException(
                status_code=404,
                detail="CapEx proposal not found"
            )
        
        # Check if proposal is approved (should not allow deletion)
        if proposal.approval_status == ApprovalStatus.APPROVED:
            raise HTTPException(
                status_code=400,
                detail="Cannot delete approved proposals"
            )
        
        db.delete(proposal)
        db.commit()
        
        return {
            "success": True,
            "message": "CapEx proposal deleted successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting CapEx proposal: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete CapEx proposal: {str(e)}"
        ) 