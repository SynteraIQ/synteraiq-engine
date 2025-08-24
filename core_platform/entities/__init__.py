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
    from .department import Department
    _all_entities.append("Department")
except ImportError:
    pass

try:
    from .workflow import WorkflowDefinition, WorkflowInstance
    _all_entities.extend(["WorkflowDefinition", "WorkflowInstance"])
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
        RoleAuditLog
    )
    _all_entities.extend([
        "AccountAuditLog", "UserAuditLog", "WorkspaceAuditLog",
        "RoleAuditLog"
    ])
except ImportError:
    pass

try:
    from .finance.capex import (
        AOPProject, AOPProjectYear,
        CapExProposal, CapExAttachment,
        CapExApprovalHistory, ApprovalThreshold
    )
    _all_entities.extend([
        "AOPProject", "AOPProjectYear",
        "CapExProposal", "CapExAttachment",
        "CapExApprovalHistory", "ApprovalThreshold"
    ])
except ImportError:
    pass

# Build __all__ dynamically based on what's available
__all__ = [
    "Base", "BaseEntity", "MinimalEntity",
    "AccountType", "AccountStatus", "UserStatus", "Currency", "validate_enum",
] + _all_entities