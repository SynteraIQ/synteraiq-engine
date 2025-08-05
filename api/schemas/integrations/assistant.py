from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, validator


# Base schemas
class AssistantBase(BaseModel):
    name: str
    domain: str
    description: Optional[str] = None
    slug: str
    config_path: Optional[str] = None
    is_active: bool = True

    @validator("slug")
    def validate_slug(cls, v):
        if not v.replace("-", "").replace("_", "").isalnum():
            raise ValueError(
                "Slug must contain only alphanumeric characters, hyphens, and underscores"
            )
        return v.lower()

    @validator("domain")
    def validate_domain(cls, v):
        valid_domains = [
            "capex",
            "hr",
            "tax",
            "finance",
            "legal",
            "operations",
            "sales",
            "marketing",
        ]
        if v.lower() not in valid_domains:
            raise ValueError(f'Domain must be one of: {", ".join(valid_domains)}')
        return v.lower()


# Create schemas
class AssistantCreate(AssistantBase):
    account_id: UUID
    organization_id: UUID


# Update schemas
class AssistantUpdate(BaseModel):
    name: Optional[str] = None
    domain: Optional[str] = None
    description: Optional[str] = None
    slug: Optional[str] = None
    config_path: Optional[str] = None
    is_active: Optional[bool] = None

    @validator("slug")
    def validate_slug(cls, v):
        if v and not v.replace("-", "").replace("_", "").isalnum():
            raise ValueError(
                "Slug must contain only alphanumeric characters, hyphens, and underscores"
            )
        return v.lower() if v else v

    @validator("domain")
    def validate_domain(cls, v):
        if v:
            valid_domains = [
                "capex",
                "hr",
                "tax",
                "finance",
                "legal",
                "operations",
                "sales",
                "marketing",
            ]
            if v.lower() not in valid_domains:
                raise ValueError(f'Domain must be one of: {", ".join(valid_domains)}')
            return v.lower()
        return v


# Response schemas
class AssistantResponse(AssistantBase):
    id: UUID
    account_id: UUID
    organization_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# Detailed response schemas with relationships
class AssistantWithConfig(AssistantResponse):
    # Add related data here if needed
    # config: Optional[Dict[str, Any]] = None
    pass
