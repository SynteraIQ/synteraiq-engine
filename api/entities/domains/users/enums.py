import enum


class UserRole(enum.Enum):
    """User role enumeration"""

    SUPER_ADMIN = "super_admin"
    ACCOUNT_ADMIN = "account_admin"
    ORGANIZATION_ADMIN = "organization_admin"
    USER = "user"
    VIEWER = "viewer"