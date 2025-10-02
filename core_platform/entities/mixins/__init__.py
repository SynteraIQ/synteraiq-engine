"""
Entity Mixins Package

Centralized location for all reusable entity mixins.
These provide common functionality across different entity types.

Organization:
- base.py: Core mixins (TenantScoped, SoftDelete, etc.)
- audit.py: Audit trail mixins
- locked_mixin.py: Workflow locking functionality
- versioned.py: Version control mixins (if needed)
"""

# Base mixins for common patterns
from .base import (
    # Base mixins
    TenantScopedMixin,
    WorkspaceScopedMixin,
    SoftDeleteMixin,
    
    # Combined mixins for convenience
    StandardEntityMixin,
    WorkspaceEntityMixin,
    VersionedBusinessEntityMixin,
)

# Audit mixins for tracking changes
from .audit import (
    AuditMixin,
    VersionedEntityMixin,
    ComprehensiveAuditMixin,
)

# Workflow locking mixin
from .locked_mixin import LockedMixin

# Display formatting mixin
from .display_formatting import DisplayFormattingMixin

__all__ = [
    # Base mixins
    "TenantScopedMixin",
    "WorkspaceScopedMixin", 
    "SoftDeleteMixin",
    
    # Combined mixins
    "StandardEntityMixin",
    "WorkspaceEntityMixin",
    "VersionedBusinessEntityMixin",
    
    # Audit mixins
    "AuditMixin",
    "VersionedEntityMixin",
    "ComprehensiveAuditMixin",
    
    # Workflow mixins
    "LockedMixin",
    
    # Display formatting
    "DisplayFormattingMixin",
]