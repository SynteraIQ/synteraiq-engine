# api_gateway/contracts/enums.py
"""
Common enumerations used across contracts
"""

from enum import Enum


class Priority(str, Enum):
    """Priority levels used across the platform"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Status(str, Enum):
    """Common status values"""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ProposalType(str, Enum):
    """Types of proposals"""
    BUDGETED = "budgeted"
    UNBUDGETED = "unbudgeted"


class ProposalCategory(str, Enum):
    """Categories for proposals"""
    INFRASTRUCTURE = "infrastructure"
    HARDWARE = "hardware"
    SOFTWARE = "software"
    FACILITY = "facility"
    SERVICE = "service"
    OTHER = "other"


class ApprovalAction(str, Enum):
    """Approval actions"""
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_INFO = "request_info"
    ESCALATE = "escalate"


class Currency(str, Enum):
    """Supported currencies"""
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"
    INR = "INR"
    JPY = "JPY"
    CNY = "CNY"