"""
AOP Upload and Dashboard Router

Handles file uploads, project listing, and dashboard metrics endpoints.
"""

import logging
from typing import Optional, Dict, Any, List
from uuid import UUID, uuid4
from enum import Enum

from fastapi import (
    APIRouter, Depends, HTTPException, UploadFile, File, Form, 
    Query, status, Response
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError

from core_platform.db.async_session import get_async_session
from core_platform.services.token_service import decode_token
from assistants.finance.services import AOPUploadService
from core_platform.entities.finance import ProjectStatus

logger = logging.getLogger(__name__)
security = HTTPBearer()


# ============================================================================
# Response Models for OpenAPI Documentation
# ============================================================================

class ErrorResponse(BaseModel):
    """Standard error response."""
    detail: str = Field(..., description="Error message")
    code: Optional[str] = Field(None, description="Error code")
    errors: Optional[List[str]] = Field(None, description="List of validation errors")


class UploadSummaryResponse(BaseModel):
    """Upload operation summary."""
    success: bool = Field(..., description="Whether upload was successful")
    version: int = Field(..., description="Version number assigned to this upload")
    version_note: Optional[str] = Field(None, description="Optional note for this version")
    projects_created: int = Field(0, description="Number of new projects created")
    projects_updated: int = Field(0, description="Number of existing projects updated")
    projects_skipped: int = Field(0, description="Number of projects skipped")
    total_rows: int = Field(0, description="Total rows processed")
    errors: List[str] = Field(default_factory=list, description="List of error messages")
    processing_time: float = Field(..., description="Processing time in seconds")
    uploaded_by: str = Field(..., description="User ID who performed upload")
    uploaded_at: str = Field(..., description="Upload timestamp")


class ProjectResponse(BaseModel):
    """Project with year allocations."""
    id: str
    project_no: str
    name: str
    description: Optional[str]
    department: str  # Changed from dept_id to department
    type: Optional[str]
    nature: Optional[str]
    priority: Optional[str]
    status: Optional[str]
    version: int
    total_budget: float
    years: List[Dict[str, Any]]
    created_at: Optional[str]
    updated_at: Optional[str]


class DashboardResponse(BaseModel):
    """Dashboard metrics response."""
    total_projects: int = Field(..., description="Total number of projects")
    total_budget: float = Field(..., description="Total budget across all projects")
    by_department: List[Dict[str, Any]] = Field(..., description="Metrics by department")
    by_status: Dict[str, int] = Field(..., description="Project count by status")
    by_type: Dict[str, int] = Field(..., description="Project count by type")
    by_priority: Dict[str, int] = Field(..., description="Project count by priority")
    latest_version: int = Field(..., description="Latest upload version number")


class SummaryResponse(BaseModel):
    """Projects summary statistics."""
    total_projects: int
    total_budget: float
    by_status: Dict[str, int]
    average_budget: float


# ============================================================================
# Router Configuration with Tags
# ============================================================================

router = APIRouter(
    prefix="/aop",
    tags=["AOP Management"],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Forbidden"},
        500: {"model": ErrorResponse, "description": "Internal Server Error"}
    }
)


