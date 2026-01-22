"""
Audit infrastructure for SynteraIQ platform.

New Event-Sourcing Architecture:
- audit_event.py - Universal event store (PRIMARY - use this for new code)

DEPRECATED Old Architecture (broken, will be removed):
- audit/core/ - Old entity-specific audit tables (DO NOT USE)
- audit/rbac/ - Old RBAC audits (DO NOT USE)
- audit/finance/capex/ - Old finance audits (DO NOT USE)
"""

# New event-sourcing system (USE THIS)
from .audit_event import AuditEvent

# Old system context (kept for backward compatibility)
from .context import current_actor_id
from .hooks import apply_audit_columns

# OLD AUDIT SYSTEM - DEPRECATED - DO NOT IMPORT
# These have broken schema and will be removed
# from .base import BaseAuditLog
# from .core import (AccountAuditLog, UserAuditLog, WorkspaceAuditLog...)
# from .rbac import RoleAuditLog
# from .workflow import WorkflowDefinitionAuditLog
# from .finance.capex import CapExProposalAudit

# DEPRECATED - Old audit mapping (will be removed)
# AUDIT_LOG_MAPPING = {...}

__all__ = [
    # New event-sourcing (USE THIS)
    "AuditEvent",

    # Old system utilities (kept for backward compatibility)
    "current_actor_id",
    "apply_audit_columns",
]