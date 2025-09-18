"""
Permission Registry - Centralized permission management

Maintains a registry of all available permissions in the system,
supporting dynamic discovery, registration, and validation.
"""

from typing import Dict, List, Set, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import re
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories import PermissionRepository
from core_platform.entities.core.rbac import Permission
from core_platform.utils.logging import get_logger
from core_platform.exceptions.business import ValidationException, DuplicateResourceException

logger = get_logger(__name__)


class PermissionLevel(Enum):
    """Permission hierarchy levels."""
    SYSTEM = "system"      # Platform-level permissions
    PLATFORM = "platform"  # Cross-domain permissions
    DOMAIN = "domain"      # Domain-specific permissions
    CUSTOM = "custom"      # Account-specific permissions


@dataclass
class PermissionDefinition:
    """
    Definition of a permission in the registry.
    
    Attributes:
        key: Unique permission key (e.g., "proposal.approve")
        name: Human-readable name
        description: Detailed description
        level: Permission level
        category: Category for grouping
        dependencies: Other permissions this depends on
        implies: Permissions this automatically grants
        requires_context: Required context (workspace, resource)
        metadata: Additional metadata
    """
    key: str
    name: str
    description: str
    level: PermissionLevel
    category: str
    dependencies: List[str] = field(default_factory=list)
    implies: List[str] = field(default_factory=list)
    requires_context: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class PermissionRegistry(BaseService):
    """
    Central registry for all system permissions.
    
    Maintains a complete catalog of available permissions,
    their relationships, and validation rules.
    """
    
    # Singleton instance
    _instance: Optional['PermissionRegistry'] = None
    _initialized: bool = False

    def __new__(cls, session: Optional[AsyncSession] = None):
        """Ensure singleton instance."""
        if not cls._instance:
            cls._instance = super().__new__(cls)
            # Initialize instance attributes
            cls._instance._permissions = {}
            cls._instance._categories = {}
            cls._instance._dependencies = {}
            cls._instance._implications = {}
        return cls._instance

    def __init__(self, session: Optional[AsyncSession] = None):
        """Initialize registry (only once)."""
        if not self.__class__._initialized:
            super().__init__(session)
            # Initialize instance storage if not already done
            if not hasattr(self, '_permissions'):
                self._permissions = {}
                self._categories = {}
                self._dependencies = {}
                self._implications = {}
            self._initialize_registry()
            self.__class__._initialized = True
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "PermissionRegistry"
    
    def _initialize_registry(self):
        """Initialize with default system permissions."""
        # System-level permissions
        self._register_system_permissions()
        
        # Platform-level permissions
        self._register_platform_permissions()
        
        # Domain-specific permissions
        self._register_finance_permissions()
        self._register_workflow_permissions()
        self._register_knowledge_permissions()
        self._register_additional_permissions()
        
        logger.info(f"Permission registry initialized with {len(self._permissions)} permissions")
    
    def _register_system_permissions(self):
        """Register system-level permissions."""
        system_perms = [
            PermissionDefinition(
                key="system.admin",
                name="System Administrator",
                description="Full system administration access",
                level=PermissionLevel.SYSTEM,
                category="system",
                implies=["*"]
            ),
            PermissionDefinition(
                key="system.config",
                name="System Configuration",
                description="Manage system configuration",
                level=PermissionLevel.SYSTEM,
                category="system",
                dependencies=["system.admin"]
            ),
            PermissionDefinition(
                key="system.audit",
                name="System Audit",
                description="View system audit logs",
                level=PermissionLevel.SYSTEM,
                category="system"
            ),
        ]
        
        for perm in system_perms:
            self.register(perm)
    
    def _register_platform_permissions(self):
        """Register platform-level permissions."""
        platform_perms = [
            # Account management
            PermissionDefinition(
                key="account.create",
                name="Create Account",
                description="Create new accounts",
                level=PermissionLevel.PLATFORM,
                category="account"
            ),
            PermissionDefinition(
                key="account.read",
                name="View Account",
                description="View account information",
                level=PermissionLevel.PLATFORM,
                category="account"
            ),
            PermissionDefinition(
                key="account.update",
                name="Update Account",
                description="Update account settings",
                level=PermissionLevel.PLATFORM,
                category="account"
            ),
            PermissionDefinition(
                key="account.delete",
                name="Delete Account",
                description="Delete accounts",
                level=PermissionLevel.PLATFORM,
                category="account",
                dependencies=["account.admin"]
            ),
            PermissionDefinition(
                key="account.admin",
                name="Account Administrator",
                description="Full account administration",
                level=PermissionLevel.PLATFORM,
                category="account",
                implies=["account.read", "account.update", "workspace.*", "user.*", "role.*", "department.*"]
            ),
            
            # Department management
            PermissionDefinition(
                key="department.create",
                name="Create Department",
                description="Create new departments",
                level=PermissionLevel.PLATFORM,
                category="department"
            ),
            PermissionDefinition(
                key="department.read",
                name="View Departments",
                description="View department information",
                level=PermissionLevel.PLATFORM,
                category="department"
            ),
            PermissionDefinition(
                key="department.update",
                name="Update Department",
                description="Update department information",
                level=PermissionLevel.PLATFORM,
                category="department"
            ),
            PermissionDefinition(
                key="department.delete",
                name="Delete Department",
                description="Delete departments",
                level=PermissionLevel.PLATFORM,
                category="department"
            ),
            PermissionDefinition(
                key="department.admin",
                name="Department Administrator",
                description="Full department management",
                level=PermissionLevel.PLATFORM,
                category="department",
                implies=["department.read", "department.create", "department.update", "department.delete"]
            ),
            
            # User management
            PermissionDefinition(
                key="user.create",
                name="Create User",
                description="Create new users",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            PermissionDefinition(
                key="user.read",
                name="View Users",
                description="View user information",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            PermissionDefinition(
                key="user.update",
                name="Update User",
                description="Update user profiles",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            PermissionDefinition(
                key="user.delete",
                name="Delete User",
                description="Delete users",
                level=PermissionLevel.PLATFORM,
                category="user",
                dependencies=["user.admin"]
            ),
            PermissionDefinition(
                key="user.admin",
                name="User Administrator",
                description="Full user management",
                level=PermissionLevel.PLATFORM,
                category="user",
                implies=["user.read", "user.create", "user.update", "user.delete", "user.roles.*", "user.activity.read", "role.assign"]
            ),
            
            # User nested permissions
            PermissionDefinition(
                key="user.roles.create",
                name="Assign User Roles",
                description="Assign roles to users",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            PermissionDefinition(
                key="user.roles.read",
                name="View User Roles",
                description="View user roles",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            PermissionDefinition(
                key="user.roles.update",
                name="Update User Roles",
                description="Update user role assignments",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            PermissionDefinition(
                key="user.roles.delete",
                name="Remove User Roles",
                description="Remove roles from users",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            PermissionDefinition(
                key="user.activity.read",
                name="View User Activity",
                description="View user activity logs",
                level=PermissionLevel.PLATFORM,
                category="user"
            ),
            
            # Role management
            PermissionDefinition(
                key="role.create",
                name="Create Role",
                description="Create custom roles",
                level=PermissionLevel.PLATFORM,
                category="role"
            ),
            PermissionDefinition(
                key="role.read",
                name="View Roles",
                description="View role information",
                level=PermissionLevel.PLATFORM,
                category="role"
            ),
            PermissionDefinition(
                key="role.update",
                name="Update Role",
                description="Modify role permissions",
                level=PermissionLevel.PLATFORM,
                category="role"
            ),
            PermissionDefinition(
                key="role.delete",
                name="Delete Role",
                description="Delete custom roles",
                level=PermissionLevel.PLATFORM,
                category="role"
            ),
            PermissionDefinition(
                key="role.assign",
                name="Assign Roles",
                description="Assign roles to users",
                level=PermissionLevel.PLATFORM,
                category="role"
            ),
            PermissionDefinition(
                key="role.admin",
                name="Role Administrator",
                description="Full role management",
                level=PermissionLevel.PLATFORM,
                category="role",
                implies=["role.create", "role.read", "role.update", "role.delete", "role.assign"]
            ),
            
            # Workspace management
            PermissionDefinition(
                key="workspace.create",
                name="Create Workspace",
                description="Create new workspaces",
                level=PermissionLevel.PLATFORM,
                category="workspace"
            ),
            PermissionDefinition(
                key="workspace.read",
                name="View Workspace",
                description="View workspace information",
                level=PermissionLevel.PLATFORM,
                category="workspace"
            ),
            PermissionDefinition(
                key="workspace.update",
                name="Update Workspace",
                description="Update workspace settings",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.delete",
                name="Delete Workspace",
                description="Delete workspaces",
                level=PermissionLevel.PLATFORM,
                category="workspace"
            ),
            PermissionDefinition(
                key="workspace.admin",
                name="Workspace Administrator",
                description="Full workspace administration",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                implies=["workspace.read", "workspace.update", "workspace.invite", "workspace.members.*", "workspace.settings.*"],
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.invite",
                name="Invite to Workspace",
                description="Invite users to workspace",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            
            # Workspace nested permissions
            PermissionDefinition(
                key="workspace.members.create",
                name="Add Workspace Members",
                description="Add members to workspace",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.members.read",
                name="View Workspace Members",
                description="View workspace members",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.members.update",
                name="Update Workspace Members",
                description="Update member roles in workspace",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.members.delete",
                name="Remove Workspace Members",
                description="Remove members from workspace",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.settings.read",
                name="View Workspace Settings",
                description="View workspace settings",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.settings.update",
                name="Update Workspace Settings",
                description="Update workspace settings",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workspace.activity.read",
                name="View Workspace Activity",
                description="View workspace activity logs",
                level=PermissionLevel.PLATFORM,
                category="workspace",
                requires_context=["workspace"]
            ),
        ]
        
        for perm in platform_perms:
            self.register(perm)
    
    def _register_finance_permissions(self):
        """Register finance domain permissions."""
        finance_perms = [
            # Capital Expenditure - Proposals
            PermissionDefinition(
                key="capex.proposal.create",
                name="Create Proposal",
                description="Create CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.proposal.read",
                name="View Proposals",
                description="View CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.proposal.read_assigned",
                name="View Assigned Proposals",
                description="View proposals assigned to user",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.proposal.update",
                name="Update Proposal",
                description="Edit CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.proposal.update_own",
                name="Update Own Proposals",
                description="Edit own CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.proposal.submit",
                name="Submit Proposal",
                description="Submit CapEx proposals for approval",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.proposal.delete",
                name="Delete Proposal",
                description="Delete CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                dependencies=["capex.proposal.admin"]
            ),
            PermissionDefinition(
                key="capex.proposal.approve",
                name="Approve Proposal",
                description="Approve CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.proposal.reject",
                name="Reject Proposal",
                description="Reject CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.approval.hold",
                name="Hold Approval",
                description="Hold CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.approval.release",
                name="Release Approval",
                description="Release CapEx proposals",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.proposal.admin",
                name="Proposal Administrator",
                description="Full proposal management",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                implies=["capex.proposal.create", "capex.proposal.read", "capex.proposal.update", "capex.proposal.delete", "capex.approval.approve", "capex.approval.reject", "capex.approval.hold", "capex.approval.release", "capex.proposal.submit"]
            ),
            
            # Capital Expenditure - General
            PermissionDefinition(
                key="capex.read",
                name="View CAPEX Data",
                description="View CAPEX data and reports",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.admin",
                name="CAPEX Administrator",
                description="Full CAPEX administration",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                implies=[
                    "capex.read",
                    "capex.project.create", "capex.project.read", "capex.project.update",
                    "capex.proposal.create", "capex.proposal.read", "capex.proposal.update", "capex.proposal.delete",
                    "capex.proposal.submit", "capex.proposal.approve", "capex.proposal.reject", "capex.approval.hold", "capex.approval.release"
                ]
            ),
            
            # Capital Expenditure - Projects
            PermissionDefinition(
                key="capex.project.create",
                name="Create CAPEX Project",
                description="Create CAPEX projects",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.project.read",
                name="View CAPEX Projects",
                description="View CAPEX project details",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.project.update",
                name="Update CAPEX Project",
                description="Update CAPEX project details",
                level=PermissionLevel.DOMAIN,
                category="finance.capex",
                requires_context=["workspace", "resource"]
            ),
            
            # Annual Operating Plan
            PermissionDefinition(
                key="capex.project.create",
                name="Create AOP",
                description="Create AOP entries",
                level=PermissionLevel.DOMAIN,
                category="finance.aop",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.project.upload",
                name="Upload AOP",
                description="Upload AOP data",
                level=PermissionLevel.DOMAIN,
                category="finance.aop",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.project.read",
                name="View AOP",
                description="View AOP data",
                level=PermissionLevel.DOMAIN,
                category="finance.aop",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.project.update",
                name="Update AOP",
                description="Modify AOP data",
                level=PermissionLevel.DOMAIN,
                category="finance.aop",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.project.delete",
                name="Delete AOP",
                description="Delete AOP data",
                level=PermissionLevel.DOMAIN,
                category="finance.aop",
                dependencies=["capex.project.admin"]
            ),
            PermissionDefinition(
                key="capex.project.admin",
                name="AOP Administrator",
                description="Full AOP management",
                level=PermissionLevel.DOMAIN,
                category="finance.aop",
                implies=["capex.project.create", "capex.project.upload", "capex.project.read", "capex.project.update", "capex.project.delete"]
            ),

            # Approval Management
            PermissionDefinition(
                key="capex.approval.create",
                name="Create Approval",
                description="Create approval requests",
                level=PermissionLevel.DOMAIN,
                category="finance.approval",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.approval.read",
                name="View Approvals",
                description="View approval requests",
                level=PermissionLevel.DOMAIN,
                category="finance.approval",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.approval.update",
                name="Update Approval",
                description="Update approval requests",
                level=PermissionLevel.DOMAIN,
                category="finance.approval",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.approval.delete",
                name="Delete Approval",
                description="Delete approval requests",
                level=PermissionLevel.DOMAIN,
                category="finance.approval",
                dependencies=["capex.approval.admin"]
            ),
            PermissionDefinition(
                key="capex.approval.approve",
                name="Approve Request",
                description="Approve requests",
                level=PermissionLevel.DOMAIN,
                category="finance.approval",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.approval.reject",
                name="Reject Request",
                description="Reject requests",
                level=PermissionLevel.DOMAIN,
                category="finance.approval",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.approval.admin",
                name="Approval Administrator",
                description="Full approval management",
                level=PermissionLevel.DOMAIN,
                category="finance.approval",
                implies=["capex.approval.create", "capex.approval.read", "capex.approval.update", "capex.approval.delete", "capex.approval.approve", "capex.approval.reject"]
            ),

            # Attachment Management
            PermissionDefinition(
                key="capex.attachment.create",
                name="Create Attachment",
                description="Upload attachments",
                level=PermissionLevel.DOMAIN,
                category="finance.attachment",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.attachment.read",
                name="View Attachments",
                description="View and download attachments",
                level=PermissionLevel.DOMAIN,
                category="finance.attachment",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.attachment.update",
                name="Update Attachment",
                description="Update attachment metadata",
                level=PermissionLevel.DOMAIN,
                category="finance.attachment",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.attachment.delete",
                name="Delete Attachment",
                description="Delete attachments",
                level=PermissionLevel.DOMAIN,
                category="finance.attachment",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.attachment.admin",
                name="Attachment Administrator",
                description="Full attachment management",
                level=PermissionLevel.DOMAIN,
                category="finance.attachment",
                implies=["capex.attachment.create", "capex.attachment.read", "capex.attachment.update", "capex.attachment.delete"]
            ),
        ]
        
        for perm in finance_perms:
            self.register(perm)
    
    def _register_workflow_permissions(self):
        """Register workflow domain permissions."""
        workflow_perms = [
            PermissionDefinition(
                key="workflow.create",
                name="Create Workflow",
                description="Create workflow definitions",
                level=PermissionLevel.DOMAIN,
                category="workflow"
            ),
            PermissionDefinition(
                key="workflow.read",
                name="View Workflows",
                description="View workflow definitions",
                level=PermissionLevel.DOMAIN,
                category="workflow"
            ),
            PermissionDefinition(
                key="workflow.execute",
                name="Execute Workflow",
                description="Start workflow instances",
                level=PermissionLevel.DOMAIN,
                category="workflow",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="workflow.approve",
                name="Approve in Workflow",
                description="Approve workflow steps",
                level=PermissionLevel.DOMAIN,
                category="workflow",
                requires_context=["resource"]
            ),
            PermissionDefinition(
                key="workflow.admin",
                name="Workflow Administrator",
                description="Full workflow management",
                level=PermissionLevel.DOMAIN,
                category="workflow",
                implies=["workflow.create", "workflow.read", "workflow.execute", "workflow.approve"]
            ),
        ]
        
        for perm in workflow_perms:
            self.register(perm)
    
    def _register_knowledge_permissions(self):
        """Register knowledge management permissions."""
        knowledge_perms = [
            PermissionDefinition(
                key="knowledge.create",
                name="Create Knowledge Items",
                description="Create knowledge base articles",
                level=PermissionLevel.DOMAIN,
                category="knowledge",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="knowledge.read",
                name="View Knowledge Base",
                description="View knowledge articles",
                level=PermissionLevel.DOMAIN,
                category="knowledge",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="knowledge.update",
                name="Update Knowledge Items",
                description="Edit knowledge articles",
                level=PermissionLevel.DOMAIN,
                category="knowledge",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="knowledge.delete",
                name="Delete Knowledge Items",
                description="Remove knowledge articles",
                level=PermissionLevel.DOMAIN,
                category="knowledge",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="knowledge.publish",
                name="Publish Knowledge",
                description="Publish articles to knowledge base",
                level=PermissionLevel.DOMAIN,
                category="knowledge",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="knowledge.review",
                name="Review Knowledge",
                description="Review and approve knowledge content",
                level=PermissionLevel.DOMAIN,
                category="knowledge",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="knowledge.admin",
                name="Knowledge Administrator",
                description="Full knowledge management",
                level=PermissionLevel.DOMAIN,
                category="knowledge",
                implies=["knowledge.create", "knowledge.read", "knowledge.update", "knowledge.delete", "knowledge.publish", "knowledge.review"]
            ),
        ]
        
        for perm in knowledge_perms:
            self.register(perm)
    
    def _register_additional_permissions(self):
        """Register additional entity-specific permissions."""
        additional_perms = [
            # Membership permissions
            PermissionDefinition(
                key="membership.create",
                name="Add Members",
                description="Add users to account or workspace",
                level=PermissionLevel.PLATFORM,
                category="membership"
            ),
            PermissionDefinition(
                key="membership.read",
                name="View Memberships",
                description="View membership information",
                level=PermissionLevel.PLATFORM,
                category="membership"
            ),
            PermissionDefinition(
                key="membership.update",
                name="Update Memberships",
                description="Modify membership roles",
                level=PermissionLevel.PLATFORM,
                category="membership"
            ),
            PermissionDefinition(
                key="membership.delete",
                name="Remove Members",
                description="Remove users from account or workspace",
                level=PermissionLevel.PLATFORM,
                category="membership"
            ),
            PermissionDefinition(
                key="membership.admin",
                name="Membership Administrator",
                description="Full membership management",
                level=PermissionLevel.PLATFORM,
                category="membership",
                implies=["membership.create", "membership.read", "membership.update", "membership.delete"]
            ),
            
            # Budget permissions
            PermissionDefinition(
                key="budget.create",
                name="Create Budgets",
                description="Create budget allocations",
                level=PermissionLevel.DOMAIN,
                category="finance.budget",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="budget.read",
                name="View Budgets",
                description="View budget information",
                level=PermissionLevel.DOMAIN,
                category="finance.budget",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="budget.update",
                name="Update Budgets",
                description="Modify budget allocations",
                level=PermissionLevel.DOMAIN,
                category="finance.budget",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="budget.delete",
                name="Delete Budgets",
                description="Remove budget allocations",
                level=PermissionLevel.DOMAIN,
                category="finance.budget",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="budget.approve",
                name="Approve Budgets",
                description="Approve budget changes",
                level=PermissionLevel.DOMAIN,
                category="finance.budget",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="budget.admin",
                name="Budget Administrator",
                description="Full budget management",
                level=PermissionLevel.DOMAIN,
                category="finance.budget",
                implies=["budget.create", "budget.read", "budget.update", "budget.delete", "budget.approve"]
            ),
            
            # Attachment permissions
            PermissionDefinition(
                key="capex.attachment.upload",
                name="Upload Attachments",
                description="Upload files and documents",
                level=PermissionLevel.PLATFORM,
                category="attachment",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.attachment.read",
                name="View Attachments",
                description="View attached files",
                level=PermissionLevel.PLATFORM,
                category="attachment",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="capex.attachment.delete",
                name="Delete Attachments",
                description="Remove attached files",
                level=PermissionLevel.PLATFORM,
                category="attachment",
                requires_context=["workspace", "resource"]
            ),
            PermissionDefinition(
                key="capex.attachment.admin",
                name="Attachment Administrator",
                description="Full attachment management",
                level=PermissionLevel.PLATFORM,
                category="attachment",
                implies=["capex.attachment.upload", "capex.attachment.read", "capex.attachment.delete"]
            ),
            
            # Audit permissions
            PermissionDefinition(
                key="audit.read",
                name="View Audit Logs",
                description="View audit trail and logs",
                level=PermissionLevel.PLATFORM,
                category="audit"
            ),
            PermissionDefinition(
                key="audit.export",
                name="Export Audit Data",
                description="Export audit logs and reports",
                level=PermissionLevel.PLATFORM,
                category="audit"
            ),
            PermissionDefinition(
                key="audit.admin",
                name="Audit Administrator",
                description="Full audit management",
                level=PermissionLevel.PLATFORM,
                category="audit",
                implies=["audit.read", "audit.export"]
            ),
            
            # Threshold permissions
            PermissionDefinition(
                key="threshold.create",
                name="Create Thresholds",
                description="Create approval thresholds",
                level=PermissionLevel.DOMAIN,
                category="finance.threshold",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="threshold.read",
                name="View Thresholds",
                description="View approval thresholds",
                level=PermissionLevel.DOMAIN,
                category="finance.threshold",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="threshold.update",
                name="Update Thresholds",
                description="Modify approval thresholds",
                level=PermissionLevel.DOMAIN,
                category="finance.threshold",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="threshold.delete",
                name="Delete Thresholds",
                description="Remove approval thresholds",
                level=PermissionLevel.DOMAIN,
                category="finance.threshold",
                requires_context=["workspace"]
            ),
            PermissionDefinition(
                key="threshold.admin",
                name="Threshold Administrator",
                description="Full threshold management",
                level=PermissionLevel.DOMAIN,
                category="finance.threshold",
                implies=["threshold.create", "threshold.read", "threshold.update", "threshold.delete"]
            ),
            
            # Telemetry permissions
            PermissionDefinition(
                key="telemetry.read",
                name="View Telemetry",
                description="View usage data and metrics",
                level=PermissionLevel.PLATFORM,
                category="telemetry"
            ),
            PermissionDefinition(
                key="telemetry.export",
                name="Export Telemetry",
                description="Export usage metrics",
                level=PermissionLevel.PLATFORM,
                category="telemetry"
            ),
            PermissionDefinition(
                key="telemetry.admin",
                name="Telemetry Administrator",
                description="Full telemetry access",
                level=PermissionLevel.PLATFORM,
                category="telemetry",
                implies=["telemetry.read", "telemetry.export"]
            ),
        ]
        
        for perm in additional_perms:
            self.register(perm)
    
    # ---------- Registration Methods ----------
    
    def register(self, definition: PermissionDefinition) -> None:
        """
        Register a permission in the registry.
        
        Args:
            definition: Permission definition to register
        """
        if definition.key in self._permissions:
            logger.warning(f"Permission {definition.key} already registered, updating")
        
        self._permissions[definition.key] = definition
        
        # Update category index
        if definition.category not in self._categories:
            self._categories[definition.category] = []
        if definition.key not in self._categories[definition.category]:
            self._categories[definition.category].append(definition.key)
        
        # Update dependency graph
        if definition.dependencies:
            self._dependencies[definition.key] = set(definition.dependencies)
        
        # Update implication graph
        if definition.implies:
            self._implications[definition.key] = set(definition.implies)
    
    def register_batch(self, definitions: List[PermissionDefinition]) -> None:
        """
        Register multiple permissions at once.
        
        Args:
            definitions: List of permission definitions
        """
        for definition in definitions:
            self.register(definition)
    
    # ---------- Query Methods ----------
    
    def get(self, key: str) -> Optional[PermissionDefinition]:
        """Get a permission definition by key."""
        return self._permissions.get(key)
    
    def exists(self, key: str) -> bool:
        """Check if a permission exists in the registry."""
        return key in self._permissions
    
    def list_all(self) -> List[PermissionDefinition]:
        """List all registered permissions."""
        return list(self._permissions.values())
    
    def list_by_category(self, category: str) -> List[PermissionDefinition]:
        """List permissions in a category."""
        keys = self._categories.get(category, [])
        return [self._permissions[key] for key in keys if key in self._permissions]
    
    def list_by_level(self, level: PermissionLevel) -> List[PermissionDefinition]:
        """List permissions by level."""
        return [p for p in self._permissions.values() if p.level == level]
    
    def get_categories(self) -> List[str]:
        """Get all permission categories."""
        return list(self._categories.keys())
    
    # ---------- Dependency Resolution ----------
    
    def get_dependencies(self, key: str, recursive: bool = True) -> Set[str]:
        """
        Get all dependencies for a permission.
        
        Args:
            key: Permission key
            recursive: Include transitive dependencies
            
        Returns:
            Set of dependency permission keys
        """
        if key not in self._permissions:
            return set()
        
        if not recursive:
            return self._dependencies.get(key, set())
        
        # Resolve transitive dependencies
        resolved = set()
        to_process = [key]
        
        while to_process:
            current = to_process.pop()
            if current in resolved:
                continue
            
            resolved.add(current)
            deps = self._dependencies.get(current, set())
            to_process.extend(deps - resolved)
        
        resolved.remove(key)  # Don't include self
        return resolved
    
    def get_implications(self, key: str, recursive: bool = True) -> Set[str]:
        """
        Get all permissions implied by this permission.
        
        Args:
            key: Permission key
            recursive: Include transitive implications
            
        Returns:
            Set of implied permission keys
        """
        if key not in self._permissions:
            return set()
        
        if not recursive:
            return self._implications.get(key, set())
        
        # Resolve transitive implications
        resolved = set()
        to_process = [key]
        
        while to_process:
            current = to_process.pop()
            if current in resolved:
                continue
            
            resolved.add(current)
            
            # Handle wildcards
            implications = self._implications.get(current, set())
            for impl in implications:
                if impl == "*":
                    # Grant all permissions
                    resolved.update(self._permissions.keys())
                elif impl.endswith(".*"):
                    # Grant all in category
                    prefix = impl[:-2]
                    resolved.update(
                        k for k in self._permissions.keys()
                        if k.startswith(prefix + ".")
                    )
                else:
                    to_process.append(impl)
        
        resolved.remove(key)  # Don't include self
        return resolved
    
    # ---------- Validation ----------
    
    def validate_key(self, key: str) -> bool:
        """
        Validate a permission key format.
        
        Args:
            key: Permission key to validate
            
        Returns:
            True if valid format
        """
        # Allow wildcards
        if key == "*" or key.endswith(".*"):
            return True
        
        # Check format: category.action
        pattern = r"^[a-z]+(\.[a-z]+)+$"
        return bool(re.match(pattern, key))
    
    def validate_dependencies(self) -> List[str]:
        """
        Validate all dependency relationships.
        
        Returns:
            List of validation errors
        """
        errors = []
        
        for key, deps in self._dependencies.items():
            for dep in deps:
                if dep not in self._permissions and not dep.endswith(".*"):
                    errors.append(f"Permission '{key}' depends on undefined '{dep}'")
        
        for key, impls in self._implications.items():
            for impl in impls:
                if impl != "*" and not impl.endswith(".*") and impl not in self._permissions:
                    errors.append(f"Permission '{key}' implies undefined '{impl}'")
        
        return errors
    
    # ---------- Database Sync ----------
    
    async def sync_to_database(self, session: AsyncSession) -> ServiceResult[Dict[str, Any]]:
        """
        Synchronize registry with database.
        
        Creates missing permissions and updates existing ones.
        
        Args:
            session: Database session
            
        Returns:
            ServiceResult with sync results
        """
        try:
            perm_repo = PermissionRepository(session)
            
            created = []
            updated = []
            errors = []
            
            for definition in self._permissions.values():
                try:
                    # Check if exists
                    existing = await perm_repo.get_by_key(definition.key)
                    
                    if existing:
                        # Update if description changed
                        if existing.description != definition.description:
                            existing.description = definition.description
                            existing.category = definition.category
                            updated.append(definition.key)
                    else:
                        # Create new
                        permission = Permission(
                            key=definition.key,
                            description=definition.description,
                            category=definition.category,
                            is_system_permission=(definition.level == PermissionLevel.SYSTEM)
                        )
                        session.add(permission)
                        created.append(definition.key)
                
                except Exception as e:
                    errors.append(f"Error syncing {definition.key}: {e}")
            
            await session.commit()
            
            return ServiceResult.success_result(
                message=f"Synced permissions: {len(created)} created, {len(updated)} updated",
                data={
                    "created": created,
                    "updated": updated,
                    "errors": errors,
                    "total_in_registry": len(self._permissions)
                }
            )
            
        except Exception as e:
            logger.error(f"Error syncing permissions to database: {e}", exc_info=True)
            await session.rollback()
            return ServiceResult.error_result(
                message="Failed to sync permissions",
                errors=[str(e)]
            )


# Global registry instance
registry = PermissionRegistry()