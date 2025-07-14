"""
CapEx AOP Projects Router

This module provides FastAPI endpoints for AOP (Annual Operating Plan) projects management.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Optional
import logging
from datetime import datetime

from apps.api.db.database import get_db
from apps.api.middleware.auth import get_current_user, User
from apps.api.models.capex import AOPProject
from sqlalchemy import and_

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/capex/aop", tags=["CapEx AOP Projects"])


@router.get("/projects")
async def get_aop_projects(
    department: Optional[str] = Query(None, description="Filter by department"),
    fiscal_year: Optional[int] = Query(None, description="Filter by fiscal year"),
    is_active: Optional[bool] = Query(True, description="Filter by active status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get AOP projects for the current organization
    
    Args:
        department: Optional department filter
        fiscal_year: Optional fiscal year filter
        is_active: Filter by active status
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        List of AOP projects
    """
    try:
        # Build query filters
        filters = [
            AOPProject.account_id == current_user.account_id,
            AOPProject.organization_id == current_user.organization_id
        ]
        
        if department:
            filters.append(AOPProject.department == department)
        
        if fiscal_year:
            filters.append(AOPProject.fiscal_year == fiscal_year)
        
        if is_active is not None:
            filters.append(AOPProject.is_active == is_active)
        
        # Query projects
        projects = db.query(AOPProject).filter(and_(*filters)).all()
        
        # Convert to dict format
        project_list = []
        for project in projects:
            project_dict = {
                "id": str(project.id),
                "project_name": project.project_name,
                "department": project.department,
                "budget_amount": float(project.budget_amount),
                "project_type": project.project_type.value if project.project_type else None,
                "description": project.description,
                "fiscal_year": project.fiscal_year,
                "priority": project.priority,
                "is_active": project.is_active,
                "created_at": project.created_at.isoformat() if project.created_at else None,
                "updated_at": project.updated_at.isoformat() if project.updated_at else None
            }
            project_list.append(project_dict)
        
        return {
            "success": True,
            "projects": project_list,
            "total_count": len(project_list)
        }
        
    except Exception as e:
        logger.error(f"Error retrieving AOP projects: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve AOP projects: {str(e)}"
        )


@router.get("/projects/{project_id}")
async def get_aop_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get a specific AOP project by ID
    
    Args:
        project_id: ID of the project to retrieve
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        AOP project details
    """
    try:
        project = db.query(AOPProject).filter(
            and_(
                AOPProject.id == project_id,
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id
            )
        ).first()
        
        if not project:
            raise HTTPException(
                status_code=404,
                detail="AOP project not found"
            )
        
        project_dict = {
            "id": str(project.id),
            "project_name": project.project_name,
            "department": project.department,
            "budget_amount": float(project.budget_amount),
            "project_type": project.project_type.value if project.project_type else None,
            "description": project.description,
            "fiscal_year": project.fiscal_year,
            "priority": project.priority,
            "is_active": project.is_active,
            "excel_row_number": project.excel_row_number,
            "excel_sheet_name": project.excel_sheet_name,
            "import_batch_id": project.import_batch_id,
            "created_at": project.created_at.isoformat() if project.created_at else None,
            "updated_at": project.updated_at.isoformat() if project.updated_at else None
        }
        
        return {
            "success": True,
            "project": project_dict
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving AOP project: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve AOP project: {str(e)}"
        )


@router.get("/departments")
async def get_aop_departments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get list of departments from AOP projects
    
    Args:
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        List of departments
    """
    try:
        departments = db.query(AOPProject.department).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id,
                AOPProject.is_active == True
            )
        ).distinct().all()
        
        department_list = [dept[0] for dept in departments if dept[0]]
        
        return {
            "success": True,
            "departments": department_list
        }
        
    except Exception as e:
        logger.error(f"Error retrieving departments: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve departments: {str(e)}"
        )


@router.get("/stats")
async def get_aop_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get AOP projects statistics
    
    Args:
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        AOP statistics
    """
    try:
        # Get total projects
        total_projects = db.query(AOPProject).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id
            )
        ).count()
        
        # Get active projects
        active_projects = db.query(AOPProject).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id,
                AOPProject.is_active == True
            )
        ).count()
        
        # Get total budget
        total_budget = db.query(AOPProject.budget_amount).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id,
                AOPProject.is_active == True
            )
        ).all()
        
        total_budget_amount = sum(float(budget[0]) for budget in total_budget)
        
        # Get projects by department
        dept_stats = db.query(
            AOPProject.department,
            db.func.count(AOPProject.id).label('count'),
            db.func.sum(AOPProject.budget_amount).label('total_budget')
        ).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id,
                AOPProject.is_active == True
            )
        ).group_by(AOPProject.department).all()
        
        department_stats = []
        for dept, count, budget in dept_stats:
            department_stats.append({
                "department": dept,
                "project_count": count,
                "total_budget": float(budget) if budget else 0.0
            })
        
        return {
            "success": True,
            "stats": {
                "total_projects": total_projects,
                "active_projects": active_projects,
                "total_budget": total_budget_amount,
                "department_stats": department_stats
            }
        }
        
    except Exception as e:
        logger.error(f"Error retrieving AOP stats: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve AOP stats: {str(e)}"
        ) 