# ============================================================================
# Dependencies with Error Handling
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Get current user from JWT token.
    
    Raises:
        HTTPException: 401 if token is invalid or expired
    """
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            logger.warning("Invalid token provided")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"}
            )
        return payload
    except ValueError as e:
        logger.error(f"Token decode error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token validation failed",
            headers={"WWW-Authenticate": "Bearer"}
        )
    except Exception as e:
        logger.error(f"Unexpected auth error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed",
            headers={"WWW-Authenticate": "Bearer"}
        )


async def get_account_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
    """
    Extract account ID from current user.
    
    Raises:
        HTTPException: 403 if no account associated with user
    """
    account_id = current_user.get("account_id")
    if not account_id:
        logger.warning(f"User {current_user.get('user_id')} has no account")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No account associated with user. Please contact administrator."
        )
    
    try:
        return UUID(account_id)
    except ValueError:
        logger.error(f"Invalid account ID format: {account_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid account configuration"
        )


# ============================================================================
# Upload Endpoint with Comprehensive Error Handling
# ============================================================================

@router.post(
    "/upload",
    summary="Upload AOP Projects",
    description="Upload Excel/CSV file containing AOP project data",
    response_model=UploadSummaryResponse,
    responses={
        200: {"description": "Upload processed successfully", "model": UploadSummaryResponse},
        400: {"description": "Invalid file or data", "model": ErrorResponse},
        413: {"description": "File too large", "model": ErrorResponse},
        422: {"description": "Unprocessable entity", "model": ErrorResponse}
    },
    tags=["Upload"]
)
async def upload_aop_file(
    file: UploadFile = File(
        ..., 
        description="Excel (.xlsx, .xls) or CSV file with project data"
    ),
    version_note: Optional[str] = Form(
        None, 
        description="Optional note describing this upload",
        max_length=500
    ),
    current_user: dict = Depends(get_current_user),
    account_id: UUID = Depends(get_account_id),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Upload Excel/CSV file with AOP project data.
    
    ## File Format Requirements
    
    ### Required Columns:
    - **Project Name**: Unique project identifier
    - **Department**: Department or workspace name
    - **Cost/Budget**: Total budget (must be > 0)
    
    ### Optional Columns:
    - **Type**: growth, maintenance, replacement, regulatory, strategic
    - **Nature**: new, expansion, upgrade, refurbishment
    - **Priority**: critical, high, medium, low
    - **FY20XX_Planned**: Planned budget for fiscal year
    - **FY20XX_Approved**: Approved budget for fiscal year
    
    ## Processing Rules
    - Duplicate projects (by name + department) are skipped
    - Invalid rows are reported with specific error messages
    - All valid projects are saved in a single transaction
    - Version number is auto-incremented
    
    ## File Limits
    - Maximum file size: 10MB
    - Supported formats: CSV, XLSX, XLS
    """
    # Validate file presence
    if not file or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No file provided. Please select a file to upload."
        )
    
    # Validate file extension
    filename = file.filename.lower()
    valid_extensions = ['csv', 'xlsx', 'xls']
    file_ext = filename.split('.')[-1] if '.' in filename else ''
    
    if file_ext not in valid_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file format '.{file_ext}'. Supported formats: {', '.join(valid_extensions)}"
        )
    
    # Read and validate file size
    try:
        content = await file.read()
        max_size = 10 * 1024 * 1024  # 10MB
        
        if len(content) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File is empty. Please upload a file with data."
            )
        
        if len(content) > max_size:
            size_mb = len(content) / (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size ({size_mb:.1f}MB) exceeds maximum allowed size (10MB)"
            )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"File read error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to read file. Please ensure the file is not corrupted."
        )
    
    # Process upload
    try:
        # Get user ID with fallback - JWT tokens have user_id in 'sub' field
        user_id_str = current_user.get("sub") or current_user.get("user_id")
        user_id = UUID(user_id_str) if user_id_str else uuid4()
        
        # Initialize service and process
        service = AOPUploadService(session)
        result = await service.upload_aop(
            file=content,
            filename=file.filename,
            account_id=account_id,
            user_id=user_id,
            version_note=version_note
        )
        
        # Convert to response model
        return UploadSummaryResponse(**result)
        
    except ValueError as e:
        # Handle validation errors from service
        logger.warning(f"Upload validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except SQLAlchemyError as e:
        # Handle database errors
        logger.error(f"Database error during upload: {e}")
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred. Please try again or contact support."
        )
    except Exception as e:
        # Handle unexpected errors
        logger.error(f"Unexpected upload error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during upload processing."
        )


# ============================================================================
# Projects Listing Endpoint with Filtering
# ============================================================================

