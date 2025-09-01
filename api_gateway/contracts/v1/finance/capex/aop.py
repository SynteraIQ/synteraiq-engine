# api_gateway/contracts/finance/capex/aop.py
"""
AOP (Annual Operating Plan) Contracts

API contracts for AOP project management with year allocations.
"""

from pydantic import Field, field_validator, model_validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse, TimestampedContract


# ============================================================================
# Request Contracts
# ============================================================================

class AOPProjectYearRequest(BaseRequest):
    """Contract for year allocation data"""

    fiscal_year: int = Field(
        ...,
        ge=2020,
        le=2050,
        description="Fiscal year",
        example=2025
    )

    currency: Optional[str] = Field(
        None,
        max_length=3,
        description="Currency code (defaults to base currency)",
        example="USD"
    )

    exchange_rate: Optional[Decimal] = Field(
        None,
        gt=0,
        description="Exchange rate to base currency"
    )

    # Budget amounts
    amount_in_currency: Optional[Decimal] = Field(
        None,
        description="Amount in original currency"
    )

    planned: Decimal = Field(
        Decimal("0"),
        description="Planned budget"
    )

    actuals_till_date: Decimal = Field(
        Decimal("0"),
        description="Actuals spent till date"
    )

    estimate: Decimal = Field(
        Decimal("0"),
        description="Estimated budget"
    )

    likely: Decimal = Field(
        Decimal("0"),
        description="Likely budget"
    )

    approved: Decimal = Field(
        Decimal("0"),
        description="Approved budget"
    )

    class Config:
        title = "AOP Project Year"
        description = "Year allocation for AOP project"


class CreateAOPProjectRequest(BaseRequest):
    """Contract for creating a new AOP project"""

    # Basic Information
    project_no: Optional[str] = Field(
        None,
        max_length=50,
        description="Project number (auto-generated if not provided)",
        example="AOP-2025-001"
    )

    name: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="Project name",
        example="IT Infrastructure Upgrade"
    )

    description: Optional[str] = Field(
        None,
        max_length=2000,
        description="Project description"
    )

    department_id: UUID = Field(
        ...,
        description="Department ID",
        example="550e8400-e29b-41d4-a716-446655440000"
    )

    # Classification
    type: str = Field(
        "GROWTH",
        description="Project type: GROWTH, MAINTENANCE, REPLACEMENT, etc.",
        example="GROWTH"
    )

    nature: str = Field(
        "INFRASTRUCTURE",
        description="Project nature: INFRASTRUCTURE, SOFTWARE, etc.",
        example="INFRASTRUCTURE"
    )

    priority: str = Field(
        "p2",
        description="Priority: p1, p2, p3, p4",
        example="p2"
    )

    category: Optional[str] = Field(
        None,
        description="Project category"
    )

    # WBS Information
    io_wbs_issued: bool = Field(
        False,
        description="Whether IO/WBS has been issued"
    )

    wbs_number: Optional[str] = Field(
        None,
        description="WBS number if issued"
    )

    covered_in_mytp: bool = Field(
        False,
        description="Whether covered in MYTP"
    )

    # Status and version
    status: str = Field(
        "draft",
        description="Project status",
        example="draft"
    )

    # Year allocations
    years: List[AOPProjectYearRequest] = Field(
        default_factory=list,
        description="Year-wise budget allocations"
    )

    class Config:
        title = "Create AOP Project"
        description = "Contract for creating AOP project with year allocations"
        json_schema_extra = {
            "example": {
                "name": "IT Infrastructure Upgrade",
                "description": "Upgrade data center infrastructure",
                "department_id": "550e8400-e29b-41d4-a716-446655440000",
                "type": "GROWTH",
                "nature": "INFRASTRUCTURE",
                "priority": "p2",
                "years": [
                    {
                        "fiscal_year": 2025,
                        "currency": "USD",
                        "planned": 500000,
                        "approved": 450000
                    }
                ]
            }
        }


