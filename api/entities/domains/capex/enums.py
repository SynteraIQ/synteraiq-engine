import enum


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