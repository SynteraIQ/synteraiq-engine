"""
Audit infrastructure for SynteraIQ platform.

This module provides audit trail functionality with specialized tables
for different entity types to improve performance and scalability.

Structure mirrors the main entities folder:
- audit/core/ - Core entity audits (Account, User, Workspace)
- audit/rbac/ - RBAC audits (Role, Permission)
- audit/finance/capex/ - Finance audits (CapEx, Approval)
- audit/workflow/ - Workflow audits
- audit/membership.py - Membership audits
- audit/department.py - Department audits

New Event-Sourcing Architecture:
- audit_event.py - Universal event store (replaces entity-specific audit tables)
"""

from .context import current_actor_id
from .hooks import apply_audit_columns
from .base import BaseAuditLog
from .audit_event import AuditEvent

# Core entity audits (includes Account, User, Workspace, Department, Memberships)
from .core import (
    AccountAuditLog, 
    UserAuditLog, 
    WorkspaceAuditLog,
    DepartmentAuditLog,
    AccountMembershipAuditLog,
    WorkspaceMembershipAuditLog
)

# RBAC audits
from .rbac import RoleAuditLog

# Workflow audits
from .workflow import WorkflowDefinitionAuditLog, WorkflowInstanceAuditLog

# Finance audits
from .finance.capex import CapExProposalAudit, ApprovalThresholdAudit, AOPProjectAudit, AOPProjectYearAudit

# Mapping of entity types to their audit log classes
AUDIT_LOG_MAPPING = {
    # Core entities
    "Account": AccountAuditLog,
    "User": UserAuditLog,
    "Workspace": WorkspaceAuditLog,
    
    # RBAC entities
    "Role": RoleAuditLog,
    "Permission": RoleAuditLog,
    "UserRole": RoleAuditLog,
    
    # Organizational entities
    "Department": DepartmentAuditLog,
    
    # Membership entities
    "AccountMembership": AccountMembershipAuditLog,
    "WorkspaceMembership": WorkspaceMembershipAuditLog,
    
    # Workflow entities
    "WorkflowDefinition": WorkflowDefinitionAuditLog,
    "WorkflowInstance": WorkflowInstanceAuditLog,
    
    # Finance entities
    "CapExProposal": CapExProposalAudit,
    "ApprovalThreshold": ApprovalThresholdAudit,
    "AOPProject": AOPProjectAudit,
    "AOPProjectYear": AOPProjectYearAudit,
}

__all__ = [
    # Context management
    "current_actor_id",
    # Hooks
    "apply_audit_columns",
    # Base class
    "BaseAuditLog",
    # New event-sourcing entity
    "AuditEvent",
    # Core audit logs
    "AccountAuditLog",
    "UserAuditLog",
    "WorkspaceAuditLog",
    # RBAC audit logs
    "RoleAuditLog",
    # Department audit log
    "DepartmentAuditLog",
    # Membership audit logs
    "AccountMembershipAuditLog",
    "WorkspaceMembershipAuditLog",
    # Workflow audit logs
    "WorkflowDefinitionAuditLog",
    "WorkflowInstanceAuditLog",
    # Finance audit logs
    "CapExProposalAudit",
    "ApprovalThresholdAudit",
    "AOPProjectAudit",
    "AOPProjectYearAudit",
    # Mapping
    "AUDIT_LOG_MAPPING",
]