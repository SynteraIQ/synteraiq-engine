"""
Audit log for Account entity.

Tracks all changes to account configurations and settings.
"""

from typing import Optional
from sqlalchemy import String, Index
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class AccountAuditLog(BaseAuditLog):
    """
    Audit log specifically for Account entities.
    
    Optimized for account-specific queries and includes account-specific fields.
    """
    __tablename__ = "account_audit_logs"
    
    # Account-specific fields
    account_slug: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Account slug for faster lookups"
    )
    
    account_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Account name at time of audit"
    )
    
    subscription_tier: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Subscription tier at time of action"
    )
    
    __table_args__ = (
        # Composite indexes for common queries
        Index("ix_account_audit_entity_timestamp", "entity_id", "timestamp"),
        Index("ix_account_audit_user_timestamp", "user_id", "timestamp"),
        Index("ix_account_audit_slug_timestamp", "account_slug", "timestamp"),
        
        # Regular index for recent entries
        Index(
            "ix_account_audit_recent",
            "timestamp"
        ),
        
        # Index for compliance queries
        Index("ix_account_audit_action_entity", "action", "entity_id", "timestamp"),
    )