@router.get(
    "/projects",
    summary="List AOP Projects",
    description="Retrieve list of AOP projects with optional filters",
    response_model=List[ProjectResponse],
    responses={
        200: {"description": "Projects retrieved successfully"},
        400: {"description": "Invalid filter parameters", "model": ErrorResponse}
    },
    tags=["Projects"]
)
async def list_projects(
    department: Optional[str] = Query(
        None, 
        description="Filter by department name"
    ),
    status: Optional[str] = Query(
        None, 
        description="Filter by status",
        regex="^(draft|submitted|under_review|approved|rejected|on_hold|completed)$"
    ),
    type: Optional[str] = Query(
        None, 
        description="Filter by project type",
        regex="^(growth|maintenance|replacement|regulatory|strategic)$"
    ),
    priority: Optional[str] = Query(
        None,
        description="Filter by priority",
        regex="^(critical|high|medium|low)$"
    ),
    min_budget: Optional[float] = Query(
        None,
        description="Minimum total budget",
        ge=0
    ),
    max_budget: Optional[float] = Query(
        None,
        description="Maximum total budget",
        ge=0
    ),
    limit: int = Query(
        100, 
        ge=1, 
        le=500, 
        description="Maximum number of results"
    ),
    offset: int = Query(
        0, 
        ge=0, 
        description="Number of results to skip"
    ),
    account_id: UUID = Depends(get_account_id),
    session: AsyncSession = Depends(get_async_session)
):
    """
    List projects with advanced filtering options.
    
    ## Filtering
    - Combine multiple filters for refined results
    - All filters are optional and work with AND logic
    - Budget filters apply to total project budget
    
    ## Pagination
    - Use `limit` and `offset` for pagination
    - Maximum 500 results per request
    
    ## Response
    - Projects include complete year breakdowns
    - Results sorted by creation date (newest first)
    """
    # Validate budget range
    if min_budget is not None and max_budget is not None and min_budget > max_budget:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="min_budget cannot be greater than max_budget"
        )
    
    try:
        # Build filters dictionary
        filters = {
            'department': department,
            'status': ProjectStatus[status.upper()] if status else None,
            'type': type,
            'priority': priority,
            'min_budget': min_budget,
            'max_budget': max_budget,
            'limit': limit,
            'offset': offset
        }
        
        # Remove None values
        filters = {k: v for k, v in filters.items() if v is not None}
        
        # Get projects
        service = AOPUploadService(session)
        projects = await service.list_projects(
            account_id=account_id,
            filters=filters
        )
        
        # Convert to response models
        return [ProjectResponse(**p) for p in projects]
        
    except KeyError as e:
        logger.warning(f"Invalid filter value: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid filter value: {str(e)}"
        )
    except SQLAlchemyError as e:
        logger.error(f"Database error listing projects: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving projects"
        )
    except Exception as e:
        logger.error(f"Unexpected error listing projects: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve projects"
        )


# ============================================================================
# Dashboard Metrics Endpoint
# ============================================================================

