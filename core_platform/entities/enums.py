"""
Centralized ENUM definitions for the entire platform.
Single source of truth for all valid enum values.

Using String columns with application validation for flexibility and portability.
"""

import enum


# ============================================================================
# CORE ENUMS
# ============================================================================

class RoleScope(str, enum.Enum):
    """Defines the scope level of a role assignment"""
    GLOBAL = "GLOBAL"      # Platform-wide (super admin)
    ACCOUNT = "ACCOUNT"    # Account-wide
    WORKSPACE = "WORKSPACE"  # Workspace-specific


class PermissionScope(str, enum.Enum):
    """Defines the scope of a permission"""
    GLOBAL = "GLOBAL"      # Platform-wide
    ACCOUNT = "ACCOUNT"    # Account-level
    WORKSPACE = "WORKSPACE"  # Workspace-level


class UserStatus(str, enum.Enum):
    """User account status"""
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"
    PENDING = "PENDING"


class AccountType(str, enum.Enum):
    """Type of account"""
    INDIVIDUAL = "INDIVIDUAL"
    BUSINESS = "BUSINESS"
    ENTERPRISE = "ENTERPRISE"


class AccountStatus(str, enum.Enum):
    """Account lifecycle status"""
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    CANCELLED = "CANCELLED"


class WorkspaceType(str, enum.Enum):
    """Type of workspace within an account"""
    DEPARTMENT = "DEPARTMENT"
    PROJECT = "PROJECT"
    TEAM = "TEAM"
    DIVISION = "DIVISION"
    SUBSIDIARY = "SUBSIDIARY"
    OTHER = "OTHER"


# ============================================================================
# WORKFLOW ENUMS
# ============================================================================

class WorkflowStatus(str, enum.Enum):
    """Status of a workflow run"""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class StepStatus(str, enum.Enum):
    """Status of a workflow step run"""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class StepType(str, enum.Enum):
    """Type of workflow step"""
    APPROVAL = "APPROVAL"
    NOTIFICATION = "NOTIFICATION"
    ACTION = "ACTION"
    CONDITION = "CONDITION"


class ApprovalType(str, enum.Enum):
    """Type of approval process"""
    SEQUENTIAL = "SEQUENTIAL"  # One after another
    PARALLEL = "PARALLEL"      # All at once
    THRESHOLD = "THRESHOLD"    # Minimum number required


class ApprovalStatus(str, enum.Enum):
    """Status of an approval"""
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


# ============================================================================
# FINANCE ENUMS
# ============================================================================

class ProposalStatus(str, enum.Enum):
    """Status of a financial proposal"""
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class CapexCategory(str, enum.Enum):
    """Category of capital expenditure"""
    IT = "IT"
    FACILITIES = "FACILITIES"
    EQUIPMENT = "EQUIPMENT"
    INFRASTRUCTURE = "INFRASTRUCTURE"
    OTHER = "OTHER"


class Currency(str, enum.Enum):
    """Supported currencies (ISO 4217)"""
    USD = "USD"  # US Dollar
    EUR = "EUR"  # Euro
    GBP = "GBP"  # British Pound
    INR = "INR"  # Indian Rupee
    AED = "AED"  # UAE Dirham
    SAR = "SAR"  # Saudi Riyal
    QAR = "QAR"  # Qatari Riyal
    OMR = "OMR"  # Omani Rial
    KWD = "KWD"  # Kuwaiti Dinar
    BHD = "BHD"  # Bahraini Dinar


class ProjectStatus(str, enum.Enum):
    """Status of a project"""
    PLANNED = "PLANNED"
    ACTIVE = "ACTIVE"
    ON_HOLD = "ON_HOLD"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def validate_enum(enum_class: enum.Enum, value: str) -> str:
    """
    Validate that a value is a valid enum member.
    
    Args:
        enum_class: The enum class to validate against
        value: The value to validate
        
    Returns:
        The validated value
        
    Raises:
        ValueError: If the value is not a valid enum member
    """
    valid_values = [e.value for e in enum_class]
    if value not in valid_values:
        raise ValueError(
            f"Invalid {enum_class.__name__}: '{value}'. "
            f"Must be one of: {', '.join(valid_values)}"
        )
    return value