class UpdateAOPProjectRequest(BaseRequest):
    """Contract for updating an AOP project"""

    # All fields optional for partial updates
    name: Optional[str] = Field(
        None,
        min_length=3,
        max_length=255,
        description="Updated project name"
    )

    description: Optional[str] = Field(
        None,
        max_length=2000,
        description="Updated description"
    )

    department_id: Optional[UUID] = Field(
        None,
        description="Updated department ID"
    )

    type: Optional[str] = Field(
        None,
        description="Updated type"
    )

    nature: Optional[str] = Field(
        None,
        description="Updated nature"
    )

    priority: Optional[str] = Field(
        None,
        description="Updated priority"
    )

    category: Optional[str] = Field(
        None,
        description="Updated category"
    )

    io_wbs_issued: Optional[bool] = Field(
        None,
        description="Updated WBS status"
    )

    wbs_number: Optional[str] = Field(
        None,
        description="Updated WBS number"
    )

    covered_in_mytp: Optional[bool] = Field(
        None,
        description="Updated MYTP coverage"
    )

    status: Optional[str] = Field(
        None,
        description="Updated status"
    )

    # Year updates
    years: Optional[List[AOPProjectYearRequest]] = Field(
        None,
        description="Updated year allocations"
    )

    class Config:
        title = "Update AOP Project"
        description = "Contract for updating AOP projects"


class AOPProjectWithYearsCreate(BaseRequest):
    """Contract for creating AOP project with year allocations"""
    project: CreateAOPProjectRequest = Field(..., description="Project data")
    years: List[AOPProjectYearRequest] = Field(default_factory=list, description="Year allocations")


class AOPProjectWithYearsUpdate(BaseRequest):
    """Contract for updating AOP project with year allocations"""
    project: Optional[UpdateAOPProjectRequest] = Field(None, description="Project update data")
    years: Optional[List[AOPProjectYearRequest]] = Field(None, description="Year allocations")


class AOPUploadRequest(BaseRequest):
    """Contract for uploading AOP data from Excel/CSV"""

    fiscal_year: Optional[int] = Field(
        None,
        description="Fiscal year override"
    )

    validate_only: bool = Field(
        False,
        description="Only validate without saving"
    )

    version_note: Optional[str] = Field(
        None,
        max_length=500,
        description="Note for this version"
    )

    class Config:
        title = "AOP Upload Request"
        description = "Contract for Excel/CSV upload"


# ============================================================================
# Response Contracts
# ============================================================================

class AOPProjectYearResponse(BaseResponse):
    """Response contract for year allocation"""

    id: UUID
    project_id: UUID
    fiscal_year: int

    # Currency information
    currency: str = Field("USD", description="Currency code")
    exchange_rate: Decimal = Field(Decimal("1.0"), description="Exchange rate")

    # Amounts
    amount_in_currency: Optional[Decimal] = None
    amount_in_base: Optional[Decimal] = None
    planned: Decimal = Decimal("0")
    actuals_till_date: Decimal = Decimal("0")
    estimate: Decimal = Decimal("0")
    likely: Decimal = Decimal("0")
    approved: Decimal = Decimal("0")

    # Computed
    @property
    def variance(self) -> Decimal:
        """Calculate variance between planned and likely"""
        return self.likely - self.planned

    # Timestamps
    created_at: datetime
    updated_at: datetime

    class Config:
        title = "AOP Project Year Response"
        description = "Year allocation details"


