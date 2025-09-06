"""
Enums for Account entity and related core functionality.

Using String columns with application validation for flexibility and portability.
"""

import enum


# ============================================================================
# ACCOUNT ENUMS
# ============================================================================

class AccountType(str, enum.Enum):
    """Type of account"""
    INDIVIDUAL = "INDIVIDUAL"
    BUSINESS = "BUSINESS"
    ENTERPRISE = "ENTERPRISE"
    DEMO = "DEMO"
    INTERNAL = "INTERNAL"


class AccountStatus(str, enum.Enum):
    """Account lifecycle status"""
    SETUP_REQUIRED = "SETUP_REQUIRED"  # Initial state after signup, needs setup
    TRIAL = "TRIAL"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    INACTIVE = "INACTIVE"
    CANCELLED = "CANCELLED"


class UserStatus(str, enum.Enum):
    """User account status"""
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"
    DELETED = "DELETED"


class MembershipStatus(str, enum.Enum):
    """User membership status"""
    ACTIVE = "ACTIVE"
    PENDING = "PENDING"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class UserRole(str, enum.Enum):
    """User roles"""
    ADMIN = "ADMIN"
    USER = "USER"
    VIEWER = "VIEWER"
    MANAGER = "MANAGER"


class SubscriptionTier(str, enum.Enum):
    """Subscription tiers"""
    TRIAL = "TRIAL"
    STARTER = "STARTER"
    PROFESSIONAL = "PROFESSIONAL"
    ENTERPRISE = "ENTERPRISE"
    CUSTOM = "CUSTOM"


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


class Country(str, enum.Enum):
    """Countries"""
    USA = "USA"
    GBR = "GBR"
    IND = "IND"
    UAE = "UAE"
    

class Language(str, enum.Enum):
    """Languages"""
    EN_US = "EN_US"
    EN_GB = "EN_GB"
    EN_IN = "EN_IN"
    AR = "AR"


class Timezone(str, enum.Enum):
    """Timezones"""
    AMERICA_NEW_YORK = "America/New_York"
    EUROPE_LONDON = "Europe/London"
    ASIA_KOLKATA = "Asia/Kolkata"
    ASIA_DUBAI = "Asia/Dubai"


class Industry(str, enum.Enum):
    """Industries"""
    TECHNOLOGY = "TECHNOLOGY"
    FINANCE = "FINANCE"
    HEALTHCARE = "HEALTHCARE"
    RETAIL = "RETAIL"
    MANUFACTURING = "MANUFACTURING"
    OTHER = "OTHER"


class CompanySize(str, enum.Enum):
    """Company sizes"""
    SMALL = "SMALL"
    MEDIUM = "MEDIUM"
    LARGE = "LARGE"
    ENTERPRISE = "ENTERPRISE"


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
