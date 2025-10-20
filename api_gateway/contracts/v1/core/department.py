"""
Department Contracts - API request/response models

Defines Pydantic models for department-related API operations.
"""

from typing import Any, Optional, List
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class DepartmentCreateRequest(BaseModel):
    """Request model for creating a department"""
    code: str = Field(..., min_length=1, max_length=50, description="Unique department code within account")
    name: str = Field(..., min_length=1, max_length=255, description="Department name")
    description: Optional[str] = Field(None, description="Department description")
    parent_id: Optional[UUID] = Field(None, description="Parent department ID for hierarchical structure")
    workspace_id: Optional[UUID] = Field(None, description="Workspace/Organization ID for data isolation")
    manager_id: Optional[UUID] = Field(None, description="Department manager user ID")
    cost_center: Optional[str] = Field(None, max_length=50, description="Cost center code for financial tracking")
    annual_budget: Optional[str] = Field(None, max_length=50, description="Annual budget allocation")
    currency: str = Field("USD", max_length=3, description="Default currency for department")
    email: Optional[str] = Field(None, max_length=255, description="Department contact email")
    phone: Optional[str] = Field(None, max_length=50, description="Department contact phone")
    location: Optional[str] = Field(None, max_length=255, description="Physical location of department")

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        """Validate email format if provided."""
        if v:
            import re
            email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            if not re.match(email_regex, v):
                raise ValueError('Invalid email format')
            return v.lower()
        return v

    @field_validator('code')
    @classmethod
    def validate_code(cls, v: str) -> str:
        """Validate department code format."""
        if not v or not v.strip():
            raise ValueError('Department code cannot be empty')
        # Remove extra whitespace
        v = v.strip()
        # Check for valid characters (alphanumeric, hyphens, underscores)
        import re
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('Department code can only contain letters, numbers, hyphens, and underscores')
        return v


class DepartmentUpdateRequest(BaseModel):
    """Request model for updating a department"""
    code: Optional[str] = Field(None, min_length=1, max_length=50, description="Department code")
    name: Optional[str] = Field(None, min_length=1, max_length=255, description="Department name")
    description: Optional[str] = Field(None, description="Department description")
    parent_id: Optional[UUID] = Field(None, description="Parent department ID")
    workspace_id: Optional[UUID] = Field(None, description="Workspace/Organization ID for data isolation")
    manager_id: Optional[UUID] = Field(None, description="Department manager user ID")
    cost_center: Optional[str] = Field(None, max_length=50, description="Cost center code")
    annual_budget: Optional[str] = Field(None, max_length=50, description="Annual budget allocation")
    currency: Optional[str] = Field(None, max_length=3, description="Default currency")
    email: Optional[str] = Field(None, max_length=255, description="Department contact email")
    phone: Optional[str] = Field(None, max_length=50, description="Department contact phone")
    location: Optional[str] = Field(None, max_length=255, description="Physical location")
    is_active: Optional[bool] = Field(None, description="Whether department is active")

    @field_validator('email')
    @classmethod
    def validate_email_update(cls, v: Optional[str]) -> Optional[str]:
        """Validate email format if provided."""
        if v:
            import re
            email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            if not re.match(email_regex, v):
                raise ValueError('Invalid email format')
            return v.lower()
        return v

    @field_validator('code')
    @classmethod
    def validate_code_update(cls, v: Optional[str]) -> Optional[str]:
        """Validate department code format if provided."""
        if v is not None:
            if not v or not v.strip():
                raise ValueError('Department code cannot be empty')
            v = v.strip()
            import re
            if not re.match(r'^[a-zA-Z0-9_-]+$', v):
                raise ValueError('Department code can only contain letters, numbers, hyphens, and underscores')
        return v


class DepartmentFilters(BaseModel):
    """Request model for filtering departments"""
    page: int = Field(1, ge=1, description="Page number (1-based)")
    page_size: int = Field(20, ge=1, le=100, description="Items per page")
    search: Optional[str] = Field(None, description="Search term for name, code, or description")
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    parent_id: Optional[UUID] = Field(None, description="Filter by parent department")
    manager_id: Optional[UUID] = Field(None, description="Filter by manager")


