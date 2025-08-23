# account.py
import re
from sqlalchemy import (
    Column, String, Integer, Index, CheckConstraint, text
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship, validates
from sqlalchemy.sql import func
from .base import BaseEntity
from .mixins import SoftDeleteMixin
from .audit_mixins import AuditMixin
from core_platform.entities.enums import AccountType, AccountStatus, Currency, validate_enum

_RESERVED_SLUGS = {"www", "admin", "api", "app", "static"}

class Account(BaseEntity, SoftDeleteMixin, AuditMixin):
    """
    Multi-tenant Account (tenant/org). Owns billing/SSO later; parent of Workspaces.
    Includes soft delete support for safe removal and restoration.
    Full audit trail for compliance tracking.
    
    Production Features:
    - Case-insensitive unique slug with functional index
    - Comprehensive audit trail on critical fields
    - Soft delete with restoration capability
    - Check constraints for data integrity
    - Optimized indexes for common queries
    - JSONB fields for flexible configuration
    """
    
    # Specify which fields to audit (critical fields only for performance)
    __audit_fields__ = ['name', 'slug', 'status', 'type', 'subscription_tier', 'max_users', 'max_workspaces']
    __tablename__ = "accounts"

    # ---------- Identity ----------
    name         = Column(String(255), nullable=False, index=True)      # Legal/system name
    slug         = Column(String(100), nullable=False, index=True)       # Unique case-insensitive (see functional index)
    display_name = Column(String(255), nullable=False)
    description  = Column(String(500))

    type   = Column(String(50),  nullable=False, default=AccountType.BUSINESS.value, server_default=text("'BUSINESS'"))
    status = Column(String(50),  nullable=False, default=AccountStatus.ACTIVE.value, server_default=text("'ACTIVE'"))

    # ---------- (Optional) Enterprise metadata ----------
    tax_id            = Column(String(50), unique=True)                 # GST/EIN/VAT
    industry          = Column(String(50))
    company_size      = Column(String(20))                              # small|medium|large|enterprise
    regulatory_region = Column(String(50))                              # EU|APAC|Americas, etc.

    # ---------- Contact ----------
    primary_email = Column(String(255), index=True)
    primary_phone = Column(String(50))

    # ---------- Regional settings ----------
    country  = Column(String(3),  nullable=False, server_default=text("'IND'"))   # ISO 3166-1 alpha-3
    currency = Column(String(10), nullable=False, server_default=text("'INR'"))   # ISO 4217
    timezone = Column(String(50), nullable=False, server_default=text("'Asia/Kolkata'"))
    language = Column(String(10), nullable=False, server_default=text("'en-IN'"))

    # ---------- Subscription & limits ----------
    subscription_tier = Column(String(50), nullable=False, server_default=text("'trial'"))
    max_workspaces    = Column(Integer,      nullable=False, server_default=text("10"))
    max_users         = Column(Integer,      nullable=False, server_default=text("50"))

    # ---------- Flexible settings ----------
    ui_labels = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    settings  = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    meta_data = Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    # ---------- Indexes & checks ----------
    __table_args__ = (
        # Unique constraints
        Index("ux_accounts_lower_slug", func.lower(slug), unique=True),
        
        # Performance indexes
        Index("ix_accounts_status", "status"),
        Index("ix_accounts_type", "type"),
        Index("ix_accounts_status_type", "status", "type"),
        Index("ix_accounts_subscription_tier", "subscription_tier"),
        Index("ix_accounts_created_at", "created_at"),
        
        # Partial indexes for common queries
        Index("ix_accounts_active", "status", "created_at",
              postgresql_where=text("status = 'ACTIVE'")),
        Index("ix_accounts_trial", "subscription_tier", "created_at",
              postgresql_where=text("subscription_tier = 'trial'")),
        
        # Check constraints
        CheckConstraint("max_workspaces >= 0", name="ck_accounts_max_workspaces_nonneg"),
        CheckConstraint("max_users >= 0", name="ck_accounts_max_users_nonneg"),
        CheckConstraint("length(slug) >= 3", name="ck_accounts_slug_min_length"),
        CheckConstraint("length(name) >= 2", name="ck_accounts_name_min_length"),
        
        # Table comment
        {'comment': 'Multi-tenant accounts representing customer organizations'},
    )

    # ---------- Relationships ----------
    workspaces  = relationship("Workspace", back_populates="account", cascade="all, delete-orphan")
    memberships = relationship("AccountMembership", back_populates="account", cascade="all, delete-orphan")
    # (Users relate via AccountMembership; do NOT cascade users from Account.)

    # ---------- Validators ----------
    @validates("type")
    def _v_type(self, _, value): return validate_enum(AccountType, value)

    @validates("status")
    def _v_status(self, _, value): return validate_enum(AccountStatus, value)

    @validates("currency")
    def _v_currency(self, _, value): return validate_enum(Currency, value)

    @validates("slug")
    def _v_slug(self, _, value: str):
        if not value:
            raise ValueError("slug is required")
        v = re.sub(r"[^A-Za-z0-9-]+", "-", value.strip()).strip("-").lower()
        if not v:
            raise ValueError("slug cannot be empty after normalization")
        if v in _RESERVED_SLUGS:
            raise ValueError(f"slug '{v}' is reserved")
        return v

    def __repr__(self):
        return f"<Account id={self.id} slug={self.slug} status={self.status}>"
