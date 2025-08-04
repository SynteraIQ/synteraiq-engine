import enum


class UserRole(enum.Enum):
    """User role enumeration"""

    SUPER_ADMIN = "super_admin"
    ORGANIZATION_ADMIN = "organization_admin"
    USER = "user"
    VIEWER = "viewer"


class ProjectPriority(enum.Enum):
    """Project priority enumeration"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ProjectType(enum.Enum):
    """Project type enumeration"""

    CAPEX = "capex"
    OPEX = "opex"
    STRATEGIC = "strategic"
    OPERATIONAL = "operational"
    OTHER = "other"


class ApprovalLevel(enum.Enum):
    """Approval level enumeration"""

    MANAGER = "manager"
    DIRECTOR = "director"
    VP = "vp"
    CFO = "cfo"
    BOARD = "board"
