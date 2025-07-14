"""
CapEx Intake Router

This module provides FastAPI endpoints for CapEx intake functionality,
including AOP file upload and project management.
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Optional
import logging
from datetime import datetime

from apps.api.db.database import get_db
from apps.api.middleware.auth import get_current_user, User
from assistants.capex.intake_agent import create_intake_agent, IntakeAgent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/capex/intake", tags=["CapEx Intake"])


@router.post("/upload-aop")
async def upload_aop_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Upload and process AOP (Annual Operating Plan) Excel file
    
    Args:
        file: Excel file containing AOP project data
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Dictionary with upload results
    """
    try:
        # Validate file type
        if not file.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(
                status_code=400,
                detail="File must be an Excel file (.xlsx or .xls)"
            )
        
        # Create intake agent
        intake_agent = create_intake_agent(db)
        
        # Parse Excel file
        projects = intake_agent.parse_aop_excel(file)
        
        if not projects:
            raise HTTPException(
                status_code=400,
                detail="No valid projects found in the Excel file"
            )
        
        # Store projects in database
        stored_projects = intake_agent.store_projects(
            projects=projects,
            account_id=str(current_user.account_id),
            organization_id=str(current_user.organization_id),
            created_by=str(current_user.id)
        )
        
        logger.info(f"Successfully uploaded {len(stored_projects)} AOP projects")
        
        return {
            "success": True,
            "message": f"Successfully uploaded {len(stored_projects)} AOP projects",
            "projects": stored_projects,
            "uploaded_at": datetime.utcnow().isoformat()
        }
        
    except ValueError as e:
        logger.error(f"Validation error in AOP upload: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error uploading AOP file: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to upload AOP file: {str(e)}"
        )


@router.get("/projects")
async def get_aop_projects(
    department: Optional[str] = Query(None, description="Filter by department"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get AOP projects for the current organization
    
    Args:
        department: Optional department filter
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        List of AOP projects
    """
    try:
        intake_agent = create_intake_agent(db)
        
        projects = intake_agent.get_aop_projects(
            account_id=str(current_user.account_id),
            organization_id=str(current_user.organization_id),
            department=department
        )
        
        return {
            "success": True,
            "projects": projects,
            "total_count": len(projects)
        }
        
    except Exception as e:
        logger.error(f"Error retrieving AOP projects: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve AOP projects: {str(e)}"
        )


@router.delete("/projects/{project_id}")
async def delete_aop_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Delete an AOP project
    
    Args:
        project_id: ID of the project to delete
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        Success message
    """
    try:
        intake_agent = create_intake_agent(db)
        
        success = intake_agent.delete_aop_project(
            project_id=project_id,
            account_id=str(current_user.account_id),
            organization_id=str(current_user.organization_id)
        )
        
        if not success:
            raise HTTPException(
                status_code=404,
                detail="AOP project not found"
            )
        
        return {
            "success": True,
            "message": "AOP project deleted successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting AOP project: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete AOP project: {str(e)}"
        )


@router.get("/template")
async def download_aop_template():
    """
    Download AOP Excel template
    
    Returns:
        Excel template file
    """
    try:
        # Create template data
        template_data = {
            'Department': ['IT', 'Finance', 'Operations'],
            'Project Name': ['Server Upgrade 2024', 'Budget System', 'Facility Maintenance'],
            'Budget Amount': [50000.00, 25000.00, 15000.00],
            'Type': ['Infrastructure', 'Software', 'Facilities']
        }
        
        # Create DataFrame
        import pandas as pd
        df = pd.DataFrame(template_data)
        
        # Save to BytesIO
        from io import BytesIO
        output = BytesIO()
        df.to_excel(output, index=False)
        output.seek(0)
        
        from fastapi.responses import Response
        return Response(
            content=output.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=aop_template.xlsx"}
        )
        
    except Exception as e:
        logger.error(f"Error creating AOP template: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create AOP template: {str(e)}"
        )


@router.get("/departments")
async def get_valid_departments():
    """
    Get list of valid departments for AOP projects
    
    Returns:
        List of valid departments
    """
    from assistants.capex.intake_agent import VALID_DEPARTMENTS
    
    return {
        "success": True,
        "departments": sorted(list(VALID_DEPARTMENTS))
    }


@router.get("/stats")
async def get_aop_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get AOP statistics for the current organization
    
    Args:
        db: Database session
        current_user: Current authenticated user
        
    Returns:
        AOP statistics
    """
    try:
        intake_agent = create_intake_agent(db)
        
        # Get all projects
        projects = intake_agent.get_aop_projects(
            account_id=str(current_user.account_id),
            organization_id=str(current_user.organization_id)
        )
        
        # Calculate statistics
        total_projects = len(projects)
        total_budget = sum(project['budget_amount'] for project in projects)
        
        # Department breakdown
        dept_stats = {}
        for project in projects:
            dept = project['department']
            if dept not in dept_stats:
                dept_stats[dept] = {'count': 0, 'budget': 0}
            dept_stats[dept]['count'] += 1
            dept_stats[dept]['budget'] += project['budget_amount']
        
        return {
            "success": True,
            "stats": {
                "total_projects": total_projects,
                "total_budget": total_budget,
                "department_breakdown": dept_stats,
                "average_budget": total_budget / total_projects if total_projects > 0 else 0
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting AOP stats: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get AOP stats: {str(e)}"
        ) 