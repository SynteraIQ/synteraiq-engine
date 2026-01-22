"""
Permission Contracts - API request/response models

Defines Pydantic models for permission-related API operations.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field, validator


class CreatePermissionRequest(BaseModel):
    """Request model for creating a permission."""
    key: str = Field(..., min_length=1, max_length=100, description="Permission key")
    name: str = Field(..., min_length=1, max_length=100, description="Permission name")
    description: Optional[str] = Field(None, max_length=500, description="Permission description")
    category: str = Field(..., max_length=50, description="Permission category")
    level: str = Field(..., max_length=50, description="Permission level")
    
    @validator('key')
    def validate_key(cls, v) -> Any:
        """Ensure key is lowercase and uses dots as separators"""
        if not v.replace('.', '').replace('_', '').isalnum():
            raise ValueError("Permission key must contain only letters, numbers, dots, and underscores")
        return v.lower()


class UpdatePermissionRequest(BaseModel):
    """Request model for updating a permission."""
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="Permission name")
    description: Optional[str] = Field(None, max_length=500, description="Permission description")
    category: Optional[str] = Field(None, max_length=50, description="Permission category")
    level: Optional[str] = Field(None, max_length=50, description="Permission level")
    is_active: Optional[bool] = Field(None, description="Active status")


class CheckPermissionRequest(BaseModel):
    """Request model for checking a permission."""
    user_id: Optional[UUID] = Field(None, description="User ID to check (defaults to current user)")
    permission_key: str = Field(..., description="Permission key to check")
    resource_type: Optional[str] = Field(None, description="Resource type for context")
    resource_id: Optional[UUID] = Field(None, description="Resource ID for context")


class CheckPermissionsBatchRequest(BaseModel):
    """Request model for checking multiple permissions."""
    user_id: Optional[UUID] = Field(None, description="User ID to check (defaults to current user)")
    permission_keys: List[str] = Field(..., min_items=1, description="List of permission keys to check")
    resource_type: Optional[str] = Field(None, description="Resource type for context")
    resource_id: Optional[UUID] = Field(None, description="Resource ID for context")