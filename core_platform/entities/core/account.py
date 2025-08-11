from sqlalchemy import (
    JSON,
    Column,
    Integer,
    String,
    Index,
    ForeignKey
)
from sqlalchemy.orm import relationship, validates
from .base import BaseEntity
from .mixins import SoftDeleteMixin
from core_platform.entities.enums import (
    AccountType,
    AccountStatus,
    Currency,
    validate_enum
)


class Account(BaseEntity, SoftDeleteMixin):
    """Multi-tenant account - top-level enterprise container"""
    __tablename__ = "accounts"
    __table_args__ = (
        Index('ix_accounts_status', 'status'),
        Index('ix_accounts_type', 'type'),
    )

    # ---------- Core Identity ----------
    name = Column(String(255), nullable=False, index=True)           # Legal/system name
    slug = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(255), nullable=False)               # Displayed in UI
    description = Column(String(500), nullable=True)                  # Optional description
    type = Column(String(50), default=AccountType.BUSINESS.value, nullable=False)

    # ---------- Enterprise Metadata ----------
    tax_id = Column(String(50), nullable=True, unique=True)          # GST/EIN/VAT
    industry = Column(String(50), nullable=True)                     # NAICS/SIC or freeform
    company_size = Column(String(20), nullable=True)                 # small, medium, large, enterprise
    regulatory_region = Column(String(50), nullable=True)            # e.g., EU, APAC, Americas

    # ---------- Minimal Contact ----------
    primary_email = Column(String(255), nullable=True, index=True)
    primary_phone = Column(String(50), nullable=True)

    # ---------- Status ----------
    status = Column(String(50), default=AccountStatus.ACTIVE.value, nullable=False)

    # ---------- Regional Settings ----------
    country = Column(String(3), nullable=False, default="IND")       # ISO 3166-1 alpha-3
    currency = Column(String(10), nullable=False, default=Currency.INR.value)     # ISO 4217
    timezone = Column(String(50), nullable=False, default="Asia/Kolkata")
    language = Column(String(10), nullable=False, default="en-IN")

    # ---------- Subscription & Limits ----------
    subscription_tier = Column(String(50), default="trial", nullable=False)
    max_workspaces = Column(Integer, default=10, nullable=False)
    max_users = Column(Integer, default=50, nullable=False)

    # ---------- Display & Flexible Settings ----------
    ui_labels = Column(JSON, default=dict, nullable=False)
    # Example: {"workspace": "Business Unit", "project": "WBS Request", "user": "Associate"}
    settings = Column(JSON, default=dict, nullable=False)            # Feature flags
    meta_data = Column("metadata", JSON, default=dict, nullable=False)  # Custom data - renamed to avoid SQLAlchemy conflict

    # ---------- Relationships ----------
    users = relationship("User", back_populates="account", cascade="all, delete-orphan")
    workspaces = relationship("Workspace", back_populates="account", cascade="all, delete-orphan")
    roles = relationship("Role", back_populates="account")
    
    @validates('type')
    def validate_type(self, key, value):
        """Validate account type"""
        return validate_enum(AccountType, value)
    
    @validates('status')
    def validate_status(self, key, value):
        """Validate account status"""
        return validate_enum(AccountStatus, value)
    
    @validates('currency')
    def validate_currency(self, key, value):
        """Validate currency"""
        return validate_enum(Currency, value)