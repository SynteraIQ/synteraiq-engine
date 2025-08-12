"""
AOP Upload and Dashboard Schemas

Schemas for file upload, dashboard metrics, and comprehensive responses.
"""

from typing import List, Optional, Dict, Any
from decimal import Decimal
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict, field_validator
from fastapi import UploadFile

from core_platform.entities.finance import ProjectPriority


# ============================================================================
# Upload Schemas
# ============================================================================

class AOPUploadRequest(BaseModel):
    """
    Request schema for uploading AOP project data via Excel/CSV.
    
    Attributes:
        file: Excel or CSV file containing project data
        version_note: Optional note describing the upload/changes
    """
    file: UploadFile = Field(
        ...,
        description="Excel (.xlsx, .xls) or CSV file containing AOP project data"
    )
    version_note: Optional[str] = Field(
        None,
        max_length=500,
        description="Optional note describing this version/upload"
    )


class AOPUploadResponse(BaseModel):
    """
    Response after processing an AOP upload.
    
    Attributes:
        success: Whether upload was successful
        version: Version number assigned to this upload
        projects_created: Number of new projects created
        projects_updated: Number of existing projects updated
        errors: List of any errors encountered
        warnings: List of any warnings
    """
    success: bool
    version: int
    projects_created: int = 0
    projects_updated: int = 0
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    processing_time: float = Field(..., description="Time taken to process in seconds")


# ============================================================================
# Comprehensive Response Schemas
# ============================================================================

class AOPProjectYearResponse(BaseModel):
    """
    Response schema for year allocation with all fields.
    Amount values can be in original currency or base currency.
    """
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    project_id: UUID
    fiscal_year: int
    currency: str = Field("USD", description="Original currency code")
    exchange_rate: Decimal = Field(
        Decimal("1.0"),
        description="Exchange rate to base currency"
    )
    
    # Budget amounts
    amount_in_currency: Optional[Decimal] = Field(
        None,
        description="Amount in original currency"
    )
    amount_in_base: Optional[Decimal] = Field(
        None,
        description="Amount converted to account's base currency"
    )
    planned: Decimal = Decimal("0")
    actuals_till_date: Decimal = Decimal("0")
    estimate: Decimal = Decimal("0")
    likely: Decimal = Decimal("0")
    approved: Decimal = Decimal("0")
    
    # Computed field for variance
    @property
    def variance(self) -> Decimal:
        """Calculate variance between planned and likely."""
        return self.likely - self.planned
    
    # Timestamps
    created_at: datetime
    updated_at: datetime


