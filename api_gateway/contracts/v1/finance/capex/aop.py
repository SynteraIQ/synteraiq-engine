# api_gateway/contracts/finance/capex/aop.py
"""
AOP (Annual Operating Plan) Contracts

API contracts for AOP project management with year allocations.
"""

from pydantic import Field, field_validator, model_validator
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse, TimestampedContract, ComprehensiveEntityResponse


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

    location: Optional[str] = Field(
        None,
        max_length=200,
        description="Project location / site",
    )

    project_cost: Optional[Decimal] = Field(
        None,
        description="Reference project cost from planning (optional)",
    )

    currency: Optional[str] = Field(
        None,
        max_length=3,
        description="ISO 4217 currency code",
    )

    budget_type: Literal["budgeted", "unbudgeted"] = Field(
        "budgeted",
        description="Budgeted or Unbudgeted project",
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

    budget_type: Optional[Literal["budgeted", "unbudgeted"]] = Field(
        None,
        description="Updated budget type (Budgeted or Unbudgeted)"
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

    location: Optional[str] = Field(
        None,
        max_length=200,
        description="Project location / site",
    )

    project_cost: Optional[Decimal] = Field(
        None,
        description="Reference project cost from planning (optional)",
    )

    currency: Optional[str] = Field(
        None,
        max_length=3,
        description="ISO 4217 currency code",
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

    # Amounts (raw values)
    amount_in_currency: Optional[Decimal] = None
    amount_in_base: Optional[Decimal] = None
    planned: Decimal = Decimal("0")
    actuals_till_date: Decimal = Decimal("0")
    estimate: Decimal = Decimal("0")
    likely: Decimal = Decimal("0")
    approved: Decimal = Decimal("0")

    # Budget breakdown fields (raw values)
    reserved: Optional[Decimal] = Field(Decimal("0"), description="Budget reserved by draft proposals")
    allocated: Optional[Decimal] = Field(Decimal("0"), description="Budget allocated to approved proposals")
    available_budget: Optional[Decimal] = Field(Decimal("0"), description="Available budget for new proposals")

    # Display fields for amounts
    planned_display: Optional[str] = Field(None, description="Formatted planned amount")
    actuals_till_date_display: Optional[str] = Field(None, description="Formatted actuals amount")
    estimate_display: Optional[str] = Field(None, description="Formatted estimate amount")
    likely_display: Optional[str] = Field(None, description="Formatted likely amount")
    approved_display: Optional[str] = Field(None, description="Formatted approved amount")

    # Display fields for budget breakdown
    reserved_display: Optional[str] = Field(None, description="Formatted reserved amount")
    allocated_display: Optional[str] = Field(None, description="Formatted allocated amount")
    available_budget_display: Optional[str] = Field(None, description="Formatted available budget")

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


class AOPProjectResponse(BaseResponse):
    """
    📊 Streamlined response contract for AOP project.

    Focused on UI needs with proper display fields and no redundancy.
    """

    # Core identification
    id: str = Field(..., description="Project UUID")
    project_no: str = Field(..., description="Project number/code")

    # Project information
    name: str = Field(..., description="Project name")
    description: Optional[str] = Field(None, description="Project description")

    # Department information
    department_id: Optional[str] = Field(None, description="Department UUID")
    department_name: str = Field(..., description="Department name")
    department_code: Optional[str] = Field(None, description="Department code")

    # Classification
    type: str = Field(..., description="Project type (GROWTH, MAINTENANCE, etc.)")
    nature: str = Field(..., description="Project nature (INFRASTRUCTURE, SOFTWARE, etc.)")
    priority: str = Field(..., description="Priority (p1, p2, p3, p4)")
    category: Optional[str] = Field(None, description="Project category")
    location: Optional[str] = Field(None, description="Project location/site")
    budget_type: str = Field("budgeted", description="Budgeted or Unbudgeted")

    # Project cost (from Excel, optional reference only)
    project_cost: Optional[float] = Field(None, description="Original project cost from Excel (optional, for reference only). Total budget is calculated from sum of planned amounts.")
    project_cost_display: Optional[str] = Field(None, description="Formatted project cost in Lakhs/Crores (e.g., '50.5 L' or '1.25 Cr')")

    # Fiscal Year
    fiscal_year: Optional[int] = Field(None, description="Fiscal year for the project")

    # Status information with UI helpers
    status: str = Field("draft", description="Project status")
    status_semantic: str = Field("info", description="UI semantic (success/warning/error/info/processing)")
    status_label: str = Field("Draft", description="Display-friendly status label")

    # Budget information (raw values for calculations)
    total_budget: float = Field(0.0, description="Total budget amount")
    total_budget_display: Optional[str] = Field(None, description="Formatted: ₹1,234,567.89")
    total_planned: float = Field(0.0, description="Total planned amount")
    total_approved: float = Field(0.0, description="Total approved amount (historical years only)")
    total_likely: float = Field(0.0, description="Total likely amount (sum of FY likely values for board approval)")
    total_actuals: float = Field(0.0, description="Total actual spent")
    balance: float = Field(0.0, description="Remaining budget (planned - actuals)")

    # Display-formatted budget fields for UI
    budget_display: str = Field("₹0", description="Formatted total budget")
    planned_display: str = Field("₹0", description="Formatted planned amount")
    approved_display: str = Field("₹0", description="Formatted approved amount")
    total_likely_display: str = Field("₹0", description="Formatted total likely amount")
    actuals_display: str = Field("₹0", description="Formatted actuals")
    balance_display: str = Field("₹0", description="Formatted balance")

    # Budget breakdown fields (raw values)
    total_allocated: Optional[float] = Field(0.0, description="Budget allocated to approved proposals")
    total_reserved: Optional[float] = Field(0.0, description="Budget reserved by draft proposals")
    total_available: Optional[float] = Field(0.0, description="Available budget for new proposals")

    # Display-formatted budget breakdown fields
    total_planned_display: Optional[str] = Field("₹0", description="Formatted total planned amount")
    total_approved_display: Optional[str] = Field("₹0", description="Formatted total approved amount")
    total_allocated_display: Optional[str] = Field("₹0", description="Formatted allocated amount")
    total_reserved_display: Optional[str] = Field("₹0", description="Formatted reserved amount")
    total_available_display: Optional[str] = Field("₹0", description="Formatted available amount")
    total_actuals_display: Optional[str] = Field("₹0", description="Formatted actuals amount")

    # Progress information
    progress_percentage: float = Field(0.0, description="Progress percentage (0-100)")
    utilization_percentage: float = Field(0.0, description="Budget utilization percentage")

    # WBS Information
    io_wbs_issued: bool = Field(False, description="Whether IO/WBS has been issued")
    wbs_number: Optional[str] = Field(None, description="WBS number if issued")
    covered_in_mytp: bool = Field(False, description="Whether covered in MYTP")

    # Year allocations (simplified)
    fiscal_years: List[str] = Field(default_factory=list, description="List of fiscal years with allocations")
    current_year_budget: Optional[float] = Field(None, description="Current fiscal year budget")
    current_year_display: Optional[str] = Field(None, description="Formatted current year budget")

    # Timestamps (display only)
    created_at_display: str = Field(..., description="Formatted creation date")
    updated_at_display: str = Field(..., description="Formatted last update date")
    created_at_relative: str = Field(..., description="Relative time since creation")

    # Optional detailed year allocations (only when needed)
    years: Optional[List[AOPProjectYearResponse]] = Field(
        None,
        description="Detailed year-wise allocations (optional)"
    )

    # Year-specific budget fields (populated when fiscal_year filter is applied)
    # These show budget from the matched AOPProjectYear, not project totals
    fiscal_year_filter: Optional[int] = Field(None, description="The fiscal year filter that was applied")
    fiscal_year_planned: Optional[float] = Field(None, description="Planned budget for the filtered fiscal year")
    fiscal_year_available: Optional[float] = Field(None, description="Available budget for the filtered fiscal year (planned - allocated - reserved)")
    fiscal_year_allocated: Optional[float] = Field(None, description="Budget allocated to approved proposals for the filtered fiscal year")
    fiscal_year_reserved: Optional[float] = Field(None, description="Budget reserved by draft proposals for the filtered fiscal year")
    fiscal_year_planned_display: Optional[str] = Field(None, description="Formatted planned budget for the filtered fiscal year")
    fiscal_year_available_display: Optional[str] = Field(None, description="Formatted available budget for the filtered fiscal year")

    class Config:
        title = "AOP Project Response"
        description = "Streamlined AOP project response with UI-focused fields"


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
    """
    📋 Response contract for AOP upload history - streamlined and focused.

    Only includes essential fields for upload history display.
    Avoids redundancy and provides clear, useful information.
    """

    # Core identification
    id: str = Field(..., description="Upload history ID")

    # File information
    filename: str = Field(..., description="Original uploaded filename")
    file_size: int = Field(0, description="File size in bytes")
    file_size_display: str = Field("0 B", description="Human-readable file size")

    # Upload metadata
    fiscal_year: str = Field(..., description="Fiscal year")
    fiscal_year_display: str = Field(..., description="Formatted fiscal year (e.g., 'FY 2024-25')")

    # Processing statistics
    projects_created: int = Field(0, description="Number of new projects created")
    projects_updated: int = Field(0, description="Number of existing projects updated")
    projects_skipped: int = Field(0, description="Number of projects skipped")
    project_count: int = Field(0, description="Total projects in file")

    # Status information
    status: str = Field(..., description="Upload status")
    status_semantic: str = Field("info", description="Semantic UI status (success/warning/error/info)")
    success_rate: float = Field(0.0, description="Success percentage (0-100)")
    success_rate_display: str = Field("0%", description="Formatted success rate")


    # Budget summary (optional - only if relevant)
    total_budget: Optional[float] = Field(None, description="Total budget if calculated")
    total_budget_display: Optional[str] = Field(None, description="Formatted total budget")

    # Error information
    error_count: int = Field(0, description="Number of errors encountered")
    error_details: List[str] = Field(default_factory=list, description="Detailed error messages")

    # Timing information
    processing_time: int = Field(0, description="Processing time in milliseconds")
    processing_time_display: str = Field("0ms", description="Human-readable processing time")

    # Timestamps
    uploaded_at: datetime = Field(..., description="Upload timestamp")
    uploaded_at_display: str = Field(..., description="Formatted upload date/time")
    uploaded_at_relative: str = Field(..., description="Relative time (e.g., '2 hours ago')")

    # User information (names only, no IDs)
    uploaded_by_name: str = Field("Unknown User", description="Name of user who uploaded")

    # Processing notes and summary
    processing_notes: Optional[str] = Field(None, description="Technical processing notes")
    summary: str = Field("Upload processed", description="User-friendly summary of results")

    class Config:
        title = "AOP Upload History"
        description = "Streamlined upload history record with essential fields only"


class AOPProjectMetadataResponse(BaseResponse):
    """Response contract for project metadata and filter options"""

    departments: List[Dict[str, Any]] = Field(..., description="List of departments with code, name, and label")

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
