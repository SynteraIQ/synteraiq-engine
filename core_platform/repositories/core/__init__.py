"""Core repositories module."""

from .user import UserRepository
from .role import RoleRepository
from .permission import PermissionRepository
from .account import AccountRepository
from .workspace import WorkspaceRepository

__all__ = [
    "UserRepository",
    "RoleRepository", 
    "PermissionRepository",
    "AccountRepository",
    "WorkspaceRepository"
]