"""
Core Platform Tools

Foundational tools for user management, roles, departments, workspaces,
and audit that work across all playbooks.
"""

from .users import (
    ListUsersTool,
    GetUserDetailTool,
)
from .roles import (
    ListRolesTool,
    GetRoleDetailTool,
    GetUserRolesTool,
)
from .departments import (
    ListDepartmentsTool,
    GetDepartmentDetailTool,
    GetDepartmentMembersTool,
)
from .workspaces import (
    ListWorkspacesTool,
    GetWorkspaceDetailTool,
)
from .audit import (
    QueryAuditLogsTool,
    GetUserActivityTool,
)
from .permissions import (
    CheckUserPermissionsTool,
    ListPermissionsTool,
)

__all__ = [
    # Users
    "ListUsersTool",
    "GetUserDetailTool",
    # Roles
    "ListRolesTool",
    "GetRoleDetailTool",
    "GetUserRolesTool",
    # Departments
    "ListDepartmentsTool",
    "GetDepartmentDetailTool",
    "GetDepartmentMembersTool",
    # Workspaces
    "ListWorkspacesTool",
    "GetWorkspaceDetailTool",
    # Audit
    "QueryAuditLogsTool",
    "GetUserActivityTool",
    # Permissions
    "CheckUserPermissionsTool",
    "ListPermissionsTool",
]

