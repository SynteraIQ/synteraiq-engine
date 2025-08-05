"""
Account Schemas

Pydantic models for Account API requests and responses.
"""

from datetime import datetime
from typing import Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from core_platform.entities.core import Account, AccountStatus, AccountType


class NotificationSettingsSchema(BaseModel):
    """Notification settings schema."""

    email_enabled: bool = True
    webhook_url: Optional[str] = None
    webhook_events: list[str] = Field(default_factory=list)
    
    @classmethod
    def from_entity(cls, entity) -> "NotificationSettingsSchema":
        """Create from entity."""
        return cls(
            email_enabled=entity.email_enabled,
            webhook_url=entity.webhook_url,
            webhook_events=entity.webhook_events or [],
        )


class IntegrationSettingsSchema(BaseModel):
    """Integration settings schema."""

    allowed_domains: list[str] = Field(default_factory=list)
    api_rate_limit: int = 1000
    webhook_timeout: int = 30
    
    @classmethod
    def from_entity(cls, entity) -> "IntegrationSettingsSchema":
        """Create from entity."""
        return cls(
            allowed_domains=entity.allowed_domains or [],
            api_rate_limit=entity.api_rate_limit,
            webhook_timeout=entity.webhook_timeout,
        )


class BillingSettingsSchema(BaseModel):
    """Billing settings schema."""

    billing_email: Optional[str] = None
    invoice_prefix: Optional[str] = None
    tax_id: Optional[str] = None
    
    @classmethod
    def from_entity(cls, entity) -> "BillingSettingsSchema":
        """Create from entity."""
        return cls(
            billing_email=entity.billing_email,
            invoice_prefix=entity.invoice_prefix,
            tax_id=entity.tax_id,
        )


class FeatureFlagsSchema(BaseModel):
    """Feature flags schema."""

    beta_features: bool = False
    advanced_analytics: bool = True
    custom_workflows: bool = True
    
    @classmethod
    def from_entity(cls, entity) -> "FeatureFlagsSchema":
        """Create from entity."""
        return cls(
            beta_features=entity.beta_features,
            advanced_analytics=entity.advanced_analytics,
            custom_workflows=entity.custom_workflows,
        )


class ComplianceSettingsSchema(BaseModel):
    """Compliance settings schema."""

    data_retention_days: int = 365
    audit_log_enabled: bool = True
    encryption_at_rest: bool = True
    
    @classmethod
    def from_entity(cls, entity) -> "ComplianceSettingsSchema":
        """Create from entity."""
        return cls(
            data_retention_days=entity.data_retention_days,
            audit_log_enabled=entity.audit_log_enabled,
            encryption_at_rest=entity.encryption_at_rest,
        )


class AccountCreateRequest(BaseModel):
    """Request model for creating an account."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern="^[a-z0-9-]+$")
    display_name: str = Field(..., min_length=1, max_length=255)
    account_type: AccountType = AccountType.BUSINESS
    description: Optional[str] = None
    meta_data: Dict[str, str] = Field(default_factory=dict)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        """Ensure slug is lowercase and valid."""
        return v.lower()


class AccountUpdateRequest(BaseModel):
    """Request model for updating an account."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    display_name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    meta_data: Optional[Dict[str, str]] = None
    status: Optional[AccountStatus] = None


class AccountResponse(BaseModel):
    """Response model for account data."""

    id: UUID
    name: str
    slug: str
    display_name: str
    account_type: AccountType
    status: AccountStatus
    description: Optional[str]
    meta_data: Dict[str, str]
    
    # Configuration objects
    notification_settings: Optional[NotificationSettingsSchema] = None
    integration_settings: Optional[IntegrationSettingsSchema] = None
    billing_settings: Optional[BillingSettingsSchema] = None
    feature_flags: Optional[FeatureFlagsSchema] = None
    compliance_settings: Optional[ComplianceSettingsSchema] = None
    
    # Timestamps
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, account: Account) -> "AccountResponse":
        """Create response from Account entity."""
        return cls(
            id=account.id,
            name=account.name,
            slug=account.slug,
            display_name=account.display_name,
            account_type=account.account_type,
            status=account.status,
            description=account.description,
            meta_data=account.meta_data or {},
            notification_settings=(
                NotificationSettingsSchema.from_entity(account.notification_settings)
                if account.notification_settings
                else None
            ),
            integration_settings=(
                IntegrationSettingsSchema.from_entity(account.integration_settings)
                if account.integration_settings
                else None
            ),
            billing_settings=(
                BillingSettingsSchema.from_entity(account.billing_settings)
                if account.billing_settings
                else None
            ),
            feature_flags=(
                FeatureFlagsSchema.from_entity(account.feature_flags)
                if account.feature_flags
                else None
            ),
            compliance_settings=(
                ComplianceSettingsSchema.from_entity(account.compliance_settings)
                if account.compliance_settings
                else None
            ),
            created_at=account.created_at,
            updated_at=account.updated_at,
        )