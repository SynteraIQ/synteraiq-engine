"""
RBAC Seed Data Examples
Shows how roles and permissions work in SynteraIQ
"""

# Built-in Roles (to be created for each account)
SYSTEM_ROLES = [
    # Account-level roles
    {
        "slug": "account-admin",
        "name": "Account Administrator",
        "scope": "account",
        "description": "Full administrative access to the account",
        "permissions": [
            "account:manage",
            "account:billing",
            "account:settings",
            "workspace:create",
            "workspace:manage",
            "user:manage",
            "role:manage",
        ]
    },
    {
        "slug": "account-viewer",
        "name": "Account Viewer",
        "scope": "account",
        "description": "Read-only access to account information",
        "permissions": [
            "account:read",
            "workspace:read",
            "user:read",
        ]
    },
    
    # Workspace-level roles
    {
        "slug": "workspace-manager",
        "name": "Workspace Manager",
        "scope": "workspace",
        "description": "Manage workspace and its projects",
        "permissions": [
            "workspace:manage",
            "workspace:settings",
            "project:create",
            "project:manage",
            "user:invite",
            "user:assign-role",
        ]
    },
    {
        "slug": "department-head",
        "name": "Department Head",
        "scope": "workspace",
        "description": "Department head with approval authority",
        "permissions": [
            "workspace:read",
            "project:read",
            "project:approve",
            "budget:approve",
            "report:generate",
        ],
        "conditions": {
            "budget:approve": {"max_amount": 5000000}  # 50 lakh approval limit
        }
    },
    
    # Project-level roles
    {
        "slug": "project-owner",
        "name": "Project Owner",
        "scope": "project",
        "description": "Full control over a specific project",
        "permissions": [
            "project:manage",
            "project:settings",
            "budget:manage",
            "document:upload",
            "workflow:manage",
        ]
    },
    {
        "slug": "project-approver",
        "name": "Project Approver",
        "scope": "project",
        "description": "Can approve project milestones and budgets",
        "permissions": [
            "project:read",
            "project:approve",
            "budget:approve",
            "comment:create",
        ]
    },
    {
        "slug": "project-contributor",
        "name": "Project Contributor",
        "scope": "project",
        "description": "Can contribute to project execution",
        "permissions": [
            "project:read",
            "project:update",
            "document:upload",
            "comment:create",
        ]
    },
]

# System Permissions (global, not account-specific)
SYSTEM_PERMISSIONS = [
    # Account permissions
    {"resource": "account", "action": "manage", "description": "Full account management"},
    {"resource": "account", "action": "read", "description": "View account details"},
    {"resource": "account", "action": "billing", "description": "Manage billing and subscriptions"},
    {"resource": "account", "action": "settings", "description": "Modify account settings"},
    
    # Workspace permissions
    {"resource": "workspace", "action": "create", "description": "Create new workspaces"},
    {"resource": "workspace", "action": "manage", "description": "Full workspace management"},
    {"resource": "workspace", "action": "read", "description": "View workspace details"},
    {"resource": "workspace", "action": "settings", "description": "Modify workspace settings"},
    
    # Project permissions
    {"resource": "project", "action": "create", "description": "Create new projects"},
    {"resource": "project", "action": "manage", "description": "Full project management"},
    {"resource": "project", "action": "read", "description": "View project details"},
    {"resource": "project", "action": "update", "description": "Update project information"},
    {"resource": "project", "action": "approve", "description": "Approve project stages"},
    {"resource": "project", "action": "delete", "description": "Delete projects"},
    
    # Budget permissions
    {"resource": "budget", "action": "manage", "description": "Full budget control"},
    {"resource": "budget", "action": "approve", "description": "Approve budget requests"},
    {"resource": "budget", "action": "modify", "description": "Modify budget allocations"},
    
    # User permissions
    {"resource": "user", "action": "manage", "description": "Full user management"},
    {"resource": "user", "action": "invite", "description": "Invite new users"},
    {"resource": "user", "action": "read", "description": "View user profiles"},
    {"resource": "user", "action": "assign-role", "description": "Assign roles to users"},
    {"resource": "user", "action": "remove", "description": "Remove users"},
    
    # Role permissions
    {"resource": "role", "action": "manage", "description": "Create and modify roles"},
    {"resource": "role", "action": "read", "description": "View role definitions"},
    
    # Document permissions
    {"resource": "document", "action": "upload", "description": "Upload documents"},
    {"resource": "document", "action": "read", "description": "View documents"},
    {"resource": "document", "action": "delete", "description": "Delete documents"},
    
    # Workflow permissions
    {"resource": "workflow", "action": "manage", "description": "Configure workflows"},
    {"resource": "workflow", "action": "execute", "description": "Execute workflow actions"},
    
    # Reporting permissions
    {"resource": "report", "action": "generate", "description": "Generate reports"},
    {"resource": "report", "action": "export", "description": "Export report data"},
    
    # Comment permissions
    {"resource": "comment", "action": "create", "description": "Add comments"},
    {"resource": "comment", "action": "moderate", "description": "Moderate comments"},
]


# Example role assignments
"""
# Account Admin for GMR account
UserRole(
    user_id=john_doe_id,
    role_id=account_admin_role_id,
    account_id=gmr_account_id,
    workspace_id=None,
    project_id=None,
    role_scope='account'
)

# Department Head for Finance Department
UserRole(
    user_id=jane_smith_id,
    role_id=department_head_role_id,
    account_id=gmr_account_id,
    workspace_id=finance_dept_workspace_id,
    project_id=None,
    role_scope='workspace'
)

# Project Approver for specific CapEx project
UserRole(
    user_id=raj_kumar_id,
    role_id=project_approver_role_id,
    account_id=gmr_account_id,
    workspace_id=finance_dept_workspace_id,
    project_id=new_terminal_project_id,
    role_scope='project'
)
"""