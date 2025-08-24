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

# Membership repositories
from .core.account_membership import AccountMembershipRepository
from .core.workspace_membership import WorkspaceMembershipRepository

# RBAC repositories
from .core.role import RoleRepository
from .core.permission import PermissionRepository
from .core.user_role import UserRoleRepository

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
    
    # Membership repositories
    "AccountMembershipRepository",
    "WorkspaceMembershipRepository",
    
    # RBAC repositories
    "RoleRepository",
    "PermissionRepository",
    "UserRoleRepository",
]