@router.get(
    "/dashboard",
    summary="Get Dashboard Metrics",
    description="Retrieve comprehensive dashboard metrics for AOP projects",
    response_model=DashboardResponse,
    responses={
        200: {"description": "Metrics retrieved successfully"}
    },
    tags=["Dashboard"]
)
async def get_dashboard_metrics(
    department: Optional[str] = Query(
        None,
        description="Filter metrics by department name"
    ),
    account_id: UUID = Depends(get_account_id),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Get comprehensive dashboard metrics.
    
    ## Metrics Included
    - Total project count and budget
    - Department-wise breakdown
    - Status distribution
    - Type and priority distributions
    - Latest upload version
    
    ## Use Cases
    - Dashboard visualization
    - Executive summaries
    - Budget planning
    - Department performance tracking
    """
    try:
        service = AOPUploadService(session)
        
        # Get metrics with optional department filter
        if department:
            # Modify the service call to handle department filtering
            filters = {'department': department}
            projects = await service.list_projects(account_id, filters)
            
            # Calculate metrics from filtered projects
            metrics = {
                'total_projects': len(projects),
                'total_budget': sum(p.get('total_budget', 0) for p in projects),
                'by_department': [],  # Will be filled if needed
                'by_status': {},
                'by_type': {},
                'by_priority': {},
                'latest_version': max((p.get('version', 1) for p in projects), default=1)
            }
            
            # Count by status, type, priority
            for project in projects:
                status = project.get('status', 'unknown')
                metrics['by_status'][status] = metrics['by_status'].get(status, 0) + 1
                
                type_val = project.get('type', 'unknown')
                metrics['by_type'][type_val] = metrics['by_type'].get(type_val, 0) + 1
                
                priority = project.get('priority', 'unknown')
                metrics['by_priority'][priority] = metrics['by_priority'].get(priority, 0) + 1
        else:
            # Get full metrics
            metrics = await service.get_dashboard_metrics(account_id)
        
        return DashboardResponse(**metrics)
        
    except SQLAlchemyError as e:
        logger.error(f"Database error getting metrics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while calculating metrics"
        )
    except Exception as e:
        logger.error(f"Unexpected error getting metrics: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to calculate dashboard metrics"
        )


# ============================================================================
# Utility Endpoints
# ============================================================================

@router.get(
    "/export/template",
    summary="Download Upload Template",
    description="Download Excel template with sample data for AOP upload",
    responses={
        200: {
            "description": "Excel template file",
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}
            }
        },
        500: {"description": "Failed to generate template", "model": ErrorResponse}
    },
    tags=["Utilities"]
)
async def download_upload_template():
    """
    Download Excel template for AOP project upload.
    
    ## Template Contents
    - Sample data with proper formatting
    - All required and optional columns
    - Instructions sheet with field descriptions
    - Valid enum values for dropdowns
    
    ## Usage
    1. Download the template
    2. Fill in your project data
    3. Upload using the /upload endpoint
    """
    try:
        import pandas as pd
        import io
        
        # Create sample data
        template_data = {
            'Project Name': ['Infrastructure Upgrade', 'Software License Renewal', 'Security Enhancement'],
            'Department': ['IT', 'Finance', 'Security'],
            'Project No': ['PROJ-001', 'PROJ-002', 'PROJ-003'],
            'Description': [
                'Upgrade data center infrastructure',
                'Annual software license renewal',
                'Implement new security measures'
            ],
            'Type': ['growth', 'maintenance', 'regulatory'],
            'Nature': ['new', 'upgrade', 'expansion'],
            'Priority': ['high', 'medium', 'critical'],
            'Category': ['Infrastructure', 'Software', 'Compliance'],
            'Cost': [1500000, 500000, 750000],
            'WBS Number': ['WBS001', 'WBS002', 'WBS003'],
            'FY2025_Planned': [500000, 200000, 250000],
            'FY2025_Approved': [450000, 200000, 0],
            'FY2026_Planned': [500000, 150000, 250000],
            'FY2026_Approved': [0, 0, 0],
            'FY2027_Planned': [500000, 150000, 250000],
            'FY2027_Approved': [0, 0, 0]
        }
        
        df = pd.DataFrame(template_data)
        
        # Create Excel file with multiple sheets
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            # Main data sheet
            df.to_excel(writer, sheet_name='AOP Projects', index=False)
            
            # Instructions sheet
            instructions = pd.DataFrame({
                'Field': [
                    'Project Name', 'Department', 'Cost', 'Project No',
                    'Type', 'Nature', 'Priority', 'Status', 'Category',
                    'Description', 'WBS Number', 'FY20XX_Planned', 'FY20XX_Approved'
                ],
                'Required': [
                    'Yes', 'Yes', 'Yes', 'No',
                    'No', 'No', 'No', 'No', 'No',
                    'No', 'No', 'No', 'No'
                ],
                'Description': [
                    'Unique project name within department',
                    'Department or workspace name',
                    'Total project budget (must be > 0)',
                    'Project number (auto-generated if blank)',
                    'Project type classification',
                    'Nature of the project',
                    'Priority level',
                    'Approval status',
                    'Custom category',
                    'Detailed project description',
                    'Work Breakdown Structure number',
                    'Planned budget for fiscal year',
                    'Approved budget for fiscal year'
                ],
                'Valid Values': [
                    'Any text (max 255 chars)',
                    'Existing department name',
                    'Positive number',
                    'Any text (max 50 chars)',
                    'growth, maintenance, replacement, regulatory, strategic',
                    'new, expansion, upgrade, refurbishment',
                    'critical, high, medium, low',
                    'draft, submitted, approved',
                    'Any text (max 100 chars)',
                    'Any text',
                    'Any text (max 100 chars)',
                    'Positive number',
                    'Positive number'
                ],
                'Default': [
                    '',
                    '',
                    '',
                    'AUTO-GENERATED',
                    'growth',
                    'new',
                    'medium',
                    'draft',
                    '',
                    '',
                    '',
                    '0',
                    '0'
                ]
            })
            instructions.to_excel(writer, sheet_name='Instructions', index=False)
            
            # Enum values sheet for reference
            enums = pd.DataFrame({
                'Types': ['growth', 'maintenance', 'replacement', 'regulatory', 'strategic'],
                'Natures': ['new', 'expansion', 'upgrade', 'refurbishment', ''],
                'Priorities': ['critical', 'high', 'medium', 'low', ''],
                'Statuses': ['draft', 'submitted', 'under_review', 'approved', 'rejected']
            })
            enums.to_excel(writer, sheet_name='Valid Values', index=False)
        
        output.seek(0)
        
        return StreamingResponse(
            io.BytesIO(output.read()),
            media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={
                'Content-Disposition': 'attachment; filename=aop_upload_template.xlsx',
                'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            }
        )
        
    except ImportError as e:
        logger.error(f"Missing required package: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Required packages not installed. Please contact administrator."
        )
    except Exception as e:
        logger.error(f"Failed to generate template: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate template file"
        )


@router.get(
    "/projects/summary",
    summary="Get Projects Summary",
    description="Get summary statistics of all projects",
    response_model=SummaryResponse,
    responses={
        200: {"description": "Summary retrieved successfully"}
    },
    tags=["Projects"]
)
async def get_projects_summary(
    account_id: UUID = Depends(get_account_id),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Get quick summary statistics of projects.
    
    ## Statistics Included
    - Total project count
    - Total and average budget
    - Distribution by status
    
    ## Use Cases
    - Quick overview
    - Status reports
    - Budget summaries
    """
    try:
        service = AOPUploadService(session)
        
        # Get all projects
        projects = await service.list_projects(account_id)
        
        if not projects:
            return SummaryResponse(
                total_projects=0,
                total_budget=0.0,
                by_status={},
                average_budget=0.0
            )
        
        # Calculate summary
        total_projects = len(projects)
        total_budget = sum(p.get('total_budget', 0) for p in projects)
        
        # Count by status
        status_counts = {}
        for project in projects:
            status = project.get('status', 'unknown')
            status_counts[status] = status_counts.get(status, 0) + 1
        
        return SummaryResponse(
            total_projects=total_projects,
            total_budget=total_budget,
            by_status=status_counts,
            average_budget=total_budget / total_projects if total_projects > 0 else 0
        )
        
    except SQLAlchemyError as e:
        logger.error(f"Database error getting summary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while calculating summary"
        )
    except Exception as e:
        logger.error(f"Unexpected error getting summary: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to calculate project summary"
        )



@router.get(
    "/health",
    summary="Health Check",
    description="Check if AOP service is healthy",
    response_model=Dict[str, str],
    tags=["Utilities"]
)
async def health_check():
    """
    Service health check endpoint.
    
    Returns:
        Status and service name
    """
    return {
        "status": "healthy",
        "service": "aop-management",
        "version": "1.0.0"
    }