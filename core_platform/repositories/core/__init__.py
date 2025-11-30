"""Core repositories module."""

from .user import UserRepository
from .role import RoleRepository
from .permission import PermissionRepository
from .account import AccountRepository
from .workspace import WorkspaceRepository
from .business_role import BusinessRoleRepository
from .notification import NotificationRepository
from .user_notification_preferences import UserNotificationPreferencesRepository

__all__ = [
    "UserRepository",
    "RoleRepository",
    "PermissionRepository",
    "AccountRepository",
    "WorkspaceRepository",
    "BusinessRoleRepository",
    "NotificationRepository",
    "UserNotificationPreferencesRepository",
]
