"""
Role Management Contract Models

Clean contracts for role creation, update, and management.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field, field_validator
from datetime import datetime


# ==================== Request Models ====================

class CreateRoleRequest(BaseModel):
    """Request model for creating a new role"""
    
    name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Role display name",
        example="Finance Manager"
    )
    
    slug: str = Field(
        ...,
        min_length=2,
        max_length=50,
        pattern="^[a-z0-9_-]+$",
        description="Unique role identifier (lowercase, no spaces)",
        example="finance_manager"
    )
    
    description: Optional[str] = Field(
        None,
        max_length=500,
        description="Role description and purpose",
        example="Manages financial operations and approvals"
    )
    
    permissions: Optional[List[str]] = Field(
        default_factory=list,
        description="List of permission codes to assign to this role",
        example=["capex.create", "capex.read", "capex.approve"]
    )
    
    @field_validator('slug')
    @classmethod
    def validate_slug(cls, v: str) -> str:
        """Ensure slug is lowercase and valid format"""
        if not v.replace('-', '').replace('_', '').isalnum():
            raise ValueError("Slug must contain only letters, numbers, hyphens and underscores")
        return v.lower()


class UpdateRoleRequest(BaseModel):
    """Request model for updating an existing role"""
    
    name: Optional[str] = Field(
        None,
        min_length=2,
        max_length=100,
        description="Updated role display name"
    )
    
    description: Optional[str] = Field(
        None,
        max_length=500,
        description="Updated role description"
    )
    
    is_active: Optional[bool] = Field(
        None,
        description="Enable or disable the role"
    )


class AssignPermissionsRequest(BaseModel):
    """Request model for assigning permissions to a role"""
    
    permission_codes: List[str] = Field(
        ...,
        min_items=1,
        description="List of permission codes to assign",
        example=["capex.create", "capex.read", "capex.approve"]
    )
    
    replace_existing: bool = Field(
        False,
        description="If true, replace all existing permissions. If false, add to existing."
    )


class RemovePermissionsRequest(BaseModel):
    """Request model for removing permissions from a role"""
    
    permission_codes: List[str] = Field(
        ...,
        min_items=1,
        description="List of permission codes to remove",
        example=["capex.delete"]
    )


# ==================== Response Models ====================

class RoleResponse(BaseModel):
    """Response model for a single role"""
    
    id: UUID = Field(..., description="Role ID")
    name: str = Field(..., description="Role display name")
    slug: str = Field(..., description="Role unique identifier")
    description: Optional[str] = Field(None, description="Role description")
    account_id: UUID = Field(..., description="Account this role belongs to")
    is_active: bool = Field(True, description="Whether role is active")
    is_system: bool = Field(False, description="Whether this is a system role")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    
    # Statistics
    user_count: Optional[int] = Field(0, description="Number of users with this role")
    permission_count: Optional[int] = Field(0, description="Number of permissions assigned")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "name": "Finance Manager",
                "slug": "finance_manager",
                "description": "Manages financial operations and approvals",
                "account_id": "550e8400-e29b-41d4-a716-446655440001",
                "is_active": True,
                "is_system": False,
                "created_at": "2024-01-01T00:00:00Z",
                "updated_at": "2024-01-01T00:00:00Z",
                "user_count": 5,
                "permission_count": 12
            }
        }


class RoleWithPermissionsResponse(RoleResponse):
    """Response model for a role with its permissions"""
    
    permissions: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of permissions assigned to this role",
        example=[
            {"code": "capex.create", "description": "Create CapEx proposals"},
            {"code": "capex.read", "description": "View CapEx proposals"},
            {"code": "capex.approve", "description": "Approve CapEx proposals"}
        ]
    )


class RoleListResponse(BaseModel):
    """Response model for listing roles"""
    
    success: bool = Field(True, description="Operation success status")
    total: int = Field(..., description="Total number of roles")
    roles: List[RoleResponse] = Field(..., description="List of roles")
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "total": 3,
                "roles": [
                    {
                        "id": "550e8400-e29b-41d4-a716-446655440000",
                        "name": "Account Admin",
                        "slug": "account_admin",
                        "description": "Full account administration",
                        "user_count": 2,
                        "permission_count": 32
                    },
                    {
                        "id": "550e8400-e29b-41d4-a716-446655440001",
                        "name": "Finance Manager",
                        "slug": "finance_manager",
                        "description": "Financial operations management",
                        "user_count": 5,
                        "permission_count": 12
                    }
                ]
            }
        }


class CreateRoleResponse(BaseModel):
    """Response model for role creation"""
    
    success: bool = Field(True, description="Operation success status")
    message: str = Field(..., description="Success message")
    role: RoleResponse = Field(..., description="Created role details")
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Role 'Finance Manager' created successfully",
                "role": {
                    "id": "550e8400-e29b-41d4-a716-446655440000",
                    "name": "Finance Manager",
                    "slug": "finance_manager",
                    "description": "Manages financial operations",
                    "account_id": "550e8400-e29b-41d4-a716-446655440001",
                    "is_active": True,
                    "user_count": 0,
                    "permission_count": 3
                }
            }
        }


class PermissionAssignmentResponse(BaseModel):
    """Response model for permission assignment"""
    
    success: bool = Field(True, description="Operation success status")
    message: str = Field(..., description="Success message")
    role_id: UUID = Field(..., description="Role ID")
    permissions_added: List[str] = Field(
        default_factory=list,
        description="Permissions successfully added"
    )
    permissions_failed: List[str] = Field(
        default_factory=list,
        description="Permissions that failed to add"
    )
    total_permissions: int = Field(
        ...,
        description="Total permissions now assigned to role"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "3 permissions assigned to role",
                "role_id": "550e8400-e29b-41d4-a716-446655440000",
                "permissions_added": ["capex.create", "capex.read", "capex.approve"],
                "permissions_failed": [],
                "total_permissions": 12
            }
        }