class AOPProjectDetailResponse(BaseModel):
    """
    Comprehensive response schema for AOP Project with nested year breakdowns.
    
    Includes all project fields plus computed aggregations and nested years.
    Computed totals use amount_in_base for multi-currency consistency.
    """
    model_config = ConfigDict(from_attributes=True)
    
    # Core fields
    id: UUID
    account_id: UUID
    dept_id: UUID
    
    # Project identification
    project_no: str
    name: str
    description: Optional[str] = None
    
    # Classification
    type: str
    nature: str
    priority: ProjectPriority
    category: Optional[str] = None
    
    # Add validator for priority enum
    _normalize_priority = field_validator('priority', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    
    # WBS Information
    io_wbs_issued: bool = False
    wbs_number: Optional[str] = None
    
    # Planning
    covered_in_mytp: bool = False
    
    # Status and versioning
    status: str = "draft"
    version: int = 1
    
    # Timestamps
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None
    
    # Nested year allocations
    years: List[AOPProjectYearResponse] = Field(
        default_factory=list,
        description="Year-wise budget allocations"
    )
    
    # Computed aggregations
    @property
    def total_planned(self) -> Decimal:
        """Sum of all planned amounts across years in base currency."""
        # Use amount_in_base if available, otherwise planned
        return sum(
            year.amount_in_base if year.amount_in_base else year.planned 
            for year in self.years
        )
    
    @property
    def total_approved(self) -> Decimal:
        """Sum of all approved amounts across years."""
        return sum(year.approved for year in self.years)
    
    @property
    def total_likely(self) -> Decimal:
        """Sum of all likely amounts across years."""
        return sum(year.likely for year in self.years)
    
    @property
    def total_actuals(self) -> Decimal:
        """Sum of all actuals till date across years."""
        return sum(year.actuals_till_date for year in self.years)
    
    @property
    def balance(self) -> Decimal:
        """Total planned minus total actuals in base currency."""
        return self.total_planned - self.total_actuals
    
    @property
    def fy25_actual_likely(self) -> Optional[Decimal]:
        """FY25 specific actual/likely amount."""
        fy25 = next((y for y in self.years if y.fiscal_year == 2025), None)
        if fy25:
            return fy25.likely if fy25.likely > 0 else fy25.actuals_till_date
        return None
    
    @property
    def total_current_plan(self) -> Decimal:
        """
        Current planning total in base currency.
        Uses approved if available, otherwise likely.
        All calculations use base currency for consistency.
        """
        if self.total_approved > 0:
            return self.total_approved
        return self.total_likely


# ============================================================================
# Dashboard Metrics Schemas
# ============================================================================

class DepartmentMetrics(BaseModel):
    """
    Metrics for a single department/workspace.
    All monetary values are in account's base currency.
    """
    dept_id: UUID
    dept_name: str
    project_count: int
    total_budget: Decimal  # In base currency
    
    # Breakdown by status
    draft_count: int = 0
    submitted_count: int = 0
    approved_count: int = 0
    
    # Budget breakdown (all in base currency)
    approved_budget: Decimal = Decimal("0")
    pending_budget: Decimal = Decimal("0")


class AOPDashboardMetrics(BaseModel):
    """
    Dashboard metrics for AOP projects.
    
    Provides high-level statistics and breakdowns for visualization.
    All monetary values are computed in account's base currency for consistency.
    """
    # Currency information
    base_currency: str = Field(
        "USD",
        description="Account's base currency - all values are in this currency"
    )
    currency_note: str = Field(
        "All monetary values are in USD",
        description="Note explaining the currency used for all amounts"
    )
    
    # Overall metrics (in base currency)
    total_projects: int = Field(..., description="Total number of projects")
    total_budget: Decimal = Field(
        ..., 
        description="Total planned budget across all projects in base currency"
    )
    
    # Status breakdown
    projects_by_status: Dict[str, int] = Field(
        default_factory=dict,
        description="Count of projects by status"
    )
    
    # Type breakdown
    projects_by_type: Dict[str, int] = Field(
        default_factory=dict,
        description="Count of projects by type"
    )
    
    # Priority breakdown
    projects_by_priority: Dict[str, int] = Field(
        default_factory=dict,
        description="Count of projects by priority"
    )
    
    # Department metrics
    by_department: List[DepartmentMetrics] = Field(
        default_factory=list,
        description="Metrics broken down by department"
    )
    
    # Budget metrics (in base currency)
    total_approved_budget: Decimal = Field(
        Decimal("0"),
        description="Total approved budget in base currency"
    )
    total_pending_budget: Decimal = Field(
        Decimal("0"),
        description="Total budget pending approval in base currency"
    )
    
    # Year-wise breakdown (in base currency)
    budget_by_year: Dict[int, Decimal] = Field(
        default_factory=dict,
        description="Total budget broken down by fiscal year in base currency"
    )
    
    # Currency breakdown (optional grouping)
    budget_by_currency: Dict[str, Dict[str, Any]] = Field(
        default_factory=dict,
        description="Budget breakdown by original currency with base equivalents"
    )
    
    # Recent activity
    recently_updated: int = Field(
        0,
        description="Projects updated in last 7 days"
    )
    
    # Version info
    latest_version: int = Field(
        1,
        description="Latest upload version number"
    )
    
    # Calculated metrics
    @property
    def approval_rate(self) -> float:
        """Percentage of projects approved."""
        if self.total_projects == 0:
            return 0.0
        approved = self.projects_by_status.get('approved', 0)
        return (approved / self.total_projects) * 100
    
    @property
    def average_project_budget(self) -> Decimal:
        """Average budget per project in base currency."""
        if self.total_projects == 0:
            return Decimal("0")
        return self.total_budget / self.total_projects
    
    @property
    def has_multi_currency(self) -> bool:
        """Check if projects use multiple currencies."""
        return len(self.budget_by_currency) > 1


# ============================================================================
# Bulk Upload Processing Schemas
# ============================================================================

class AOPProjectImportRow(BaseModel):
    """
    Schema for a single row in the import file.
    
    Maps to columns in Excel/CSV file.
    """
    project_no: str
    name: str
    description: Optional[str] = None
    dept_code: Optional[str] = None  # Will map to dept_id
    type: str  # Will convert to ProjectType enum
    nature: str  # Will convert to ProjectNature enum
    priority: str  # Will convert to ProjectPriority enum
    category: Optional[str] = None
    
    # Add validator for priority enum
    _normalize_priority = field_validator('priority', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    wbs_number: Optional[str] = None
    io_wbs_issued: Optional[bool] = False
    covered_in_mytp: Optional[bool] = False
    
    # Year allocations (can have multiple year columns)
    fy_2025_planned: Optional[Decimal] = None
    fy_2025_approved: Optional[Decimal] = None
    fy_2026_planned: Optional[Decimal] = None
    fy_2026_approved: Optional[Decimal] = None
    fy_2027_planned: Optional[Decimal] = None
    fy_2027_approved: Optional[Decimal] = None
    
    def extract_years(self) -> List[Dict[str, Any]]:
        """
        Extract year allocations from fiscal year columns.
        
        Returns:
            List of year allocation dictionaries
        """
        years = []
        
        # Check each potential fiscal year
        for year in [2025, 2026, 2027]:
            planned_key = f"fy_{year}_planned"
            approved_key = f"fy_{year}_approved"
            
            planned = getattr(self, planned_key, None)
            approved = getattr(self, approved_key, None)
            
            if planned is not None or approved is not None:
                years.append({
                    "fiscal_year": year,
                    "planned": planned or Decimal("0"),
                    "approved": approved or Decimal("0"),
                    "currency": "USD",
                    "exchange_rate": Decimal("1.0")
                })
        
        return years


class AOPBulkImportRequest(BaseModel):
    """
    Request for bulk import of projects from structured data.
    """
    projects: List[AOPProjectImportRow]
    version_note: Optional[str] = None
    auto_approve: bool = Field(
        False,
        description="Automatically approve all imported projects"
    )
    update_existing: bool = Field(
        True,
        description="Update existing projects with same project_no"
    )


class AOPBulkImportResponse(BaseModel):
    """
    Response after bulk import processing.
    """
    success: bool
    total_processed: int
    created: List[str] = Field(
        default_factory=list,
        description="Project numbers of created projects"
    )
    updated: List[str] = Field(
        default_factory=list,
        description="Project numbers of updated projects"
    )
    failed: List[Dict[str, str]] = Field(
        default_factory=list,
        description="List of failed imports with reasons"
    )
    version: int
    processing_time: float