"""
CapEx Domain Router
Handles CapEx projects, AOP projects, and proposals
"""

import logging
from typing import List, Optional
from uuid import UUID
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_

from api.db.database import get_db
from api.entities.core.user import User
from api.entities.assistants.capex import AOPProject, CapExProposal, ApprovalStatus, HoldReason
from api.framework.middleware.auth import get_current_user
from api.services.domains.capex.capex_service import CapExService
# Removed unused import - AOPIntakeService
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/capex", tags=["CapEx"])


# Response Models
class AOPProjectResponse(BaseModel):
    id: str
    project_name: str
    department: str
    budget_amount: float
    fiscal_year: Optional[int] = None
    priority: Optional[str] = None
    is_active: bool = True
    created_at: str
    
    class Config:
        orm_mode = True


class AOPProjectsResponse(BaseModel):
    success: bool
    projects: List[AOPProjectResponse]
    total: int


class ProposalResponse(BaseModel):
    id: str
    proposal_id: str
    project_name: str
    department: str
    amount: float
    status: Optional[str] = "DRAFT"
    requester_name: Optional[str] = None
    requester_email: Optional[str] = None
    description: Optional[str] = None
    created_at: str
    updated_at: str
    
    class Config:
        orm_mode = True


class ProposalsResponse(BaseModel):
    items: List[ProposalResponse]
    total: int
    page: int
    page_size: int


@router.get("/aop/projects", response_model=AOPProjectsResponse)
async def get_aop_projects(
    department: Optional[str] = Query(None),
    fiscal_year: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get AOP projects for creating proposals
    
    This endpoint returns AOP projects that can be used as references
    when creating new CapEx proposals.
    """
    try:
        # Build query
        query = db.query(AOPProject).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id,
            )
        )
        
        # Apply filters
        if department:
            query = query.filter(AOPProject.department == department)
        
        if fiscal_year:
            query = query.filter(AOPProject.fiscal_year == fiscal_year)
            
        if is_active is not None:
            query = query.filter(AOPProject.is_active == is_active)
        
        # Get total count
        total = query.count()
        
        # Apply pagination
        projects = query.order_by(AOPProject.created_at.desc()).offset(skip).limit(limit).all()
        
        # Convert to response models
        project_responses = []
        for project in projects:
            project_responses.append(AOPProjectResponse(
                id=str(project.id),
                project_name=project.project_name,
                department=project.department,
                budget_amount=float(project.budget_amount),
                fiscal_year=project.fiscal_year,
                priority=project.priority,
                is_active=project.is_active,
                created_at=project.created_at.isoformat(),
            ))
        
        return AOPProjectsResponse(
            success=True,
            projects=project_responses,
            total=total
        )
        
    except Exception as e:
        logger.error(f"Error fetching AOP projects: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/proposals", response_model=ProposalsResponse)
async def get_proposals(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get CapEx proposals with pagination
    """
    try:
        # Build query
        query = db.query(CapExProposal).filter(
            and_(
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id,
            )
        )
        
        # Apply filters
        if status:
            query = query.filter(CapExProposal.approval_status == status)
            
        if search:
            query = query.filter(
                CapExProposal.project_name.ilike(f"%{search}%")
            )
        
        # Get total count
        total = query.count()
        
        # Apply pagination
        skip = (page - 1) * page_size
        proposals = query.order_by(CapExProposal.created_at.desc()).offset(skip).limit(page_size).all()
        
        # Convert to response models
        proposal_responses = []
        for proposal in proposals:
            # Extract requester info from metadata if available
            metadata = proposal.metadata or {}
            requester_name = metadata.get("requester_name", "")
            requester_email = metadata.get("requester_email", "")
            
            proposal_responses.append(ProposalResponse(
                id=str(proposal.id),
                proposal_id=proposal.proposal_id,
                project_name=proposal.project_name,
                department=proposal.department,
                amount=float(proposal.amount),
                status=str(proposal.approval_status) if proposal.approval_status else "PENDING",
                requester_name=requester_name,
                requester_email=requester_email,
                description=proposal.description,
                created_at=proposal.created_at.isoformat(),
                updated_at=proposal.updated_at.isoformat(),
            ))
        
        return ProposalsResponse(
            items=proposal_responses,
            total=total,
            page=page,
            page_size=page_size
        )
        
    except Exception as e:
        logger.error(f"Error fetching proposals: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/proposals")
async def create_proposal(
    proposal_data: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create a new CapEx proposal
    """
    try:
        # Generate proposal ID
        proposal_id = proposal_data.get("proposal_id", f"CAPEX-{uuid.uuid4().hex[:8].upper()}")
        
        # Store requester info in metadata
        metadata = proposal_data.copy()
        metadata["requester_name"] = f"{current_user.first_name or ''} {current_user.last_name or ''}".strip() or "Unknown"
        metadata["requester_email"] = current_user.email
        
        # Create proposal (will use default approval_status of DRAFT)
        proposal = CapExProposal(
            id=uuid.uuid4(),
            account_id=current_user.account_id,
            organization_id=current_user.organization_id,
            proposal_id=proposal_id,
            project_name=proposal_data.get("proposal_name", proposal_data.get("project_name", "Untitled Proposal")),
            department=proposal_data.get("department"),
            amount=proposal_data.get("amount", 0),
            description=proposal_data.get("description"),
            aop_project_id=UUID(proposal_data.get("aop_project_id")) if proposal_data.get("aop_project_id") else None,
            # approval_status will default to ApprovalStatus.DRAFT
            metadata=metadata
        )
        
        db.add(proposal)
        db.commit()
        db.refresh(proposal)
        
        return {
            "success": True,
            "proposal": {
                "id": str(proposal.id),
                "proposal_id": proposal.proposal_id,
                "project_name": proposal.project_name,
                "status": proposal.approval_status.value if proposal.approval_status else "DRAFT"
            }
        }
        
    except Exception as e:
        logger.error(f"Error creating proposal: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/aop/stats")
async def get_aop_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get AOP statistics"""
    try:
        # Get counts by department
        query = db.query(AOPProject).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id,
            )
        )
        
        total_projects = query.count()
        total_budget = sum([p.total_budget for p in query.all()])
        
        # Get department breakdown
        departments = {}
        for project in query.all():
            if project.department not in departments:
                departments[project.department] = {
                    "count": 0,
                    "budget": 0
                }
            departments[project.department]["count"] += 1
            departments[project.department]["budget"] += float(project.total_budget)
        
        return {
            "success": True,
            "stats": {
                "total_projects": total_projects,
                "total_budget": float(total_budget),
                "by_department": departments
            }
        }
        
    except Exception as e:
        logger.error(f"Error fetching AOP stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))