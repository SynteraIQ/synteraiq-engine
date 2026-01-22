"""
Entity Mixins Package

Centralized location for all reusable entity mixins.
These provide common functionality across different entity types.

Organization:
- base.py: Core mixins (TenantScoped, SoftDelete, etc.)
- audit.py: DEPRECATED - Use event-sourcing via @audit_event decorator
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
)

# Versioning mixins (still useful for business versioning)
from .audit import (
    VersionedEntityMixin,
    VersionedBusinessEntityMixin,
)

# DEPRECATED: AuditMixin and ComprehensiveAuditMixin
# Audit trail is now managed via event-sourcing (audit_events table)
# Use @audit_event decorator in services instead
# from .audit import AuditMixin, ComprehensiveAuditMixin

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

    # Versioning mixins (for business versioning, not audit)
    "VersionedEntityMixin",
    "VersionedBusinessEntityMixin",

    # Workflow mixins
    "LockedMixin",

    # Display formatting
    "DisplayFormattingMixin",
]