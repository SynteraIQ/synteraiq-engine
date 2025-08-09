from sqlalchemy import Column, DateTime, ForeignKey, String, Boolean, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, declared_attr
from sqlalchemy.ext.declarative import declared_attr
from datetime import datetime, timezone


class AuditMixin:
    """Adds audit trail fields to track who created/updated entities."""
    
    created_by = Column(
        UUID(as_uuid=True), 
        ForeignKey("users.id"), 
        nullable=True,  # Nullable for system-created entities
        index=True
    )
    
    updated_by = Column(
        UUID(as_uuid=True), 
        ForeignKey("users.id"), 
        nullable=True,
        index=True
    )


class SoftDeleteMixin:
    """Adds soft-delete support to entities."""
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    def soft_delete(self):
        """Mark entity as deleted."""
        self.deleted_at = datetime.now(timezone.utc)

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


class TenantScopedMixin:
    """Adds tenant scoping for multi-tenant entities."""
    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True
    )


class VersionedEntityMixin:
    """
    Adds immutable versioning support to any entity.
    
    Key features:
    - Each version is a new record (immutable)
    - Tracks version lineage via parent_version_id
    - Semantic versioning support
    - Complete audit trail in metadata
    - Status tracking (draft, published, archived)
    
    Usage:
        class CapexProposal(BaseEntity, VersionedEntityMixin):
            __versioned__ = True
            __version_unique_with__ = ['proposal_number']  # Fields that identify the entity
    """
    
    # Version fields
    version = Column(String(50), nullable=False, default="1.0.0")
    version_status = Column(String(20), nullable=False, default="draft")
    is_current = Column(Boolean, default=False, nullable=False)
    
    # Lineage tracking
    @declared_attr
    def parent_version_id(cls):
        return Column(UUID(as_uuid=True), ForeignKey(f"{cls.__tablename__}.id"), nullable=True)
    
    # Version metadata
    version_metadata = Column(JSONB, nullable=False, default={})
    
    # Publishing info
    published_at = Column(DateTime(timezone=True), nullable=True)
    published_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    
    # Archival info
    archived_at = Column(DateTime(timezone=True), nullable=True)
    archived_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    archived_reason = Column(String(500), nullable=True)
    
    @declared_attr
    def parent_version(cls):
        """Relationship to parent version."""
        return relationship(
            cls.__name__,
            remote_side=f"{cls.__name__}.id",
            backref="child_versions",
            foreign_keys=[cls.parent_version_id]
        )
    
    @declared_attr
    def __table_args__(cls):
        """Add versioning constraints and indexes."""
        args = []
        
        # Get existing table args if any
        if hasattr(cls, '__table_args_orig__'):
            existing = cls.__table_args_orig__
            if isinstance(existing, tuple):
                args.extend(existing)
            elif isinstance(existing, dict):
                # Dict should be last
                args.append(existing)
        
        # Add version-specific constraints
        if hasattr(cls, '__version_unique_with__'):
            # Create unique constraint for entity + version
            unique_fields = cls.__version_unique_with__ + ['version']
            if hasattr(cls, 'account_id'):
                unique_fields.insert(0, 'account_id')
            args.append(
                UniqueConstraint(*unique_fields, name=f'uq_{cls.__tablename__}_version')
            )
        
        # Add indexes
        args.extend([
            Index(f'idx_{cls.__tablename__}_version_status', 'version_status'),
            Index(f'idx_{cls.__tablename__}_is_current', 'is_current'),
            Index(f'idx_{cls.__tablename__}_parent_version', 'parent_version_id'),
        ])
        
        return tuple(args)
    
    def create_new_version(self, new_version: str, change_summary: str = None):
        """
        Create a new version of this entity.
        Returns a new instance with updated version.
        """
        # Copy all attributes except id and version fields
        new_data = {}
        for column in self.__table__.columns:
            if column.name not in ['id', 'created_at', 'updated_at', 'version', 
                                   'parent_version_id', 'published_at', 'published_by',
                                   'version_status', 'is_current']:
                new_data[column.name] = getattr(self, column.name)
        
        # Create new instance
        new_instance = self.__class__(**new_data)
        new_instance.version = new_version
        new_instance.parent_version_id = self.id
        new_instance.version_status = "draft"
        new_instance.is_current = False
        
        # Track change in metadata
        new_instance.version_metadata = {
            'created_from': str(self.id),
            'previous_version': self.version,
            'change_summary': change_summary,
            'created_at': datetime.now(timezone.utc).isoformat()
        }
        
        return new_instance
    
    def publish(self, user_id: UUID):
        """Publish this version and mark as current."""
        # Mark all other versions as not current
        self.is_current = True
        self.version_status = "published"
        self.published_at = datetime.now(timezone.utc)
        self.published_by = user_id
        
        # Update metadata
        if not self.version_metadata:
            self.version_metadata = {}
        self.version_metadata['published'] = {
            'at': datetime.now(timezone.utc).isoformat(),
            'by': str(user_id)
        }
    
    def archive(self, user_id: UUID, reason: str = None):
        """Archive this version."""
        self.version_status = "archived"
        self.is_current = False
        self.archived_at = datetime.now(timezone.utc)
        self.archived_by = user_id
        self.archived_reason = reason
        
        # Update metadata
        if not self.version_metadata:
            self.version_metadata = {}
        self.version_metadata['archived'] = {
            'at': datetime.now(timezone.utc).isoformat(),
            'by': str(user_id),
            'reason': reason
        }
