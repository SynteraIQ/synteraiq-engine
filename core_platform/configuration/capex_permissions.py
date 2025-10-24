"""
CapEx Module Permission Constants

Centralized permission definitions for the CapEx module.
These permissions are used by the PermissionChecker dependency in API endpoints.

Usage:
    from core_platform.configuration.capex_permissions import CapExPermissions
    from api_gateway.middleware.authorization import PermissionChecker

    @router.post("/proposals")
    async def create_proposal(
        _: bool = Depends(PermissionChecker(CapExPermissions.PROPOSAL_CREATE)),
        ...
    ):
        pass
"""


class CapExPermissions:
    """
    CapEx Module Permission Constants

    Permission Naming Convention:
    - Format: "capex.<entity>.<action>"
    - Entity: proposal, approval, project, budget
    - Action: read, create, update, delete, submit, approve, export, import, etc.
    """

    # ============================================================================
    # Proposal Permissions
    # ============================================================================
    PROPOSAL_READ = "capex.proposal.read"
    PROPOSAL_CREATE = "capex.proposal.create"
    PROPOSAL_UPDATE = "capex.proposal.update"
    PROPOSAL_DELETE = "capex.proposal.delete"
    PROPOSAL_SUBMIT = "capex.proposal.submit"
    PROPOSAL_DELEGATE = "capex.proposal.delegate"

    # ============================================================================
    # Approval Permissions
    # ============================================================================
    APPROVAL_READ = "capex.approval.read"
    APPROVAL_APPROVE = "capex.approval.approve"  # Also used for reject
    APPROVAL_ADMIN = "capex.approval.admin"
    APPROVAL_ANALYTICS = "capex.approval.analytics"

    # ============================================================================
    # AOP Project Permissions
    # ============================================================================
    PROJECT_READ = "capex.project.read"
    PROJECT_CREATE = "capex.project.create"
    PROJECT_UPDATE = "capex.project.update"
    PROJECT_DELETE = "capex.project.delete"
    PROJECT_IMPORT = "capex.project.import"
    PROJECT_EXPORT = "capex.project.export"
    PROJECT_UPLOAD = "capex.project.upload"  # Legacy alias for create

    # ============================================================================
    # Budget Permissions
    # ============================================================================
    BUDGET_READ = "capex.budget.read"
    BUDGET_MANAGE = "capex.budget.manage"

    # ============================================================================
    # Module-Level Permissions
    # ============================================================================
    MODULE_ADMIN = "capex.*"  # Full CapEx module access

    # ============================================================================
    # Permission Groups for Role Assignment
    # ============================================================================

    @classmethod
    def get_initiator_permissions(cls) -> list[str]:
        """
        Permissions for proposal initiators (e.g., Department Engineers)

        Can create and manage their own proposals but cannot approve.
        """
        return [
            cls.PROPOSAL_READ,
            cls.PROPOSAL_CREATE,
            cls.PROPOSAL_UPDATE,
            cls.PROPOSAL_SUBMIT,
            cls.PROJECT_READ,
            cls.BUDGET_READ,
        ]

    @classmethod
    def get_approver_permissions(cls) -> list[str]:
        """
        Permissions for approvers (e.g., Department Heads, CFO)

        Can review and approve proposals assigned to them.
        """
        return [
            cls.PROPOSAL_READ,
            cls.APPROVAL_READ,
            cls.APPROVAL_APPROVE,
            cls.PROJECT_READ,
            cls.BUDGET_READ,
        ]

    @classmethod
    def get_admin_permissions(cls) -> list[str]:
        """
        Permissions for CapEx administrators

        Full access to manage all CapEx operations.
        """
        return [
            cls.PROPOSAL_READ,
            cls.PROPOSAL_CREATE,
            cls.PROPOSAL_UPDATE,
            cls.PROPOSAL_DELETE,
            cls.PROPOSAL_SUBMIT,
            cls.PROPOSAL_DELEGATE,
            cls.APPROVAL_READ,
            cls.APPROVAL_APPROVE,
            cls.APPROVAL_ADMIN,
            cls.APPROVAL_ANALYTICS,
            cls.PROJECT_READ,
            cls.PROJECT_CREATE,
            cls.PROJECT_UPDATE,
            cls.PROJECT_DELETE,
            cls.PROJECT_IMPORT,
            cls.PROJECT_EXPORT,
            cls.PROJECT_UPLOAD,
            cls.BUDGET_READ,
            cls.BUDGET_MANAGE,
        ]

    @classmethod
    def get_viewer_permissions(cls) -> list[str]:
        """
        Permissions for read-only viewers

        Can view proposals and reports but cannot modify.
        """
        return [
            cls.PROPOSAL_READ,
            cls.APPROVAL_READ,
            cls.PROJECT_READ,
            cls.BUDGET_READ,
        ]

    @classmethod
    def get_all_permissions(cls) -> list[str]:
        """
        Get all defined CapEx permissions

        Useful for permission management and validation.
        """
        return [
            # Proposals
            cls.PROPOSAL_READ,
            cls.PROPOSAL_CREATE,
            cls.PROPOSAL_UPDATE,
            cls.PROPOSAL_DELETE,
            cls.PROPOSAL_SUBMIT,
            cls.PROPOSAL_DELEGATE,
            # Approvals
            cls.APPROVAL_READ,
            cls.APPROVAL_APPROVE,
            cls.APPROVAL_ADMIN,
            cls.APPROVAL_ANALYTICS,
            # Projects
            cls.PROJECT_READ,
            cls.PROJECT_CREATE,
            cls.PROJECT_UPDATE,
            cls.PROJECT_DELETE,
            cls.PROJECT_IMPORT,
            cls.PROJECT_EXPORT,
            cls.PROJECT_UPLOAD,
            # Budget
            cls.BUDGET_READ,
            cls.BUDGET_MANAGE,
            # Module
            cls.MODULE_ADMIN,
        ]

    @classmethod
    def validate_permission(cls, permission: str) -> bool:
        """
        Validate if a permission string is valid

        Args:
            permission: Permission string to validate

        Returns:
            True if valid, False otherwise
        """
        all_perms = cls.get_all_permissions()
        return permission in all_perms or permission.startswith("capex.")