class AOPProjectResponse(TimestampedContract):
    """Response contract for AOP project"""

    # Core fields
    id: UUID
    account_id: UUID
    dept_id: UUID

    # Project identification
    project_no: str
    name: str
    description: Optional[str] = None
    department_id: UUID
    department_name: Optional[str] = Field(None, description="Department name for display")

    # Classification
    type: str
    nature: str
    priority: str
    category: Optional[str] = None

    # WBS Information
    io_wbs_issued: bool = False
    wbs_number: Optional[str] = None
    covered_in_mytp: bool = False

    # Status and versioning
    status: str = "draft"

    # Year allocations
    years: List[AOPProjectYearResponse] = Field(
        default_factory=list,
        description="Year-wise allocations"
    )

    # Currency and unit information
    currency: str = Field(
        default="INR",
        description="Currency code (INR, USD, EUR, etc.)"
    )
    
    amount_unit: str = Field(
        default="actual",
        description="Unit of amounts (actual, thousands, lacs, millions, crores)"
    )
    
    # Computed totals - These are computed by the mapper/service
    # NOT computed in the contract itself - contracts should be simple DTOs
    total_budget: Optional[Decimal] = Field(
        None,
        description="Total budget (sum of all planned amounts) in specified unit"
    )
    
    total_planned: Optional[Decimal] = Field(
        None,
        description="Sum of all planned amounts in specified unit"
    )

    total_approved: Optional[Decimal] = Field(
        None,
        description="Sum of all approved amounts in specified unit"
    )

    total_actuals: Optional[Decimal] = Field(
        None,
        description="Sum of all actuals in specified unit"
    )

    balance: Optional[Decimal] = Field(
        None,
        description="Total planned minus actuals in specified unit"
    )
    
    # Display helpers for UI
    total_budget_display: Optional[str] = Field(
        None,
        description="Formatted total budget with currency and unit (e.g., 'INR 50.5 Lacs')"
    )
    
    total_actuals_display: Optional[str] = Field(
        None,
        description="Formatted total actuals with currency and unit"
    )

    # Timestamps
    deleted_at: Optional[datetime] = None

    class Config:
        title = "AOP Project Response"
        description = "Complete AOP project with year allocations"


class AOPProjectListResponse(BaseResponse):
    """Response contract for paginated AOP project list"""

    items: List[AOPProjectResponse] = Field(
        ...,
        description="List of AOP projects"
    )

    total: int = Field(
        ...,
        description="Total number of projects"
    )

    page: int = Field(
        ...,
        description="Current page"
    )

    page_size: int = Field(
        ...,
        description="Items per page"
    )

    total_pages: int = Field(
        ...,
        description="Total pages"
    )

    has_next: bool = Field(
        ...,
        description="Has next page"
    )

    has_prev: bool = Field(
        ...,
        description="Has previous page"
    )

    class Config:
        title = "AOP Project List"
        description = "Paginated list of AOP projects"


class AOPUploadResponse(BaseResponse):
    """Response contract for AOP upload"""

    success: bool
    version: int
    projects_created: int = 0
    projects_updated: int = 0
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    processing_time: float

    class Config:
        title = "AOP Upload Response"
        description = "Result of AOP data upload"


class AOPDashboardMetricsResponse(BaseResponse):
    """Response contract for AOP dashboard metrics"""

    # Currency
    base_currency: str = Field(
        ...,
        description="Base currency for all amounts"
    )

    # Overall metrics
    total_projects: int
    total_budget: Decimal = Field(
        ...,
        description="Total budget in base currency"
    )

    # Status breakdown
    projects_by_status: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by status"
    )

    # Type breakdown
    projects_by_type: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by type"
    )

    # Priority breakdown
    projects_by_priority: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by priority"
    )

    # Budget metrics
    total_approved_budget: Decimal = Decimal("0")
    total_pending_budget: Decimal = Decimal("0")

    # Year-wise breakdown
    budget_by_year: Dict[int, Decimal] = Field(
        default_factory=dict,
        description="Budget by fiscal year"
    )

    # Recent activity
    recently_updated: int = 0
    latest_version: int = 1

    # Computed metrics
    @property
    def approval_rate(self) -> float:
        """Percentage approved"""
        if self.total_projects == 0:
            return 0.0
        approved = self.projects_by_status.get('approved', 0)
        return (approved / self.total_projects) * 100

    @property
    def average_project_budget(self) -> Decimal:
        """Average budget per project"""
        if self.total_projects == 0:
            return Decimal("0")
        return self.total_budget / self.total_projects

    class Config:
        title = "AOP Dashboard Metrics"
        description = "Dashboard metrics for AOP projects"


