"""
CapEx AOP Projects Router

This module provides FastAPI endpoints for AOP (Annual Operating Plan) projects management.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from typing import List, Dict, Optional
import logging
from datetime import datetime
from pydantic import BaseModel

from apps.api.db.database import get_db
from apps.api.middleware.auth import get_current_user, User
from apps.api.models.capex import AOPProject
from apps.api.utils.pagination import PaginationParams, PaginationResponse, PaginationFilters

logger = logging.getLogger(__name__)

router = APIRouter(tags=["CapEx AOP Projects"])


class AOPProjectResponse(BaseModel):
    """Response model for AOP project"""
    id: str
    project_name: str
    department: str
    budget_amount: float
    project_type: Optional[str] = None
    description: Optional[str] = None
    fiscal_year: Optional[int] = None
    priority: Optional[str] = None
    is_active: bool
    excel_row_number: Optional[int] = None
    excel_sheet_name: Optional[str] = None
    import_batch_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@router.get("/projects", response_model=PaginationResponse[AOPProjectResponse])
async def get_aop_projects(
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=1000, description="Number of items per page"),
    
    # Filter parameters
    department: Optional[str] = Query(None, description="Filter by department"),
    fiscal_year: Optional[int] = Query(None, description="Filter by fiscal year"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    project_type: Optional[str] = Query(None, description="Filter by project type"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in project name, description, and department"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (project_name, budget_amount, fiscal_year, created_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get paginated AOP projects for the current organization
    
    Args:
        page: Page number (1-based)
        page_size: Number of items per page
        department: Optional department filter
        fiscal_year: Optional fiscal year filter
        is_active: Filter by active status
        project_type: Optional project type filter
        search: Optional search term
        sort_by: Sort field
        sort_order: Sort order
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Paginated list of AOP projects
    """
    try:
        # Build base query
        query = db.query(AOPProject).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id
            )
        )
        
        # Apply filters
        if department:
            query = query.filter(AOPProject.department == department)
        
        if fiscal_year:
            query = query.filter(AOPProject.fiscal_year == fiscal_year)
        
        if is_active is not None:
            query = query.filter(AOPProject.is_active == is_active)
            
        if project_type:
            query = query.filter(AOPProject.project_type == project_type)
        
        # Apply search
        if search:
            search_conditions = [
                AOPProject.project_name.ilike(f"%{search}%"),
                AOPProject.description.ilike(f"%{search}%"),
                AOPProject.department.ilike(f"%{search}%")
            ]
            from sqlalchemy import or_
            query = query.filter(or_(*search_conditions))
        
        # Apply sorting
        allowed_sort_fields = ["project_name", "budget_amount", "fiscal_year", "created_at", "updated_at", "department", "priority"]
        if sort_by in allowed_sort_fields:
            sort_column = getattr(AOPProject, sort_by)
            if sort_order and sort_order.lower() == "desc":
                query = query.order_by(sort_column.desc())
            else:
                query = query.order_by(sort_column.asc())
        else:
            # Default sorting by created_at desc
            query = query.order_by(AOPProject.created_at.desc())
        
        # Apply pagination
        total = query.count()
        offset = (page - 1) * page_size
        projects = query.offset(offset).limit(page_size).all()
        
        # Convert to response format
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
                "excel_row_number": project.excel_row_number,
                "excel_sheet_name": project.excel_sheet_name,
                "import_batch_id": project.import_batch_id,
                "created_at": project.created_at.isoformat() if project.created_at else None,
                "updated_at": project.updated_at.isoformat() if project.updated_at else None
            }
            project_list.append(AOPProjectResponse(**project_dict))
        
        # Return paginated response
        return PaginationResponse.create(
            items=project_list,
            total=total,
            page=page,
            page_size=page_size
        )
        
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


@router.get("/projects-for-proposals")
async def get_aop_projects_for_proposals(
    department: Optional[str] = Query(None, description="Filter by department"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get AOP projects for proposal form selection
    
    Args:
        department: Optional department filter
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        List of AOP projects with budget information
    """
    try:
        # Build base query for active projects
        query = db.query(AOPProject).filter(
            and_(
                AOPProject.account_id == current_user.account_id,
                AOPProject.organization_id == current_user.organization_id,
                AOPProject.is_active == True
            )
        )
        
        # Apply department filter if provided
        if department:
            query = query.filter(AOPProject.department == department)
        
        # Get all matching projects
        projects = query.order_by(AOPProject.project_name.asc()).all()
        
        # Convert to response format
        project_list = []
        for project in projects:
            project_dict = {
                "id": str(project.id),
                "project_name": project.project_name,
                "department": project.department,
                "budget_amount": float(project.budget_amount),
                "budget_available": float(project.budget_amount),  # For now, assume full budget is available
                "project_type": project.project_type.value if project.project_type else None,
                "description": project.description,
                "fiscal_year": project.fiscal_year,
                "priority": project.priority
            }
            project_list.append(project_dict)
        
        return {
            "success": True,
            "projects": project_list,
            "total": len(project_list)
        }
        
    except Exception as e:
        logger.error(f"Error retrieving AOP projects for proposals: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve AOP projects for proposals: {str(e)}"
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
            func.count(AOPProject.id).label('count'),
            func.sum(AOPProject.budget_amount).label('total_budget')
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