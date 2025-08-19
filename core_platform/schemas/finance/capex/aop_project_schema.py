"""
AOP Project Schemas

Pydantic models for AOP Project requests and responses.
"""

from typing import List, Optional
from decimal import Decimal
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict, computed_field, model_validator, field_validator

from core_platform.entities.finance import ProjectPriority


# ============================================================================
# Project Year Schemas
# ============================================================================

class AOPProjectYearCreate(BaseModel):
    """Create schema for project year allocation with multi-currency support"""
    
    fiscal_year: int = Field(..., ge=2020, le=2050, description="Fiscal year")
    
    # Multi-currency fields
    currency: Optional[str] = Field(default="USD", max_length=3, 
                                   description="Currency code (USD, INR, EUR, GBP, etc.)")
    exchange_rate: Optional[Decimal] = Field(default=Decimal("1.0"), gt=0, 
                                            description="Exchange rate to convert to base currency")
    amount_in_currency: Optional[Decimal] = Field(None, ge=0,
                                                 description="Raw amount in original currency (vendor/input amount)")
    amount_in_base: Optional[Decimal] = Field(None, ge=0,
                                             description="Converted amount in account base currency")
    
    # Financial planning fields (in base currency)
    planned: Decimal = Field(default=Decimal("0"), ge=0, description="Planned budget in base currency")
    actuals_till_date: Decimal = Field(default=Decimal("0"), ge=0, description="Actual spend to date in base currency")
    estimate: Decimal = Field(default=Decimal("0"), ge=0, description="Estimated remaining spend in base currency")
    likely: Decimal = Field(default=Decimal("0"), ge=0, description="Likely total spend in base currency")
    approved: Decimal = Field(default=Decimal("0"), ge=0, description="Approved amount in base currency")
    
    @model_validator(mode='after')
    def validate_currency_conversion(self):
        """Validate that currency conversion is properly set"""
        if self.amount_in_currency is not None:
            # Check if exchange rate is provided
            if not self.exchange_rate or self.exchange_rate <= 0:
                raise ValueError("Exchange rate is required and must be positive when amount_in_currency is provided")
            
            computed = self.amount_in_currency * self.exchange_rate
            # Auto-compute amount_in_base if not provided
            if self.amount_in_base is None:
                self.amount_in_base = computed
            # Validate if both are provided
            elif abs(computed - self.amount_in_base) > Decimal('0.01'):
                raise ValueError(
                    f"Currency conversion mismatch: "
                    f"{self.amount_in_currency} * {self.exchange_rate} = {computed}, "
                    f"but amount_in_base is {self.amount_in_base}"
                )
        return self
    
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)


class AOPProjectYearUpdate(BaseModel):
    """Update schema for project year allocation with multi-currency support"""
    
    fiscal_year: Optional[int] = Field(None, ge=2020, le=2050, description="Fiscal year")
    
    # Multi-currency fields (all optional for updates)
    currency: Optional[str] = Field(None, max_length=3, 
                                   description="Currency code (USD, INR, EUR, GBP, etc.)")
    exchange_rate: Optional[Decimal] = Field(None, gt=0, 
                                            description="Exchange rate to convert to base currency")
    amount_in_currency: Optional[Decimal] = Field(None, ge=0,
                                                 description="Raw amount in original currency (vendor/input amount)")
    amount_in_base: Optional[Decimal] = Field(None, ge=0,
                                             description="Converted amount in account base currency")
    
    # Financial planning fields (in base currency)
    planned: Optional[Decimal] = Field(None, ge=0, description="Planned budget in base currency")
    actuals_till_date: Optional[Decimal] = Field(None, ge=0, description="Actual spend to date in base currency")
    estimate: Optional[Decimal] = Field(None, ge=0, description="Estimated remaining spend in base currency")
    likely: Optional[Decimal] = Field(None, ge=0, description="Likely total spend in base currency")
    approved: Optional[Decimal] = Field(None, ge=0, description="Approved amount in base currency")
    
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)