# ============================================================================
# Permission Descriptions for Documentation
# ============================================================================
PERMISSION_DESCRIPTIONS = {
    CapExPermissions.PROPOSAL_READ: "View CapEx proposals and details",
    CapExPermissions.PROPOSAL_CREATE: "Create new CapEx proposals",
    CapExPermissions.PROPOSAL_UPDATE: "Edit existing CapEx proposals",
    CapExPermissions.PROPOSAL_DELETE: "Delete CapEx proposals",
    CapExPermissions.PROPOSAL_SUBMIT: "Submit proposals for approval",
    CapExPermissions.PROPOSAL_DELEGATE: "Delegate approval to another user",

    CapExPermissions.APPROVAL_READ: "View approval requests and history",
    CapExPermissions.APPROVAL_APPROVE: "Approve or reject proposals",
    CapExPermissions.APPROVAL_ADMIN: "Manage approval workflows and matrices",
    CapExPermissions.APPROVAL_ANALYTICS: "View approval analytics and metrics",

    CapExPermissions.PROJECT_READ: "View AOP projects",
    CapExPermissions.PROJECT_CREATE: "Create new AOP projects",
    CapExPermissions.PROJECT_UPDATE: "Edit AOP projects",
    CapExPermissions.PROJECT_DELETE: "Delete AOP projects",
    CapExPermissions.PROJECT_IMPORT: "Import AOP projects from files",
    CapExPermissions.PROJECT_EXPORT: "Export AOP project data",
    CapExPermissions.PROJECT_UPLOAD: "Upload AOP project files",

    CapExPermissions.BUDGET_READ: "View budget information",
    CapExPermissions.BUDGET_MANAGE: "Manage budget allocations",

    CapExPermissions.MODULE_ADMIN: "Full administrative access to CapEx module",
}


def get_permission_description(permission: str) -> str:
    """
    Get human-readable description for a permission

    Args:
        permission: Permission key

    Returns:
        Description string or the permission key if not found
    """
    return PERMISSION_DESCRIPTIONS.get(permission, permission)
