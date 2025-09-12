"""
Budget API Contracts

Pydantic models for budget-related API requests and responses.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field, validator, constr, confloat
from enum import Enum


class BudgetType(str, Enum):
    """Budget type enumeration."""
    CAPEX = "capex"
    OPEX = "opex"
    ALL = "all"


class FiscalYearFormat(str, Enum):
    """Fiscal year format enumeration."""
    INDIA = "india"  # April-March (e.g., 2024-2025)
    US = "us"  # January-December (e.g., 2024)
    UK = "uk"  # April-March
    CUSTOM = "custom"


class BudgetStatus(str, Enum):
    """Budget status enumeration."""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    ACTIVE = "active"
    FROZEN = "frozen"
    CLOSED = "closed"


class CreateBudgetAllocationRequest(BaseModel):
    """Request model for creating budget allocation."""
    
    fiscal_year: constr(pattern=r'^\d{4}-\d{4}$') = Field(
        ...,
        description="Fiscal year in format YYYY-YYYY (e.g., 2024-2025)"
    )
    department_id: Optional[UUID] = Field(
        None,
        description="Department ID for department-specific allocation"
    )
    category: Optional[constr(max_length=100)] = Field(
        None,
        description="Budget category (e.g., IT, Marketing, Operations)"
    )
    total_budget: confloat(ge=0) = Field(
        ...,
        description="Total budget amount allocated"
    )
    currency: constr(min_length=3, max_length=3) = Field(
        "INR",
        description="Currency code (ISO 4217)"
    )
    notes: Optional[constr(max_length=1000)] = Field(
        None,
        description="Additional notes or comments"
    )
    
    @validator('fiscal_year')
    def validate_fiscal_year(cls, v):
        """Validate fiscal year format and range."""
        if v:
            years = v.split('-')
            if len(years) != 2:
                raise ValueError("Fiscal year must be in format YYYY-YYYY")
            
            start_year = int(years[0])
            end_year = int(years[1])
            
            if end_year != start_year + 1:
                raise ValueError("End year must be exactly one year after start year")
            
            current_year = datetime.now().year
            if start_year < current_year - 5 or start_year > current_year + 2:
                raise ValueError("Fiscal year must be within reasonable range")
        
        return v
    
    @validator('currency')
    def validate_currency(cls, v):
        """Validate currency code."""
        valid_currencies = ['INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD']
        if v and v not in valid_currencies:
            raise ValueError(f"Currency must be one of {valid_currencies}")
        return v


class UpdateBudgetAllocationRequest(BaseModel):
    """Request model for updating budget allocation."""
    
    total_budget: Optional[confloat(ge=0)] = Field(
        None,
        description="Updated total budget amount"
    )
    allocated_amount: Optional[confloat(ge=0)] = Field(
        None,
        description="Amount already allocated"
    )
    committed_amount: Optional[confloat(ge=0)] = Field(
        None,
        description="Amount committed but not spent"
    )
    spent_amount: Optional[confloat(ge=0)] = Field(
        None,
        description="Amount actually spent"
    )
    is_active: Optional[bool] = Field(
        None,
        description="Whether allocation is active"
    )
    is_locked: Optional[bool] = Field(
        None,
        description="Whether allocation is locked for editing"
    )
    lock_reason: Optional[constr(max_length=500)] = Field(
        None,
        description="Reason for locking the allocation"
    )
    notes: Optional[constr(max_length=1000)] = Field(
        None,
        description="Additional notes or comments"
    )
    
    @validator('allocated_amount')
    def validate_allocated(cls, v, values):
        """Validate allocated amount against total budget."""
        if v is not None and 'total_budget' in values:
            total = values.get('total_budget')
            if total and v > total:
                raise ValueError("Allocated amount cannot exceed total budget")
        return v
    
    @validator('committed_amount')
    def validate_committed(cls, v, values):
        """Validate committed amount against allocated."""
        if v is not None and 'allocated_amount' in values:
            allocated = values.get('allocated_amount')
            if allocated and v > allocated:
                raise ValueError("Committed amount cannot exceed allocated amount")
        return v
    
    @validator('spent_amount')
    def validate_spent(cls, v, values):
        """Validate spent amount against committed."""
        if v is not None and 'committed_amount' in values:
            committed = values.get('committed_amount')
            if committed and v > committed:
                raise ValueError("Spent amount cannot exceed committed amount")
        return v


class BudgetAllocationResponse(BaseModel):
    """Response model for budget allocation."""
    
    id: UUID
    fiscal_year: str
    department_id: Optional[UUID]
    department_name: Optional[str]
    category: Optional[str]
    total_budget: float
    allocated_amount: float
    committed_amount: float
    spent_amount: float
    available_amount: float
    utilization_percentage: float
    currency: str
    is_active: bool
    is_locked: bool
    lock_reason: Optional[str]
    notes: Optional[str]
    workspace_id: UUID
    account_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]
    
    class Config:
        orm_mode = True


class BudgetOverviewResponse(BaseModel):
    """Response model for budget overview."""
    
    fiscal_year: str
    currency: str
    total_budget: float
    allocated_budget: float
    committed_budget: float
    spent_budget: float
    available_budget: float
    utilization_rate: float
    spend_rate: float
    departments: List[Dict[str, Any]]
    categories: List[Dict[str, Any]]
    status: str
    alerts: List[Dict[str, Any]]
    metadata: Dict[str, Any]
    
    class Config:
        schema_extra = {
            "example": {
                "fiscal_year": "2024-2025",
                "currency": "INR",
                "total_budget": 50000000.00,
                "allocated_budget": 40000000.00,
                "committed_budget": 35000000.00,
                "spent_budget": 25000000.00,
                "available_budget": 10000000.00,
                "utilization_rate": 70.0,
                "spend_rate": 50.0,
                "departments": [],
                "categories": [],
                "status": "healthy",
                "alerts": [],
                "metadata": {}
            }
        }


class BudgetInsightsResponse(BaseModel):
    """Response model for budget insights."""
    
    fiscal_year: str
    summary: Dict[str, float]
    metrics: Dict[str, float]
    status: Dict[str, str]
    recommendations: List[str]
    trends: Optional[List[Dict[str, Any]]]
    departments: Optional[List[Dict[str, Any]]]
    alerts: Optional[List[Dict[str, Any]]]
    
    class Config:
        schema_extra = {
            "example": {
                "fiscal_year": "2024-2025",
                "summary": {
                    "total_budget": 50000000.00,
                    "allocated": 40000000.00,
                    "committed": 35000000.00,
                    "spent": 25000000.00,
                    "available": 10000000.00
                },
                "metrics": {
                    "utilization_rate": 70.0,
                    "spend_rate": 50.0,
                    "commitment_coverage": 87.5
                },
                "status": {
                    "level": "normal",
                    "message": "Budget on track"
                },
                "recommendations": [
                    "Review pending proposals",
                    "Monitor department spending"
                ],
                "trends": [],
                "departments": [],
                "alerts": []
            }
        }


class BudgetValidationError(BaseModel):
    """Model for budget validation errors."""
    
    field: str
    message: str
    code: str
    suggestion: Optional[str]
    
    class Config:
        schema_extra = {
            "example": {
                "field": "fiscal_year",
                "message": "Invalid fiscal year format",
                "code": "INVALID_FORMAT",
                "suggestion": "Use format YYYY-YYYY (e.g., 2024-2025)"
            }
        }