class AOPProjectYearResponse(BaseModel):
    """Response schema for project year allocation with multi-currency support"""
    
    id: UUID
    project_id: UUID
    fiscal_year: int
    
    # Multi-currency fields - clearly documented for API consumers
    currency: str = Field(..., description="Original currency code (e.g., USD, INR, EUR)")
    exchange_rate: Decimal = Field(..., description="Exchange rate used for conversion to base currency")
    amount_in_currency: Optional[Decimal] = Field(None, description="Original amount in vendor/input currency")
    amount_in_base: Optional[Decimal] = Field(None, description="Converted amount in account base currency")
    
    # Financial planning fields (all in base currency for consistency)
    planned: Decimal = Field(..., description="Planned budget (in base currency)")
    actuals_till_date: Decimal = Field(..., description="Actual spend to date (in base currency)")
    estimate: Decimal = Field(..., description="Estimated remaining (in base currency)")
    likely: Decimal = Field(..., description="Likely total (in base currency)")
    approved: Decimal = Field(..., description="Approved amount (in base currency)")
    
    created_at: datetime
    updated_at: datetime
    
    @computed_field
    @property
    def balance(self) -> Decimal:
        """Calculate remaining balance: planned - actuals - estimate (in base currency)"""
        return self.planned - self.actuals_till_date - self.estimate
    
    @computed_field
    @property
    def computed_base_amount(self) -> Optional[Decimal]:
        """Compute base amount from currency amount and exchange rate for validation"""
        if self.amount_in_currency and self.exchange_rate:
            return self.amount_in_currency * self.exchange_rate
        return None
    
    @computed_field
    @property
    def currency_display(self) -> str:
        """Display string for currency amount"""
        if self.amount_in_currency:
            symbols = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£"}
            symbol = symbols.get(self.currency, self.currency)
            return f"{symbol}{self.amount_in_currency:,.2f}"
        return ""
    
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Project Schemas
# ============================================================================

class AOPProjectCreate(BaseModel):
    """Create schema for AOP Project"""
    
    workspace_id: UUID = Field(..., description="Workspace ID for organizational hierarchy")
    department: str = Field(..., max_length=100, description="Department name")
    project_no: str = Field(..., max_length=50, description="Unique project number")
    name: str = Field(..., max_length=255, description="Project name")
    description: Optional[str] = Field(None, description="Project description")
    type: str = Field(
        default="", 
        max_length=100,
        description="Project type (free text from Excel)"
    )
    nature: str = Field(
        default="", 
        max_length=100,
        description="Project nature (free text from Excel)"
    )
    priority: ProjectPriority = Field(default=ProjectPriority.MEDIUM, description="Project priority")
    category: Optional[str] = Field(None, max_length=100, description="Custom category")
    io_wbs_issued: bool = Field(default=False, description="Whether IO/WBS has been issued")
    wbs_number: Optional[str] = Field(None, max_length=100, description="WBS number if issued")
    covered_in_mytp: bool = Field(default=False, description="Covered in Multi-Year Technology Plan")
    status: str = Field(
        default="draft", 
        max_length=100,
        description="Project status (free text from Excel, defaults to 'draft' for new projects)"
    )
    fiscal_year: Optional[int] = Field(
        default=None,
        description="Fiscal year for the project (defaults to current year if not provided)"
    )
    
    @field_validator('priority', mode='before')
    @classmethod
    def normalize_priority(cls, v):
        """Normalize priority to lowercase to handle case differences"""
        if isinstance(v, str):
            return v.lower()
        return v
    
    model_config = ConfigDict(from_attributes=True)


class AOPProjectUpdate(BaseModel):
    """Update schema for AOP Project"""
    
    dept_id: Optional[UUID] = None
    project_no: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    type: Optional[str] = Field(None, max_length=100)
    nature: Optional[str] = Field(None, max_length=100)
    priority: Optional[ProjectPriority] = None
    category: Optional[str] = Field(None, max_length=100)
    io_wbs_issued: Optional[bool] = None
    wbs_number: Optional[str] = Field(None, max_length=100)
    covered_in_mytp: Optional[bool] = None
    status: Optional[str] = Field(None, max_length=100)
    
    model_config = ConfigDict(from_attributes=True)


class AOPProjectResponse(BaseModel):
    """Response schema for AOP Project with computed fields"""
    
    id: UUID
    account_id: UUID
    workspace_id: UUID  # Workspace for organizational hierarchy
    department: str  # Department name as text
    project_no: str
    name: str
    description: Optional[str]
    type: str
    nature: str
    priority: ProjectPriority
    category: Optional[str]
    io_wbs_issued: bool
    wbs_number: Optional[str]
    covered_in_mytp: bool
    status: str
    created_at: datetime
    updated_at: datetime
    
    # Nested year allocations
    years: List[AOPProjectYearResponse] = Field(default_factory=list)
    
    @field_validator('priority', mode='before')
    @classmethod
    def normalize_priority(cls, v):
        """Normalize priority to lowercase to handle case differences"""
        if isinstance(v, str):
            return v.lower()
        return v
    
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