class DepartmentResponse(BaseModel):
    """Response model for department data"""
    id: UUID = Field(..., description="Department ID")
    account_id: UUID = Field(..., description="Account ID")
    code: str = Field(..., description="Department code")
    name: str = Field(..., description="Department name")
    description: Optional[str] = Field(None, description="Department description")
    parent_id: Optional[UUID] = Field(None, description="Parent department ID")
    workspace_id: Optional[UUID] = Field(None, description="Workspace/Organization ID")
    manager_id: Optional[UUID] = Field(None, description="Department manager user ID")
    cost_center: Optional[str] = Field(None, description="Cost center code")
    annual_budget: Optional[str] = Field(None, description="Annual budget allocation")
    currency: str = Field(..., description="Default currency")
    is_active: bool = Field(..., description="Whether department is active")
    email: Optional[str] = Field(None, description="Department contact email")
    phone: Optional[str] = Field(None, description="Department contact phone")
    location: Optional[str] = Field(None, description="Physical location")
    created_at: str = Field(..., description="Creation timestamp")
    updated_at: str = Field(..., description="Last update timestamp")
    created_by: Optional[UUID] = Field(None, description="User who created the department")
    updated_by: Optional[UUID] = Field(None, description="User who last updated the department")

    # Computed fields
    full_path: Optional[str] = Field(None, description="Full hierarchical path")
    level: Optional[int] = Field(None, description="Hierarchical level (0 for root)")
    parent_name: Optional[str] = Field(None, description="Parent department name")
    workspace_name: Optional[str] = Field(None, description="Workspace/Organization name")
    manager_name: Optional[str] = Field(None, description="Manager full name")
    children_count: Optional[int] = Field(None, description="Number of child departments")


class DepartmentListResponse(BaseModel):
    """Response model for department list with pagination"""
    items: List[DepartmentResponse] = Field(..., description="List of departments")
    pagination: dict = Field(..., description="Pagination metadata")

    class Config:
        schema_extra = {
            "example": {
                "items": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "account_id": "123e4567-e89b-12d3-a456-426614174001",
                        "code": "ENG",
                        "name": "Engineering",
                        "description": "Engineering department",
                        "parent_id": None,
                        "manager_id": "123e4567-e89b-12d3-a456-426614174002",
                        "cost_center": "CC-ENG-001",
                        "annual_budget": "1000000",
                        "currency": "USD",
                        "is_active": True,
                        "email": "engineering@company.com",
                        "phone": "+1-555-0123",
                        "location": "Building A, Floor 3",
                        "created_at": "2024-01-15T10:30:00Z",
                        "updated_at": "2024-01-15T10:30:00Z",
                        "created_by": "123e4567-e89b-12d3-a456-426614174003",
                        "updated_by": None,
                        "full_path": "Engineering",
                        "level": 0,
                        "parent_name": None,
                        "manager_name": "John Smith",
                        "children_count": 3
                    }
                ],
                "pagination": {
                    "page": 1,
                    "page_size": 20,
                    "total_count": 1,
                    "total_pages": 1,
                    "has_next": False,
                    "has_prev": False
                }
            }
        }


class DepartmentHierarchyResponse(BaseModel):
    """Response model for department hierarchy"""
    departments: List[DepartmentResponse] = Field(..., description="Hierarchically ordered departments")

    class Config:
        schema_extra = {
            "example": {
                "departments": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "code": "CORP",
                        "name": "Corporate",
                        "level": 0,
                        "parent_id": None,
                        "children_count": 2
                    },
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174001",
                        "code": "ENG",
                        "name": "Engineering",
                        "level": 1,
                        "parent_id": "123e4567-e89b-12d3-a456-426614174000",
                        "children_count": 1
                    }
                ]
            }
        }
