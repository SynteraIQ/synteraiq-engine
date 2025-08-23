"""
Entity module for SynteraIQ platform.

Provides base classes, mixins, and entity definitions.
"""

from .base import Base, BaseEntity, MinimalEntity
from .enums import AccountType, AccountStatus, UserStatus, Currency, validate_enum

# Import models so metadata is populated (important for Alembic autogenerate)
# These imports are wrapped in try/except to allow gradual entity development
_all_entities = []

try:
    from .account import Account
    _all_entities.append("Account")
except ImportError:
    pass

try:
    from .user import User
    _all_entities.append("User")
except ImportError:
    pass

try:
    from .workspace import Workspace
    _all_entities.append("Workspace")
except ImportError:
    pass

try:
    from .memberships import AccountMembership, WorkspaceMembership
    _all_entities.extend(["AccountMembership", "WorkspaceMembership"])
except ImportError:
    pass

try:
    from .rbac import Role, Permission, RolePermission, UserRole
    _all_entities.extend(["Role", "Permission", "RolePermission", "UserRole"])
except ImportError:
    pass

try:
    from .audit_log import AuditLog
    _all_entities.append("AuditLog")
except ImportError:
    pass

try:
    from .audit import (
        AccountAuditLog, UserAuditLog, WorkspaceAuditLog, 
        RoleAuditLog, FinanceAuditLog, WorkflowAuditLog
    )
    _all_entities.extend([
        "AccountAuditLog", "UserAuditLog", "WorkspaceAuditLog",
        "RoleAuditLog", "FinanceAuditLog", "WorkflowAuditLog"
    ])
except ImportError:
    pass

# Build __all__ dynamically based on what's available
__all__ = [
    "Base", "BaseEntity", "MinimalEntity",
    "AccountType", "AccountStatus", "UserStatus", "Currency", "validate_enum",
] + _all_entities