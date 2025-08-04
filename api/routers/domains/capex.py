"""
Unified CapEx Domain Router
Combines all CapEx-related functionality in one place
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks
from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.core.middleware.auth import get_current_user
from api.entities.user import User
from api.entities.capex import CapExProposal, AOPProject
from api.services.file_processing_service import FileProcessingService
from orchestrator.capex_orchestrator import process_capex_auto_fill
from pydantic import BaseModel

class CapExFormResponse(BaseModel):
    success: bool
    capex_form: Dict[str, Any]
    processing_time: float
    overall_confidence: float
    completed_steps: List[str]
    errors: List[str]
    timestamp: datetime

import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/capex", tags=["CapEx"])

# ===== Core CapEx Functionality =====

@router.post("/autofill", response_model=CapExFormResponse)
async def autofill_capex_form(
    background_tasks: BackgroundTasks,
    user_context: str = Form(..., min_length=10, max_length=10000),
    files: Optional[List[UploadFile]] = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate CapEx form with intelligent autofill
    
    Features:
    - Process user context and optional files
    - Extract costs, ROI, timelines automatically
    - Generate proposal numbers
    - Identify departments and priorities
    """
    try:
        # Process files if provided
        file_contents = []
        if files:
            file_service = FileProcessingService()
            for file in files:
                content = await file_service.process_file(file)
                file_contents.append({
                    "filename": file.filename,
                    "content": content
                })
        
        # Process through orchestrator
        result = await process_capex_auto_fill(
            files=file_contents,
            user_context=user_context
        )
        
        return CapExFormResponse(
            success=True,
            capex_form=result.get("capex_form", {}),
            processing_time=result.get("processing_time", 0),
            overall_confidence=result.get("overall_confidence", 0),
            completed_steps=result.get("completed_steps", []),
            errors=result.get("errors", []),
            timestamp=datetime.now()
        )
        
    except Exception as e:
        logger.error(f"Autofill failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/proposals")
