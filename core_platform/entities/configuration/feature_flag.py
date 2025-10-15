"""
Feature Flag Entity

Database entity for runtime feature flag management with workspace/account hierarchy.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from uuid import UUID
import uuid

from sqlalchemy import Column, String, Boolean, ForeignKey, CheckConstraint, Index, DateTime, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base

from core_platform.entities.base import BaseEntity, Base


class FeatureFlag(BaseEntity):
    """
    Feature flag entity for runtime feature management.
    
    Supports three-tier hierarchy:
    1. Global flags (workspace_id=NULL, account_id=NULL)
    2. Account-level overrides (workspace_id=NULL, account_id=set)
    3. Workspace-level overrides (workspace_id=set, account_id=set)
    
    Examples:
        # Global flag (applies to all accounts/workspaces)
        FeatureFlag(flag_name="enable_email_notifications", enabled=True)
        
        # Account-level override
        FeatureFlag(
            flag_name="enable_rag_query",
            enabled=False,
            account_id=account_uuid
        )
        
        # Workspace-level override  
        FeatureFlag(
            flag_name="enable_capex_iq",
            enabled=True,
            workspace_id=workspace_uuid,
            account_id=account_uuid
        )
    """
    
    __tablename__ = "feature_flags"
    __table_args__ = (
        # Unique constraint: one flag per scope combination
        Index('uq_feature_flags_scope', 'flag_name', 'workspace_id', 'account_id', unique=True),
        
        # Check constraint: workspace requires account
        CheckConstraint(
            '(workspace_id IS NULL) OR (workspace_id IS NOT NULL AND account_id IS NOT NULL)',
            name='ck_feature_flags_workspace_requires_account'
        ),
        
        # Indexes for common queries
        Index('ix_feature_flags_flag_name', 'flag_name'),
        Index('ix_feature_flags_workspace_id', 'workspace_id'),
        Index('ix_feature_flags_account_id', 'account_id'),
        Index('ix_feature_flags_enabled', 'enabled'),
        Index('ix_feature_flags_lookup', 'flag_name', 'workspace_id', 'account_id'),
        
        {'comment': 'Runtime feature flag configuration with workspace/account hierarchy'}
    )
    
    # Core fields
    flag_name = Column(
        String(100),
        nullable=False,
        comment='Feature flag identifier (e.g., enable_email_notifications)'
    )
    enabled = Column(
        Boolean,
        nullable=False,
        server_default='false',
        comment='Whether the feature is enabled'
    )
    description = Column(
        String(500),
        nullable=True,
        comment='Description of what this flag controls'
    )
    
    # Scope columns for hierarchy
    workspace_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='CASCADE'),
        nullable=True,
        comment='Workspace-specific override (NULL = not workspace-specific)'
    )
    account_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey('accounts.id', ondelete='CASCADE'),
        nullable=True,
        comment='Account-specific override (NULL = not account-specific)'
    )
    
    # Additional data (renamed from metadata to avoid SQLAlchemy reserved name)
    extra_data = Column(
        'metadata',  # Column name in DB is still 'metadata'
        JSONB,
        nullable=False,
        server_default='{}',
        comment='Additional metadata about the flag'
    )
    
    # Audit fields
    created_by = Column(
        PG_UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment='User who created this flag override'
    )
    updated_by = Column(
        PG_UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment='User who last updated this flag'
    )
    
    # Relationships (optional, for convenience)
    # workspace = relationship("Workspace", foreign_keys=[workspace_id], back_populates="feature_flags")
    # account = relationship("Account", foreign_keys=[account_id], back_populates="feature_flags")
    # creator = relationship("User", foreign_keys=[created_by])
    # updater = relationship("User", foreign_keys=[updated_by])
    
    def __repr__(self) -> str:
        scope = "global"
        if self.workspace_id:
            scope = f"workspace:{self.workspace_id}"
        elif self.account_id:
            scope = f"account:{self.account_id}"
        
        return f"<FeatureFlag {self.flag_name}={self.enabled} scope={scope}>"
    
    @property
    def is_global(self) -> bool:
        """Check if this is a global flag (no workspace or account scope)."""
        return self.workspace_id is None and self.account_id is None
    
    @property
    def is_account_level(self) -> bool:
        """Check if this is an account-level override."""
        return self.workspace_id is None and self.account_id is not None
    
    @property
    def is_workspace_level(self) -> bool:
        """Check if this is a workspace-level override."""
        return self.workspace_id is not None and self.account_id is not None
    
    @property
    def scope_level(self) -> str:
        """Get the scope level as a string."""
        if self.is_workspace_level:
            return "workspace"
        elif self.is_account_level:
            return "account"
        else:
            return "global"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses."""
        return {
            "id": str(self.id),
            "flag_name": self.flag_name,
            "enabled": self.enabled,
            "description": self.description,
            "scope_level": self.scope_level,
            "workspace_id": str(self.workspace_id) if self.workspace_id else None,
            "account_id": str(self.account_id) if self.account_id else None,
            "metadata": self.extra_data,  # Map back to 'metadata' in API response
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "created_by": str(self.created_by) if self.created_by else None,
            "updated_by": str(self.updated_by) if self.updated_by else None,
        }