class AOPUploadHistoryResponse(BaseResponse):
    """Response contract for a single upload history record"""
    
    id: str = Field(..., description="Upload history ID")
    fileName: str = Field(..., description="Uploaded file name")
    fiscalYear: str = Field(..., description="Fiscal year for the upload")
    uploadDate: str = Field(..., description="Upload date in ISO format")
    uploadedBy: str = Field(..., description="User ID who uploaded")
    size: str = Field(..., description="File size in human-readable format")
    status: str = Field(..., description="Upload status (active, processing, failed)")
    version: int = Field(default=1, description="Version number")
    versionNote: Optional[str] = Field(None, description="Version/processing notes")
    projectCount: int = Field(..., description="Total projects processed")
    projectsCreated: int = Field(..., description="Number of projects created")
    projectsUpdated: int = Field(..., description="Number of projects updated")
    projectsSkipped: int = Field(..., description="Number of projects skipped")
    totalRows: int = Field(..., description="Total rows processed")
    totalBudget: str = Field(default="0", description="Total budget amount")
    departments: List[str] = Field(default_factory=list, description="List of departments")
    errors: List[str] = Field(default_factory=list, description="Error messages if any")
    processingTime: int = Field(default=0, description="Processing time in milliseconds")
    uploadedAt: str = Field(..., description="Upload timestamp in ISO format")

    class Config:
        title = "AOP Upload History"
        description = "Upload history record for AOP data"


class AOPProjectMetadataResponse(BaseResponse):
    """Response contract for project metadata and filter options"""
    
    departments: List[str] = Field(..., description="List of unique department names")
    
    statuses: List[Dict[str, Any]] = Field(..., description="Status options with counts")
    types: List[Dict[str, Any]] = Field(..., description="Type options with counts")
    natures: List[Dict[str, Any]] = Field(..., description="Nature options with counts")
    priorities: List[Dict[str, Any]] = Field(..., description="Priority options with counts")
    
    budget_range: Dict[str, float] = Field(
        ..., 
        description="Min and max budget values"
    )
    
    fiscal_years: List[int] = Field(..., description="Available fiscal years")
    
    time_ranges: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Predefined time range filters"
    )
    
    summary: Dict[str, Any] = Field(
        ...,
        description="Summary statistics"
    )
    
    class Config:
        title = "AOP Project Metadata"
        description = "Metadata for filtering and displaying projects"


class AOPUploadHistoryListResponse(BaseResponse):
    """Response contract for upload history list endpoint"""
    
    success: bool = Field(default=True, description="Operation success status")
    history: List[AOPUploadHistoryResponse] = Field(..., description="List of upload history records")
    total: int = Field(..., description="Total number of records")
    limit: int = Field(..., description="Maximum records per page")
    offset: int = Field(..., description="Current offset")
    stats: Optional[Dict[str, Any]] = Field(None, description="Upload statistics")
    
    class Config:
        title = "AOP Upload History List"
        description = "Paginated list of upload history"
        json_schema_extra = {
            "example": {
                "success": True,
                "history": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "fileName": "AOP_2025.xlsx",
                        "fiscalYear": "2025",
                        "uploadDate": "2025-01-15T10:30:00Z",
                        "uploadedBy": "user123",
                        "size": "2.5 MB",
                        "status": "active",
                        "version": 1,
                        "projectCount": 50,
                        "projectsCreated": 45,
                        "projectsUpdated": 3,
                        "projectsSkipped": 2,
                        "totalRows": 50,
                        "errors": [],
                        "processingTime": 5000,
                        "uploadedAt": "2025-01-15T10:30:00Z"
                    }
                ],
                "total": 25,
                "limit": 10,
                "offset": 0,
                "stats": {
                    "total_uploads": 25,
                    "successful_uploads": 23,
                    "failed_uploads": 2
                }
            }
        }