async def get_proposals(
    skip: int = 0,
    limit: int = 10,
    status: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get CapEx proposals with filtering"""
    query = db.query(CapExProposal).filter(
        CapExProposal.account_id == current_user.account_id
    )
    
    if status:
        query = query.filter(CapExProposal.status == status)
    
    total = query.count()
    proposals = query.offset(skip).limit(limit).all()
    
    return {
        "proposals": proposals,
        "total": total,
        "skip": skip,
        "limit": limit
    }

@router.post("/proposals")
async def create_proposal(
    proposal_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new CapEx proposal"""
    try:
        proposal = CapExProposal(
            **proposal_data,
            account_id=current_user.account_id,
            organization_id=current_user.organization_id,
            created_by=current_user.id,
            status="draft"
        )
        
        db.add(proposal)
        db.commit()
        db.refresh(proposal)
        
        return {"success": True, "proposal": proposal}
        
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create proposal: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/proposals/{proposal_id}")
async def get_proposal(
    proposal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific CapEx proposal"""
    proposal = db.query(CapExProposal).filter(
        CapExProposal.id == proposal_id,
        CapExProposal.account_id == current_user.account_id
    ).first()
    
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    return proposal

@router.put("/proposals/{proposal_id}")
async def update_proposal(
    proposal_id: str,
    proposal_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a CapEx proposal"""
    proposal = db.query(CapExProposal).filter(
        CapExProposal.id == proposal_id,
        CapExProposal.account_id == current_user.account_id
    ).first()
    
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    for key, value in proposal_data.items():
        if hasattr(proposal, key):
            setattr(proposal, key, value)
    
    proposal.updated_at = datetime.utcnow()
    
    try:
        db.commit()
        db.refresh(proposal)
        return {"success": True, "proposal": proposal}
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to update proposal: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ===== AOP (Annual Operating Plan) Integration =====

@router.get("/aop/projects")
async def get_aop_projects(
    department: Optional[str] = None,
    fiscal_year: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get AOP projects for the current organization"""
    query = db.query(AOPProject).filter(
        AOPProject.account_id == current_user.account_id,
        AOPProject.organization_id == current_user.organization_id
    )
    
    if department:
        query = query.filter(AOPProject.department == department)
    
    if fiscal_year:
        query = query.filter(AOPProject.fiscal_year == fiscal_year)
    
    projects = query.all()
    
    return {
        "success": True,
        "projects": projects,
        "total": len(projects)
    }

@router.post("/aop/upload")
async def upload_aop_file(
    file: UploadFile = File(...),
    fiscal_year: int = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Upload AOP budget file (Excel/CSV)"""
    if not file.filename.endswith(('.xlsx', '.xls', '.csv')):
        raise HTTPException(
            status_code=400,
            detail="Invalid file format. Please upload Excel or CSV file."
        )
    
    try:
        # Process file and extract projects
        file_service = FileProcessingService()
        projects_data = await file_service.process_aop_file(file, fiscal_year)
        
        # Save projects to database
        created_count = 0
        for project_data in projects_data:
            project = AOPProject(
                **project_data,
                account_id=current_user.account_id,
                organization_id=current_user.organization_id,
                fiscal_year=fiscal_year
            )
            db.add(project)
            created_count += 1
        
        db.commit()
        
        return {
            "success": True,
            "message": f"Successfully uploaded {created_count} AOP projects",
            "projects_created": created_count
        }
        
    except Exception as e:
        db.rollback()
        logger.error(f"AOP upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ===== Workflow Management =====

@router.post("/proposals/{proposal_id}/submit")
async def submit_proposal_for_approval(
    proposal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Submit a proposal for approval workflow"""
    proposal = db.query(CapExProposal).filter(
        CapExProposal.id == proposal_id,
        CapExProposal.account_id == current_user.account_id
    ).first()
    
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    if proposal.status != "draft":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot submit proposal in {proposal.status} status"
        )
    
    # Update status and trigger workflow
    proposal.status = "pending_approval"
    proposal.submitted_at = datetime.utcnow()
    proposal.submitted_by = current_user.id
    
    try:
        db.commit()
        
        # TODO: Trigger approval workflow
        
        return {
            "success": True,
            "message": "Proposal submitted for approval",
            "proposal_id": proposal_id
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to submit proposal: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/proposals/{proposal_id}/workflow-status")
async def get_workflow_status(
    proposal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get the current workflow status of a proposal"""
    proposal = db.query(CapExProposal).filter(
        CapExProposal.id == proposal_id,
        CapExProposal.account_id == current_user.account_id
    ).first()
    
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    # TODO: Get actual workflow status
    return {
        "proposal_id": proposal_id,
        "status": proposal.status,
        "current_approver": None,
        "approval_history": []
    }

# ===== Analytics & Reporting =====

@router.get("/analytics/summary")
async def get_capex_summary(
    fiscal_year: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get CapEx analytics summary"""
    # Base query
    query = db.query(CapExProposal).filter(
        CapExProposal.account_id == current_user.account_id
    )
    
    if fiscal_year:
        # Filter by fiscal year based on created_at
        pass
    
    # Calculate summary statistics
    total_proposals = query.count()
    draft_count = query.filter(CapExProposal.status == "draft").count()
    pending_count = query.filter(CapExProposal.status == "pending_approval").count()
    approved_count = query.filter(CapExProposal.status == "approved").count()
    rejected_count = query.filter(CapExProposal.status == "rejected").count()
    
    # Calculate total amounts
    from sqlalchemy import func
    total_requested = db.query(func.sum(CapExProposal.estimated_cost)).filter(
        CapExProposal.account_id == current_user.account_id
    ).scalar() or 0
    
    total_approved = db.query(func.sum(CapExProposal.estimated_cost)).filter(
        CapExProposal.account_id == current_user.account_id,
        CapExProposal.status == "approved"
    ).scalar() or 0
    
    return {
        "total_proposals": total_proposals,
        "by_status": {
            "draft": draft_count,
            "pending_approval": pending_count,
            "approved": approved_count,
            "rejected": rejected_count
        },
        "financial_summary": {
            "total_requested": float(total_requested),
            "total_approved": float(total_approved),
            "approval_rate": (approved_count / total_proposals * 100) if total_proposals > 0 else 0
        }
    }

@router.get("/departments")
async def get_departments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get list of departments"""
    # This could be from a configuration or derived from existing data
    departments = [
        "IT", "Finance", "HR", "Operations", "Marketing",
        "Sales", "Engineering", "R&D", "Legal", "Facilities"
    ]
    
    return {"departments": departments}

# ===== Health Check =====

@router.get("/health")
async def health_check():
    """Check if CapEx service is healthy"""
    return {
        "status": "healthy",
        "service": "capex",
        "timestamp": datetime.now()
    }