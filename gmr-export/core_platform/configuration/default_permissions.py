"""
Default Permissions for Authenticated Users

These permissions are granted to ALL authenticated users by default,
without requiring explicit role assignment.

Philosophy:
- Read access to organizational structure should be default
- Users should be able to navigate and understand the system
- Security comes from workspace/product scoping, not account-level read restrictions
- Write operations require explicit permissions through roles

Use Case:
- Internal organization (GMR Group) where employees should see org structure
- Better UX - no "Access Denied" for basic navigation
- Simpler role management - only assign roles for elevated permissions
"""

from typing import List

# ============================================================================
# Default Read Permissions for All Authenticated Users
# ============================================================================

DEFAULT_AUTHENTICATED_PERMISSIONS: List[str] = [
    # Account Structure - Basic visibility
    "account.read",              # View account information (name, type, basic settings)

    # Workspace Management - Discovery (displayed as Business Units in UI)
    "workspace.read",            # View list of workspaces in the account

    # User Directory - Collaboration
    "user.read",                 # View user directory (name, email, basic info)

    # Role Information - Transparency
    "role.read",                 # View available roles and their descriptions

    # Permission Catalog - Understanding
    "permission.read",           # View permission catalog (what permissions exist)

    # Audit Trail - Own actions
    "audit.read.own",           # View own audit trail and actions

    # Playbook Knowledge - Discovery (read access to all playbook knowledge for navigation)
    "capex.knowledge.read",      # View CapEx guides and templates
    "budget.knowledge.read",     # View budget policies and procedures
    "field.knowledge.read",      # View field operation procedures and manuals
]

# ============================================================================
# Restricted Read Permissions - Require Explicit Role Assignment
# ============================================================================

RESTRICTED_READ_PERMISSIONS: List[str] = [
    # Sensitive User Data
    "user.salary.read",          # View salary information
    "user.performance.read",     # View performance reviews
    "user.sensitive.read",       # View sensitive user data

    # Financial Data
    "budget.approvals.read",     # View budget allocations
    "financial.report.read",     # View financial reports

    # Audit Trail - Others
    "audit.read",                # View all audit logs (admin only)
    "audit.export",              # Export audit logs

    # System Configuration
    "system.config.read",        # View system configuration
    "integration.credentials.read",  # View API keys/credentials
]

# ============================================================================
# Permission Categories
# ============================================================================

def get_permission_category(permission: str) -> str:
    """
    Categorize a permission for UI display and filtering.

    Args:
        permission: Permission key (e.g., "user.read")

    Returns:
        Category name
    """
    if permission in DEFAULT_AUTHENTICATED_PERMISSIONS:
        return "default"
    elif permission in RESTRICTED_READ_PERMISSIONS:
        return "restricted_read"
    elif ".create" in permission or ".update" in permission or ".delete" in permission:
        return "write"
    elif ".approve" in permission or ".reject" in permission:
        return "approval"
    elif ".admin" in permission or ".manage" in permission:
        return "admin"
    elif ".read" in permission or ".view" in permission:
        return "read"
    else:
        return "other"


def is_default_permission(permission: str) -> bool:
    """
    Check if a permission is granted by default to authenticated users.

    Args:
        permission: Permission key

    Returns:
        True if this is a default permission
    """
    return permission in DEFAULT_AUTHENTICATED_PERMISSIONS


def get_default_permissions() -> List[str]:
    """
    Get list of all default permissions for authenticated users.

    Returns:
        List of permission keys
    """
    return DEFAULT_AUTHENTICATED_PERMISSIONS.copy()


def get_restricted_permissions() -> List[str]:
    """
    Get list of restricted read permissions requiring explicit assignment.

    Returns:
        List of permission keys
    """
    return RESTRICTED_READ_PERMISSIONS.copy()


# ============================================================================
# Permission Descriptions
# ============================================================================

PERMISSION_DESCRIPTIONS = {
    # Default Permissions
    "account.read": "View account information and basic settings",
    "workspace.read": "View list of workspaces (business units) and their basic information",
    "department.read": "View department hierarchy and organizational structure",
    "user.read": "View user directory with basic contact information",
    "role.read": "View available roles and their descriptions",
    "permission.read": "View permission catalog and understand system capabilities",
    "audit.read.own": "View your own activity history and audit trail",
    "capex.knowledge.read": "View CapEx guides, templates, and procedures",
    "budget.knowledge.read": "View budget policies and procedures",
    "field.knowledge.read": "View field operation procedures and manuals",

    # Restricted Permissions
    "user.salary.read": "View salary and compensation information",
    "user.performance.read": "View performance reviews and ratings",
    "user.sensitive.read": "View sensitive personal information",
    "budget.approvals.read": "View budget allocations and financial planning",
    "financial.report.read": "View financial reports and analytics",
    "audit.read": "View all audit logs across the account",
    "audit.export": "Export audit logs for compliance",
    "system.config.read": "View system configuration and settings",
    "integration.credentials.read": "View API keys and integration credentials",
}


def get_permission_description(permission: str) -> str:
    """
    Get human-readable description for a permission.

    Args:
        permission: Permission key

    Returns:
        Description string
    """
    return PERMISSION_DESCRIPTIONS.get(
        permission,
        f"Permission: {permission}"
    )

