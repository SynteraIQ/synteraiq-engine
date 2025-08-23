"""
Repository layer for data access.

Provides a clean abstraction over database operations with:
- Base repository with common CRUD operations
- Audited repository with automatic audit trail
- Cached repository with Redis caching
- Domain-specific repositories for each entity
"""

from .base_repository import BaseRepository
from .audited_repository import AuditedRepository
from .cached_repository import CachedRepository
from .cache_mixin import CacheMixin
from .monitoring import RepositoryMonitor
from .repository_factory import RepositoryFactory

# Core repositories
from .account_repository import AccountRepository
from .user_repository import UserRepository
from .workspace_repository import WorkspaceRepository

# Membership repositories
from .account_membership_repository import AccountMembershipRepository
from .workspace_membership_repository import WorkspaceMembershipRepository

# RBAC repositories
from .role_repository import RoleRepository
from .permission_repository import PermissionRepository
from .user_role_repository import UserRoleRepository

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