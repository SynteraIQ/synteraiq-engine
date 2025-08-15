# api_gateway/contracts/base.py
"""
Base contract class for all API contracts
"""

from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class BaseContract(BaseModel):
    """Base class for all contracts with common configuration"""

    class Config:
        # Allow population by field name
        allow_population_by_field_name = True
        # Use enum values
        use_enum_values = True
        # Validate on assignment
        validate_assignment = True
        # Extra fields forbidden by default
        extra = "forbid"
        # JSON encoders
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

class TimestampedContract(BaseContract):
    """Base contract with timestamp fields"""
    created_at: datetime = Field(default_factory=datetime.now, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")

class VersionedContract(BaseContract):
    """Base contract with versioning"""
    version: str = Field(default="1.0", description="Contract version")


class UserContext(BaseContract):
    """
    User context enriched by backend service layer.
    This is NOT sent by frontend, but constructed by the backend.
    Used across all authenticated endpoints.
    """
    user_id: str = Field(
        ...,
        description="Unique user identifier",
        example="550e8400-e29b-41d4-a716-446655440000"
    )

    email: str = Field(
        ...,
        description="User email address",
        example="john.doe@example.com"
    )

    account_id: str = Field(
        ...,
        description="Account/tenant ID (customer/company)",
        example="gmr-aviation"
    )

    workspace_id: str = Field(
        ...,
        description="Current workspace ID",
        example="finance-dept"
    )

    role_id: Optional[str] = Field(
        None,
        description="User's role ID",
        example="finance-manager"
    )

    class Config:
        title = "User Context"
        description = "Essential user context for multi-tenant operations"
