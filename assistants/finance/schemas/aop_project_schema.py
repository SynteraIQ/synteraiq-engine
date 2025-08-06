"""
AOP Project Schemas

Pydantic models for AOP Project requests and responses.
"""

from typing import List, Optional
from decimal import Decimal
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict, computed_field

from core_platform.entities.finance import (
    ProjectType, ProjectNature, ProjectPriority, ProjectStatus
)


# ============================================================================
# Project Year Schemas
# ============================================================================

class AOPProjectYearCreate(BaseModel):
    """Create schema for project year allocation"""
    
    fiscal_year: int = Field(..., ge=2020, le=2050, description="Fiscal year")
    currency: str = Field(default="USD", max_length=3, description="Currency code")
    exchange_rate: Decimal = Field(default=Decimal("1.0"), gt=0, description="Exchange rate to base currency")
    amount_in_currency: Optional[Decimal] = Field(None, description="Amount in original currency")
    amount_in_base: Optional[Decimal] = Field(None, description="Amount in base currency (USD)")
    planned: Decimal = Field(default=Decimal("0"), ge=0, description="Planned budget")
    actuals_till_date: Decimal = Field(default=Decimal("0"), ge=0, description="Actual spend to date")
    estimate: Decimal = Field(default=Decimal("0"), ge=0, description="Estimated remaining spend")
    likely: Decimal = Field(default=Decimal("0"), ge=0, description="Likely total spend")
    approved: Decimal = Field(default=Decimal("0"), ge=0, description="Approved amount")
    
    model_config = ConfigDict(from_attributes=True)


class AOPProjectYearUpdate(BaseModel):
    """Update schema for project year allocation"""
    
    fiscal_year: Optional[int] = Field(None, ge=2020, le=2050)
    currency: Optional[str] = Field(None, max_length=3)
    exchange_rate: Optional[Decimal] = Field(None, gt=0)
    amount_in_currency: Optional[Decimal] = None
    amount_in_base: Optional[Decimal] = None
    planned: Optional[Decimal] = Field(None, ge=0)
    actuals_till_date: Optional[Decimal] = Field(None, ge=0)
    estimate: Optional[Decimal] = Field(None, ge=0)
    likely: Optional[Decimal] = Field(None, ge=0)
    approved: Optional[Decimal] = Field(None, ge=0)
    
    model_config = ConfigDict(from_attributes=True)


class AOPProjectYearResponse(BaseModel):
    """Response schema for project year allocation"""
    
    id: UUID
    project_id: UUID
    fiscal_year: int
    currency: str
    exchange_rate: Decimal
    amount_in_currency: Optional[Decimal]
    amount_in_base: Optional[Decimal]
    planned: Decimal
    actuals_till_date: Decimal
    estimate: Decimal
    likely: Decimal
    approved: Decimal
    created_at: datetime
    updated_at: datetime
    
    @computed_field
    @property
    def balance(self) -> Decimal:
        """Calculate remaining balance: planned - actuals - estimate"""
        return self.planned - self.actuals_till_date - self.estimate
    
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Project Schemas
# ============================================================================

class AOPProjectCreate(BaseModel):
    """Create schema for AOP Project"""
    
    dept_id: UUID = Field(..., description="Department/Workspace ID")
    project_no: str = Field(..., max_length=50, description="Unique project number")
    name: str = Field(..., max_length=255, description="Project name")
    description: Optional[str] = Field(None, description="Project description")
    type: ProjectType = Field(default=ProjectType.GROWTH, description="Project type")
    nature: ProjectNature = Field(default=ProjectNature.NEW, description="Project nature")
    priority: ProjectPriority = Field(default=ProjectPriority.MEDIUM, description="Project priority")
    category: Optional[str] = Field(None, max_length=100, description="Custom category")
    io_wbs_issued: bool = Field(default=False, description="Whether IO/WBS has been issued")
    wbs_number: Optional[str] = Field(None, max_length=100, description="WBS number if issued")
    covered_in_mytp: bool = Field(default=False, description="Covered in Multi-Year Technology Plan")
    status: ProjectStatus = Field(default=ProjectStatus.DRAFT, description="Project status")
    
    model_config = ConfigDict(from_attributes=True)


class AOPProjectUpdate(BaseModel):
    """Update schema for AOP Project"""
    
    dept_id: Optional[UUID] = None
    project_no: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    type: Optional[ProjectType] = None
    nature: Optional[ProjectNature] = None
    priority: Optional[ProjectPriority] = None
    category: Optional[str] = Field(None, max_length=100)
    io_wbs_issued: Optional[bool] = None
    wbs_number: Optional[str] = Field(None, max_length=100)
    covered_in_mytp: Optional[bool] = None
    status: Optional[ProjectStatus] = None
    
    model_config = ConfigDict(from_attributes=True)


class AOPProjectResponse(BaseModel):
    """Response schema for AOP Project with computed fields"""
    
    id: UUID
    account_id: UUID
    dept_id: UUID
    project_no: str
    name: str
    description: Optional[str]
    type: ProjectType
    nature: ProjectNature
    priority: ProjectPriority
    category: Optional[str]
    io_wbs_issued: bool
    wbs_number: Optional[str]
    covered_in_mytp: bool
    status: ProjectStatus
    version: int  # Version tracking for uploads
    created_at: datetime
    updated_at: datetime
    
    # Nested year allocations
    years: List[AOPProjectYearResponse] = Field(default_factory=list)
    
    @computed_field
    @property
    def total_current_plan(self) -> Decimal:
        """Sum of planned values for FY26-FY30"""
        return sum(
            year.planned 
            for year in self.years 
            if 2026 <= year.fiscal_year <= 2030
        )
    
    @computed_field
    @property
    def fy25_actual_likely(self) -> Decimal:
        """Actuals + estimate for FY25"""
        fy25 = next((year for year in self.years if year.fiscal_year == 2025), None)
        if fy25:
            return fy25.actuals_till_date + fy25.estimate
        return Decimal("0")
    
    @computed_field
    @property
    def total_planned(self) -> Decimal:
        """Total planned across all years"""
        return sum(year.planned for year in self.years)
    
    @computed_field
    @property
    def total_actuals(self) -> Decimal:
        """Total actuals across all years"""
        return sum(year.actuals_till_date for year in self.years)
    
    @computed_field
    @property
    def total_balance(self) -> Decimal:
        """Total balance across all years"""
        return sum(year.balance for year in self.years)
    
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Combined Request Schemas
# ============================================================================

class AOPProjectWithYearsCreate(BaseModel):
    """Create project with year allocations"""
    
    project: AOPProjectCreate
    years: List[AOPProjectYearCreate] = Field(default_factory=list)
    
    model_config = ConfigDict(from_attributes=True)


class AOPProjectWithYearsUpdate(BaseModel):
    """Update project with year allocations"""
    
    project: Optional[AOPProjectUpdate] = None
    years: Optional[List[AOPProjectYearUpdate]] = None
    
    model_config = ConfigDict(from_attributes=True)