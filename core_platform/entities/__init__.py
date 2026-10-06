"""
Entity module for SynteraIQ platform.

Provides base classes, mixins, and entity definitions.
"""

from .base import Base, BaseEntity, MinimalEntity
from .enums import (
    AccountType, AccountStatus, UserStatus, Currency, validate_enum,
    # KnowledgeIQ enums
    KnowledgeItemType, KnowledgeItemStatus, KnowledgeItemSource, KnowledgeItemVisibility,
    ContentBlobKind, DocumentType, Domain, ProcessKind, ContactRole,
    ReviewDecision, ReviewStatus, QueryFeedback
)

# Core entities
from .core.account import Account
from .core.user import User
from .core.oauth_identity import OAuthIdentity
from .core.family_saved_place import FamilySavedPlace
from .core.family_invitation import FamilyInvitation
from .core.workspace import Workspace
from .core.department import Department

# Membership entities
from .core.memberships import AccountMembership, WorkspaceMembership

# RBAC entities
from .core.rbac import Role, Permission, RolePermission, UserRole

# Workflow entities  
from .workflow import WorkflowDefinition, WorkflowRun, StepRun

# Finance entities
from .finance.capex import (
    AOPProject, AOPProjectYear,
    CapExProposal, CapExAttachment,
    CapExApprovalHistory, ApprovalThreshold
)

# KnowledgeIQ entities
from .knowledge import (
    KnowledgeItem, ContentBlob, Chunk, Citation, Review, Telemetry
)

__all__ = [
    # Base classes
    "Base", "BaseEntity", "MinimalEntity",
    # Enums
    "AccountType", "AccountStatus", "UserStatus", "Currency", "validate_enum",
    # KnowledgeIQ enums
    "KnowledgeItemType", "KnowledgeItemStatus", "KnowledgeItemSource", "KnowledgeItemVisibility",
    "ContentBlobKind", "DocumentType", "Domain", "ProcessKind", "ContactRole",
    "ReviewDecision", "ReviewStatus", "QueryFeedback",
    # Core entities
    "Account", "User", "OAuthIdentity", "FamilySavedPlace", "FamilyInvitation", "Workspace", "Department",
    # Memberships
    "AccountMembership", "WorkspaceMembership",
    # RBAC
    "Role", "Permission", "RolePermission", "UserRole",
    # Workflow
    "WorkflowDefinition", "WorkflowRun", "StepRun",
    # Finance
    "AOPProject", "AOPProjectYear",
    "CapExProposal", "CapExAttachment",
    "CapExApprovalHistory", "ApprovalThreshold",
    # KnowledgeIQ
    "KnowledgeItem", "ContentBlob", "Chunk", "Citation", "Review", "Telemetry",
]
