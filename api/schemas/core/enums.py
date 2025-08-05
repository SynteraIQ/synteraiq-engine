from enum import Enum


class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    ORGANIZATION_ADMIN = "organization_admin"
    USER = "user"
    VIEWER = "viewer"
