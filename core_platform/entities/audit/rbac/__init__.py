"""
RBAC audit logs.

Audit logs for Role-Based Access Control entities.
"""

from .role import RoleAuditLog

__all__ = [
    "RoleAuditLog",
]