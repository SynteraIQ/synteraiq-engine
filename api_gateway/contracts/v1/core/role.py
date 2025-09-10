"""
Role Management Contract Models

Clean contracts for role and permission management.
"""

from typing import Any, List, Optional
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field


# ==================== Request Models ====================

class CreateRoleRequest(BaseModel):
    """Request model for creating a new role"""
    
    name: str = Field(
        ...,
        min_length=2,
        max_length=50,
        description="Role name",
        example="Finance Manager"
    )
    
    description: Optional[str] = Field(
        None,
        max_length=200,
        description="Role description",
        example="Manages financial operations and approvals"
    )
    
    permissions: List[str] = Field(
        default_factory=list,
        description="List of permission keys",
        example=["proposal.create", "proposal.approve", "proposal.view"]
    )


class UpdateRoleRequest(BaseModel):
    """Request model for updating a role"""
    
    name: Optional[str] = Field(
        None,
        min_length=2,
        max_length=50,
        description="New role name"
    )
    
    description: Optional[str] = Field(
        None,
        max_length=200,
        description="New role description"
    )
    
    permissions: Optional[List[str]] = Field(
        None,
        description="Updated list of permission keys"
    )
    
    is_active: Optional[bool] = Field(
        None,
        description="Whether the role is active"
    )


class AssignRoleRequest(BaseModel):
    """Request model for assigning a role to a user"""
    
    user_id: UUID = Field(
        ...,
        description="User ID to assign role to"
    )
    
    role_id: UUID = Field(
        ...,
        description="Role ID to assign"
    )
    
    scope: str = Field(
        "account",
        description="Scope of the role assignment",
        example="account"
    )
    
    workspace_id: Optional[UUID] = Field(
        None,
        description="Workspace ID for workspace-scoped assignments"
    )
    
    model_config = {
        "json_encoders": {
            UUID: str
        }
    }


class PermissionCheckRequest(BaseModel):
    """Request model for checking permissions"""
    
    permission_key: str = Field(
        ...,
        description="Permission key to check",
        example="proposal.approve"
    )
    
    user_id: Optional[UUID] = Field(
        None,
        description="User ID to check (defaults to current user)"
    )
    
    resource_type: Optional[str] = Field(
        None,
        description="Type of resource being accessed",
        example="proposal"
    )
    
    resource_id: Optional[UUID] = Field(
        None,
        description="ID of the specific resource"
    )


# ==================== Response Models ====================

class RoleResponse(BaseModel):
    """Response model for a role"""
    
    id: UUID
    name: str
    description: Optional[str]
    permissions: List[str]
    is_system_role: bool
    is_active: bool
    account_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class RoleListResponse(BaseModel):
    """Response model for listing roles"""
    
    items: List[RoleResponse]
    total: int
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class UserRoleResponse(BaseModel):
    """Response model for a user-role assignment"""
    
    user_id: UUID
    role_id: UUID
    role_name: str
    scope: str
    workspace_id: Optional[UUID]
    assigned_by: Optional[UUID]
    assigned_at: datetime
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class PermissionCheckResponse(BaseModel):
    """Response model for permission check"""
    
    has_permission: bool = Field(
        ...,
        description="Whether the user has the requested permission"
    )
    
    permission_key: str = Field(
        ...,
        description="The permission key that was checked"
    )
    
    user_id: UUID = Field(
        ...,
        description="The user ID that was checked"
    )
    
    roles: List[str] = Field(
        default_factory=list,
        description="List of role names the user has"
    )
    
    message: str = Field(
        ...,
        description="Detailed message about the permission check"
    )


class RoleAssignmentResponse(BaseModel):
    """Response model for role assignment operations"""
    
    success: bool
    message: str
    user_id: UUID
    role_id: UUID
    role_name: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Role assigned successfully",
                "user_id": "550e8400-e29b-41d4-a716-446655440000",
                "role_id": "660e8400-e29b-41d4-a716-446655440001",
                "role_name": "Finance Manager"
            }
        }


class RolePermissionsResponse(BaseModel):
    """Response model for user's all permissions"""
    
    user_id: UUID
    roles: List[RoleResponse]
    all_permissions: List[str]
    effective_permissions: List[str]  # After deduplication
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }