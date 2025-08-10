from sqlalchemy import Column, DateTime, ForeignKey, String, Boolean, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, declared_attr
from sqlalchemy.ext.declarative import declared_attr
from datetime import datetime, timezone
from uuid import UUID as UUIDType


# ============================================================================
# BASE MIXINS - Single responsibility mixins
# ============================================================================

class SoftDeleteMixin:
    """
    Adds soft-delete support to entities.
    
    Use for: Business entities that should be recoverable
    Don't use for: Junction tables, audit logs, reference data
    """
    deleted_at = Column(DateTime(timezone=True), nullable=True, index=True)
    deleted_by = Column(UUID(as_uuid=True), nullable=True, comment="User ID who deleted this record (no FK constraint)")

    def soft_delete(self, user_id: UUIDType = None):
        """Mark entity as deleted."""
        self.deleted_at = datetime.now(timezone.utc)
        if user_id:
            self.deleted_by = user_id

    def restore(self):
        """Restore a soft-deleted entity."""
        self.deleted_at = None
        self.deleted_by = None

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


class TenantScopedMixin:
    """Adds tenant scoping for multi-tenant entities."""
    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True
    )


class WorkspaceScopedMixin:
    """
    Adds workspace scoping for entities that belong to a specific workspace.
    Note: Entities with this mixin should also have TenantScopedMixin for account isolation.
    """
    workspace_id = Column(
        UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True
    )


class VersionedEntityMixin:
    """
    Adds immutable versioning support to any entity.
    
    Key features:
    - Each version is a new record (immutable)
    - Tracks version lineage via parent_version_id
    - Semantic versioning support (major.minor.patch)
    - Complete audit trail in metadata
    - Status tracking (draft, published, archived)
    
    Usage:
        class CapexProposal(BaseEntity, VersionedEntityMixin):
            __tablename__ = "capex_proposals"
            __version_unique_with__ = ['proposal_no']  # Fields that identify the entity
            __table_args_orig__ = (...)  # Original constraints to preserve
    
    Versioning Strategy:
    - 1.0.0 → 1.0.1 (patch): Minor corrections, typos
    - 1.0.0 → 1.1.0 (minor): New fields, changes that don't break approval
    - 1.0.0 → 2.0.0 (major): Significant changes requiring re-approval
    """
    
    # Version fields
    version = Column(String(50), nullable=False, default="1.0.0", index=True)
    version_status = Column(
        String(20), 
        nullable=False, 
        default="draft",
        comment="draft|published|archived"
    )
    is_current = Column(
        Boolean, 
        default=False, 
        nullable=False,
        comment="Only one version can be current"
    )
    
    # Lineage tracking
    @declared_attr
    def parent_version_id(cls):
        return Column(UUID(as_uuid=True), ForeignKey(f"{cls.__tablename__}.id"), nullable=True)
    
    # Version metadata
    version_metadata = Column(JSONB, nullable=False, default={})
    
    # Publishing info
    published_at = Column(DateTime(timezone=True), nullable=True)
    published_by = Column(UUID(as_uuid=True), nullable=True, comment="User ID who published this version (no FK constraint)")
    
    # Archival info
    archived_at = Column(DateTime(timezone=True), nullable=True)
    archived_by = Column(UUID(as_uuid=True), nullable=True, comment="User ID who archived this version (no FK constraint)")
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
    
    def create_new_version(self, 
                          version_type: str = "patch", 
                          change_summary: str = None,
                          user_id: UUIDType = None):
        """
        Create a new version of this entity.
        
        Args:
            version_type: "major", "minor", or "patch" (default: "patch")
            change_summary: Description of changes
            user_id: User creating the new version
            
        Returns:
            New instance with incremented version
        """
        # Calculate new version number
        current_parts = self.version.split('.')
        major = int(current_parts[0])
        minor = int(current_parts[1]) if len(current_parts) > 1 else 0
        patch = int(current_parts[2]) if len(current_parts) > 2 else 0
        
        if version_type == "major":
            new_version = f"{major + 1}.0.0"
        elif version_type == "minor":
            new_version = f"{major}.{minor + 1}.0"
        else:  # patch
            new_version = f"{major}.{minor}.{patch + 1}"
        
        # Copy all attributes except id and version fields
        new_data = {}
        excluded_fields = {
            'id', 'created_at', 'updated_at', 'created_by', 'updated_by',
            'version', 'parent_version_id', 'published_at', 'published_by',
            'version_status', 'is_current', 'archived_at', 'archived_by',
            'archived_reason', 'version_metadata'
        }
        
        for column in self.__table__.columns:
            if column.name not in excluded_fields:
                new_data[column.name] = getattr(self, column.name)
        
        # Create new instance
        new_instance = self.__class__(**new_data)
        new_instance.version = new_version
        new_instance.parent_version_id = self.id
        new_instance.version_status = "draft"
        new_instance.is_current = False
        
        # Set audit fields if user provided
        if user_id:
            new_instance.created_by = user_id
            new_instance.updated_by = user_id
        
        # Track change in metadata
        new_instance.version_metadata = {
            'created_from': str(self.id),
            'previous_version': self.version,
            'version_type': version_type,
            'change_summary': change_summary,
            'created_at': datetime.now(timezone.utc).isoformat(),
            'created_by': str(user_id) if user_id else None
        }
        
        return new_instance
    
    def publish(self, user_id: UUIDType):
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
    
    def archive(self, user_id: UUIDType, reason: str = None):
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
    
    @property
    def is_draft(self) -> bool:
        """Check if this version is a draft."""
        return self.version_status == "draft"
    
    @property
    def is_published(self) -> bool:
        """Check if this version is published."""
        return self.version_status == "published"
    
    @property
    def is_archived(self) -> bool:
        """Check if this version is archived."""
        return self.version_status == "archived"
    
    @property
    def version_info(self) -> dict:
        """Get parsed version information."""
        parts = self.version.split('.')
        return {
            'major': int(parts[0]) if parts else 0,
            'minor': int(parts[1]) if len(parts) > 1 else 0,
            'patch': int(parts[2]) if len(parts) > 2 else 0,
            'full': self.version
        }
    
    def can_edit(self) -> bool:
        """Check if this version can be edited (only drafts can be edited)."""
        return self.version_status == "draft"
    
    def get_change_summary(self) -> str:
        """Get the change summary from metadata."""
        if self.version_metadata and 'change_summary' in self.version_metadata:
            return self.version_metadata['change_summary']
        return None


# ============================================================================
# COMBINED MIXINS - Common patterns for convenience
# ============================================================================

class StandardEntityMixin(TenantScopedMixin, SoftDeleteMixin):
    """
    Standard entity pattern for most business entities.
    Combines with BaseEntity to provide: account_id, deleted_at
    (BaseEntity already has: id, created_at, updated_at, created_by, updated_by)
    
    Use for: User, Workspace, Project, etc.
    """
    pass


class WorkspaceEntityMixin(TenantScopedMixin, WorkspaceScopedMixin, SoftDeleteMixin):
    """
    For entities that belong to a specific workspace.
    Combines with BaseEntity to provide: account_id, workspace_id, deleted_at
    
    Use for: WorkspaceProject, WorkspaceTask, etc.
    """
    pass


class VersionedBusinessEntityMixin(TenantScopedMixin, VersionedEntityMixin, SoftDeleteMixin):
    """
    For critical business entities that need version tracking.
    Combines with BaseEntity to provide: account_id, version fields, deleted_at
    
    Use for: CapExProposal, AOPProject, Contract, etc.
    """
    pass
