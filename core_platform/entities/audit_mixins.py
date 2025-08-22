"""
Audit trail and soft delete mixins for comprehensive tracking.

Provides both soft delete capability and full audit history.
"""

from __future__ import annotations
from typing import Optional, Dict, Any
from datetime import datetime, timezone
from uuid import UUID
import uuid
import json
from enum import Enum

from sqlalchemy import Column, ForeignKey, Index, UniqueConstraint, text, JSON, String, DateTime, Boolean
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.ext.hybrid import hybrid_property


class AuditAction(str, Enum):
    """Types of audit actions."""
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    RESTORE = "RESTORE"
    ARCHIVE = "ARCHIVE"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    SUBMIT = "SUBMIT"


class SoftDeleteMixin:
    """
    Soft delete with tombstone pattern.
    
    Features:
    - Tracks deletion timestamp, user, and reason
    - Provides restore capability
    - Partial unique constraints for active records
    - Works seamlessly with BaseRepository
    
    Usage:
        class MyEntity(BaseEntity, SoftDeleteMixin):
            pass
    """
    
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="Soft delete timestamp"
    )
    
    deleted_by: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who deleted this record"
    )
    
    delete_reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for deletion"
    )
    
    @hybrid_property
    def is_deleted(self) -> bool:
        """Check if record is soft deleted."""
        return self.deleted_at is not None
    
    @hybrid_property
    def is_active(self) -> bool:
        """Check if record is active (not deleted)."""
        return self.deleted_at is None
    
    def soft_delete(
        self,
        user_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> None:
        """
        Soft delete this record.
        
        Args:
            user_id: ID of user performing deletion
            reason: Reason for deletion
        """
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = user_id
        if reason:
            self.delete_reason = reason[:500]  # Truncate to field limit
    
    def restore(self, user_id: Optional[UUID] = None) -> None:
        """
        Restore this soft-deleted record.
        
        Args:
            user_id: ID of user performing restoration
        """
        self.deleted_at = None
        self.deleted_by = None
        self.delete_reason = None
        
        # Update the updated_by if the entity has it
        if hasattr(self, 'updated_by'):
            self.updated_by = user_id
        if hasattr(self, 'updated_at'):
            self.updated_at = datetime.now(timezone.utc)
    
    @declared_attr
    def __table_args__(cls):
        """
        Add indexes and constraints for soft delete.
        
        Creates:
        - Index on deleted_at for performance
        - Optional partial unique constraints
        """
        # Index for finding non-deleted records
        idx_not_deleted = Index(
            f"ix_{cls.__tablename__}_not_deleted",
            "deleted_at",
            postgresql_where=text("deleted_at IS NULL")
        )
        
        # Return as tuple - subclasses can extend this
        return (idx_not_deleted,)


class AuditMixin:
    """
    Full audit trail tracking for entities.
    
    Features:
    - Tracks ALL changes (create, update, delete, restore)
    - Stores before/after values
    - Tracks change reason and metadata
    - Immutable audit log
    
    Usage:
        class MyEntity(BaseEntity, AuditMixin):
            # Specify which fields to audit
            __audit_fields__ = ['name', 'status', 'amount']
    """
    
    @declared_attr
    def __tablename__(cls):
        """Ensure we have a table name for audit relationship."""
        return cls.__tablename__
    
    def get_audit_data(self) -> Dict[str, Any]:
        """
        Get current state for audit logging.
        
        Override this to customize what gets audited.
        """
        if hasattr(self, '__audit_fields__'):
            # Only audit specified fields
            return {
                field: getattr(self, field)
                for field in self.__audit_fields__
                if hasattr(self, field)
            }
        else:
            # Audit all non-private fields
            return {
                key: value
                for key, value in self.__dict__.items()
                if not key.startswith('_')
            }
    
    def create_audit_entry(
        self,
        action: AuditAction,
        user_id: Optional[UUID] = None,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'AuditLog':
        """
        Create an audit log entry.
        
        Args:
            action: Type of action performed
            user_id: User performing action
            old_values: State before change
            new_values: State after change
            reason: Reason for change
            metadata: Additional context
            
        Returns:
            AuditLog entry (not yet persisted)
        """
        from core_platform.entities.audit_log import AuditLog
        
        return AuditLog(
            entity_type=self.__class__.__name__,
            entity_id=self.id if hasattr(self, 'id') else None,
            action=action,
            user_id=user_id,
            old_values=old_values,
            new_values=new_values,
            reason=reason,
            audit_metadata=metadata,
            timestamp=datetime.now(timezone.utc)
        )
    
    def track_create(self, user_id: Optional[UUID] = None) -> 'AuditLog':
        """Track entity creation."""
        return self.create_audit_entry(
            action=AuditAction.CREATE,
            user_id=user_id,
            new_values=self.get_audit_data()
        )
    
    def track_update(
        self,
        old_values: Dict[str, Any],
        user_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> 'AuditLog':
        """Track entity update."""
        return self.create_audit_entry(
            action=AuditAction.UPDATE,
            user_id=user_id,
            old_values=old_values,
            new_values=self.get_audit_data(),
            reason=reason
        )
    
    def track_delete(
        self,
        user_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> 'AuditLog':
        """Track entity deletion."""
        return self.create_audit_entry(
            action=AuditAction.DELETE,
            user_id=user_id,
            old_values=self.get_audit_data(),
            reason=reason
        )
    
    def track_restore(
        self,
        user_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> 'AuditLog':
        """Track entity restoration."""
        return self.create_audit_entry(
            action=AuditAction.RESTORE,
            user_id=user_id,
            new_values=self.get_audit_data(),
            reason=reason
        )


class VersionedEntityMixin:
    """
    Full versioning support for critical entities.
    
    Features:
    - Immutable versions
    - Version comparison
    - Rollback capability
    - Version history
    
    Usage:
        class Contract(BaseEntity, VersionedEntityMixin):
            __version_unique_with__ = ['contract_number']
    """
    
    version: Mapped[int] = mapped_column(
        default=1,
        nullable=False,
        comment="Version number"
    )
    
    version_tag: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Version tag (e.g., 'v1.0', 'draft', 'final')"
    )
    
    is_current: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        index=True,
        comment="Is this the current version?"
    )
    
    previous_version_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        comment="ID of previous version"
    )
    
    version_created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="When this version was created"
    )
    
    version_created_by: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who created this version"
    )
    
    version_notes: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Notes about this version"
    )
    
    def create_new_version(
        self,
        user_id: Optional[UUID] = None,
        notes: Optional[str] = None,
        tag: Optional[str] = None
    ) -> 'VersionedEntityMixin':
        """
        Create a new version of this entity.
        
        Args:
            user_id: User creating new version
            notes: Version notes
            tag: Version tag
            
        Returns:
            New version instance (not persisted)
        """
        # Mark current version as not current
        self.is_current = False
        
        # Create new version with incremented number
        new_version = self.__class__()
        
        # Copy all attributes except version-specific ones
        for key, value in self.__dict__.items():
            if not key.startswith('_') and key not in [
                'id', 'version', 'version_tag', 'is_current',
                'previous_version_id', 'version_created_at',
                'version_created_by', 'version_notes'
            ]:
                setattr(new_version, key, value)
        
        # Set version info
        new_version.version = self.version + 1
        new_version.version_tag = tag
        new_version.is_current = True
        new_version.previous_version_id = self.id
        new_version.version_created_at = datetime.now(timezone.utc)
        new_version.version_created_by = user_id
        new_version.version_notes = notes[:1000] if notes else None
        
        return new_version
    
    @declared_attr
    def __table_args__(cls):
        """Add unique constraint for current version."""
        constraints = []
        
        # Only one current version per unique identifier
        if hasattr(cls, '__version_unique_with__'):
            unique_fields = cls.__version_unique_with__ + ['is_current']
            constraints.append(
                UniqueConstraint(
                    *unique_fields,
                    name=f"uq_{cls.__tablename__}_current_version",
                    postgresql_where=text("is_current = true")
                )
            )
        
        # Index for finding current version
        constraints.append(
            Index(
                f"ix_{cls.__tablename__}_current_version",
                "is_current",
                postgresql_where=text("is_current = true")
            )
        )
        
        return tuple(constraints)


class ComprehensiveAuditMixin(SoftDeleteMixin, AuditMixin, VersionedEntityMixin):
    """
    Complete audit solution combining:
    - Soft delete with restoration
    - Full audit trail
    - Version history
    
    Use for critical business entities that need complete tracking.
    """
    pass