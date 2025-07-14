"""
CapEx Approved Projects Router

This module provides FastAPI endpoints for viewing approved CapEx projects (read-only).
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Optional
import logging
from datetime import datetime

from apps.api.db.database import get_db
from apps.api.middleware.auth import get_current_user, User
from apps.api.models.capex import CapExProposal, ApprovalStatus
from sqlalchemy import and_

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/capex/approved", tags=["CapEx Approved Projects"])


@router.get("/projects")
async def get_approved_projects(
    department: Optional[str] = Query(None, description="Filter by department"),
    project_type: Optional[str] = Query(None, description="Filter by project type"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get approved CapEx projects for the current organization (read-only)
    
    Args:
        department: Optional department filter
        project_type: Optional project type filter
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        List of approved CapEx projects
    """
    try:
        # Build query filters - only approved proposals
        filters = [
            CapExProposal.account_id == current_user.account_id,
            CapExProposal.organization_id == current_user.organization_id,
            CapExProposal.approval_status == ApprovalStatus.APPROVED
        ]
        
        if department:
            filters.append(CapExProposal.department == department)
        
        if project_type:
            filters.append(CapExProposal.project_type == project_type)
        
        # Query approved proposals
        approved_proposals = db.query(CapExProposal).filter(and_(*filters)).all()
        
        # Convert to dict format
        approved_list = []
        for proposal in approved_proposals:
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
                "approval_level": proposal.approval_level.value if proposal.approval_level else None,
                "business_case": proposal.business_case,
                "recommendations": proposal.recommendations,
                "compliance_notes": proposal.compliance_notes,
                "approved_at": proposal.updated_at.isoformat() if proposal.updated_at else None,
                "created_at": proposal.created_at.isoformat() if proposal.created_at else None
            }
            approved_list.append(proposal_dict)
        
        return {
            "success": True,
            "approved_projects": approved_list,
            "total_count": len(approved_list)
        }
        
    except Exception as e:
        logger.error(f"Error retrieving approved projects: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve approved projects: {str(e)}"
        )


@router.get("/projects/{project_id}")
async def get_approved_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get a specific approved CapEx project by ID (read-only)
    
    Args:
        project_id: ID of the approved project to retrieve
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Approved project details
    """
    try:
        proposal = db.query(CapExProposal).filter(
            and_(
                CapExProposal.id == project_id,
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id,
                CapExProposal.approval_status == ApprovalStatus.APPROVED
            )
        ).first()
        
        if not proposal:
            raise HTTPException(
                status_code=404,
                detail="Approved project not found"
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
            "approval_level": proposal.approval_level.value if proposal.approval_level else None,
            "business_case": proposal.business_case,
            "validation_result": proposal.validation_result,
            "budget_result": proposal.budget_result,
            "aop_match_result": proposal.aop_match_result,
            "overall_status": proposal.overall_status,
            "recommendations": proposal.recommendations,
            "compliance_notes": proposal.compliance_notes,
            "approved_at": proposal.updated_at.isoformat() if proposal.updated_at else None,
            "created_at": proposal.created_at.isoformat() if proposal.created_at else None
        }
        
        return {
            "success": True,
            "approved_project": proposal_dict
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving approved project: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve approved project: {str(e)}"
        )


@router.get("/stats")
async def get_approved_projects_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get approved projects statistics
    
    Args:
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Approved projects statistics
    """
    try:
        # Get total approved projects
        total_approved = db.query(CapExProposal).filter(
            and_(
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id,
                CapExProposal.approval_status == ApprovalStatus.APPROVED
            )
        ).count()
        
        # Get total approved amount
        total_amount = db.query(CapExProposal.amount).filter(
            and_(
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id,
                CapExProposal.approval_status == ApprovalStatus.APPROVED
            )
        ).all()
        
        total_approved_amount = sum(float(amount[0]) for amount in total_amount)
        
        # Get approved projects by department
        dept_stats = db.query(
            CapExProposal.department,
            db.func.count(CapExProposal.id).label('count'),
            db.func.sum(CapExProposal.amount).label('total_amount')
        ).filter(
            and_(
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id,
                CapExProposal.approval_status == ApprovalStatus.APPROVED
            )
        ).group_by(CapExProposal.department).all()
        
        department_stats = []
        for dept, count, amount in dept_stats:
            department_stats.append({
                "department": dept,
                "project_count": count,
                "total_amount": float(amount) if amount else 0.0
            })
        
        # Get approved projects by type
        type_stats = db.query(
            CapExProposal.project_type,
            db.func.count(CapExProposal.id).label('count'),
            db.func.sum(CapExProposal.amount).label('total_amount')
        ).filter(
            and_(
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id,
                CapExProposal.approval_status == ApprovalStatus.APPROVED
            )
        ).group_by(CapExProposal.project_type).all()
        
        type_stats_list = []
        for project_type, count, amount in type_stats:
            type_stats_list.append({
                "project_type": project_type.value if project_type else "Unknown",
                "project_count": count,
                "total_amount": float(amount) if amount else 0.0
            })
        
        return {
            "success": True,
            "stats": {
                "total_approved_projects": total_approved,
                "total_approved_amount": total_approved_amount,
                "department_stats": department_stats,
                "type_stats": type_stats_list
            }
        }
        
    except Exception as e:
        logger.error(f"Error retrieving approved projects stats: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve approved projects stats: {str(e)}"
        )


@router.get("/departments")
async def get_approved_departments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get list of departments from approved projects
    
    Args:
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        List of departments with approved projects
    """
    try:
        departments = db.query(CapExProposal.department).filter(
            and_(
                CapExProposal.account_id == current_user.account_id,
                CapExProposal.organization_id == current_user.organization_id,
                CapExProposal.approval_status == ApprovalStatus.APPROVED
            )
        ).distinct().all()
        
        department_list = [dept[0] for dept in departments if dept[0]]
        
        return {
            "success": True,
            "departments": department_list
        }
        
    except Exception as e:
        logger.error(f"Error retrieving approved departments: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve approved departments: {str(e)}"
        ) 