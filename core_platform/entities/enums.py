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


class AccountStatus(str, enum.Enum):
    """Account lifecycle status"""
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    CANCELLED = "CANCELLED"


class UserStatus(str, enum.Enum):
    """User account status"""
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"
    DELETED = "DELETED"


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
