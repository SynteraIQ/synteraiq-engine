"""
Audit infrastructure for SynteraIQ platform.

This module provides audit trail functionality with specialized tables
for different entity types to improve performance and scalability.
"""

from .context import current_actor_id
from .hooks import apply_audit_columns
from .base import BaseAuditLog
from .core import AccountAuditLog, UserAuditLog, WorkspaceAuditLog
from .rbac import RoleAuditLog
from .finance import FinanceAuditLog, WorkflowAuditLog

# Mapping of entity types to their audit log classes
AUDIT_LOG_MAPPING = {
    "Account": AccountAuditLog,
    "User": UserAuditLog,
    "Workspace": WorkspaceAuditLog,
    "Role": RoleAuditLog,
    "Permission": RoleAuditLog,
    "UserRole": RoleAuditLog,
    "CapExProposal": FinanceAuditLog,
    "Invoice": FinanceAuditLog,
    "WorkflowRun": WorkflowAuditLog,
    "StepRun": WorkflowAuditLog,
}

__all__ = [
    # Context management
    "current_actor_id",
    # Hooks
    "apply_audit_columns",
    # Base class
    "BaseAuditLog",
    # Core audit logs
    "AccountAuditLog",
    "UserAuditLog",
    "WorkspaceAuditLog",
    # RBAC audit logs
    "RoleAuditLog",
    # Finance audit logs
    "FinanceAuditLog",
    "WorkflowAuditLog",
    # Mapping
    "AUDIT_LOG_MAPPING",
]