class FeatureFlagAuditLog(Base):
    """
    Audit log for feature flag changes.
    
    Tracks all modifications to feature flags for compliance and debugging.
    Note: Uses Base directly (not BaseEntity or MinimalEntity) because it has 
    a custom schema with changed_by/changed_at instead of the standard audit fields.
    """
    
    __tablename__ = "feature_flags_audit_log"
    
    # Primary key
    id = Column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment='Unique identifier for this audit log entry'
    )
    __table_args__ = (
        CheckConstraint(
            "action in ('created','updated','deleted','enabled','disabled')",
            name='ck_feature_flags_audit_action_known'
        ),
        Index('ix_feature_flags_audit_flag_name', 'flag_name'),
        Index('ix_feature_flags_audit_changed_at', 'changed_at'),
        Index('ix_feature_flags_audit_feature_flag_id', 'feature_flag_id'),
        {'comment': 'Audit trail for feature flag changes'}
    )
    
    feature_flag_id = Column(
        PG_UUID(as_uuid=True),
        nullable=False,
        comment='ID of the feature flag that was changed'
    )
    flag_name = Column(
        String(100),
        nullable=False,
        comment='Name of the flag for easier querying'
    )
    action = Column(
        String(20),
        nullable=False,
        comment='Action: created, updated, deleted, enabled, disabled'
    )
    old_value = Column(
        Boolean,
        nullable=True,
        comment='Previous enabled state'
    )
    new_value = Column(
        Boolean,
        nullable=True,
        comment='New enabled state'
    )
    workspace_id = Column(
        PG_UUID(as_uuid=True),
        nullable=True,
        comment='Workspace context if applicable'
    )
    account_id = Column(
        PG_UUID(as_uuid=True),
        nullable=True,
        comment='Account context if applicable'
    )
    changed_by = Column(
        PG_UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment='User who made the change'
    )
    changed_at = Column(
        'changed_at',
        nullable=False,
        server_default='now()',
        comment='When the change occurred'
    )
    change_reason = Column(
        String(500),
        nullable=True,
        comment='Optional reason for the change'
    )
    extra_data = Column(
        'metadata',  # Column name in DB is still 'metadata'
        JSONB,
        nullable=False,
        server_default='{}',
        comment='Additional context about the change'
    )
    
    # changer = relationship("User", foreign_keys=[changed_by])
    
    def __repr__(self) -> str:
        return f"<FeatureFlagAuditLog {self.flag_name} {self.action} at {self.changed_at}>"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses."""
        return {
            "id": str(self.id),
            "feature_flag_id": str(self.feature_flag_id),
            "flag_name": self.flag_name,
            "action": self.action,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "workspace_id": str(self.workspace_id) if self.workspace_id else None,
            "account_id": str(self.account_id) if self.account_id else None,
            "changed_by": str(self.changed_by) if self.changed_by else None,
            "changed_at": self.changed_at.isoformat() if hasattr(self, 'changed_at') and self.changed_at else None,
            "change_reason": self.change_reason,
            "metadata": self.extra_data  # Map back to 'metadata' in API response
        }

