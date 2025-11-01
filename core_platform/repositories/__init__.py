"""
Repository layer for data access.

Provides a clean abstraction over database operations with:
- Base repository with common CRUD operations
- Audited repository with automatic audit trail
- Cached repository with Redis caching
- Domain-specific repositories for each entity
"""

from .base_repository import BaseRepository
from .core.audited import AuditedRepository
from .cached_repository import CachedRepository
from .cache_mixin import CacheMixin
from .monitoring import RepositoryMonitor
from .repository_factory import RepositoryFactory

# Core repositories
from .core.account import AccountRepository
from .core.user import UserRepository
from .core.workspace import WorkspaceRepository
from .core.department import DepartmentRepository

# Membership repositories
from .core.account_membership import AccountMembershipRepository
from .core.workspace_membership import WorkspaceMembershipRepository
from .core.department_membership import DepartmentMembershipRepository

# RBAC repositories
from .core.permission import PermissionRepository
from .core.role import RoleRepository
from .core.user_role import UserRoleRepository

# Playbook repositories
from .playbook_repository import PlaybookRepository

# Finance repositories
from .finance.capex.capex_proposal import CapExProposalRepository

# Workflow repositories
from .workflow.definition import WorkflowDefinitionRepository
from .workflow.run import WorkflowRunRepository
from .workflow.step_run import StepRunRepository
# WorkflowTemplateRepository - DELETED (template functionality not supported)
from .workflow.tracking_event import WorkflowTrackingRepository

# KnowledgeIQ repositories
from .knowledge.knowledge_item_repository import KnowledgeItemRepository
from .knowledge.content_blob_repository import ContentBlobRepository
from .knowledge.chunk_repository import ChunkRepository
from .knowledge.citation_repository import CitationRepository
from .knowledge.review_repository import ReviewRepository
from .knowledge.telemetry_repository import TelemetryRepository

__all__ = [
    # Base classes
    "BaseRepository",
    "AuditedRepository",
    "CachedRepository",
    "CacheMixin",
    "RepositoryMonitor",
    "RepositoryFactory",

    # Core repositories
    "AccountRepository",
    "UserRepository",
    "WorkspaceRepository",
    "DepartmentRepository",

    # Membership repositories
    "AccountMembershipRepository",
    "WorkspaceMembershipRepository",
    "DepartmentMembershipRepository",

    # RBAC repositories
    "PermissionRepository",
    "RoleRepository",
    "UserRoleRepository",

    # Playbook repositories
    "PlaybookRepository",

    # Finance repositories
    "CapExProposalRepository",

    # Workflow repositories
    "WorkflowDefinitionRepository",
    "WorkflowRunRepository",
    "StepRunRepository",
    # "WorkflowTemplateRepository",  # DELETED - template functionality not supported

    "WorkflowTrackingRepository",

    # KnowledgeIQ repositories
    "KnowledgeItemRepository",
    "ContentBlobRepository",
    "ChunkRepository",
    "CitationRepository",
    "ReviewRepository",
    "TelemetryRepository",
]
