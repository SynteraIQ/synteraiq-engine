"""Enums for API v1 contracts"""

from enum import Enum


# ---------- Account Enums ----------

class AccountType(str, Enum):
    """Account type enumeration"""
    BUSINESS = "BUSINESS"
    ENTERPRISE = "ENTERPRISE"
    DEMO = "DEMO"
    INTERNAL = "INTERNAL"


class AccountStatus(str, Enum):
    """Account status enumeration"""
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"
    TRIAL = "TRIAL"


class SubscriptionTier(str, Enum):
    """Subscription tier enumeration"""
    TRIAL = "trial"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"
    CUSTOM = "custom"


# ---------- User Enums ----------

class UserStatus(str, Enum):
    """User status enumeration"""
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"
    DELETED = "DELETED"


class UserRole(str, Enum):
    """Standard user roles"""
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


# ---------- Membership Enums ----------

class MembershipStatus(str, Enum):
    """Membership status enumeration"""
    ACTIVE = "ACTIVE"
    INVITED = "INVITED"
    SUSPENDED = "SUSPENDED"


# ---------- Action Enums ----------

class BulkAction(str, Enum):
    """Bulk action types"""
    ACTIVATE = "activate"
    DEACTIVATE = "deactivate"
    SUSPEND = "suspend"
    DELETE = "delete"


# ---------- Sort Enums ----------

class SortOrder(str, Enum):
    """Sort order enumeration"""
    ASC = "asc"
    DESC = "desc"


# ---------- Localization Enums ----------

class Country(str, Enum):
    """Country codes"""
    IND = "IND"  # India
    USA = "USA"  # United States
    GBR = "GBR"  # United Kingdom
    CAN = "CAN"  # Canada
    AUS = "AUS"  # Australia
    
    
class Currency(str, Enum):
    """Currency codes"""
    INR = "INR"  # Indian Rupee
    USD = "USD"  # US Dollar
    EUR = "EUR"  # Euro
    GBP = "GBP"  # British Pound
    CAD = "CAD"  # Canadian Dollar
    AUD = "AUD"  # Australian Dollar


class Language(str, Enum):
    """Language codes"""
    EN_IN = "en-IN"  # English (India)
    EN_US = "en-US"  # English (US)
    EN_GB = "en-GB"  # English (UK)
    HI_IN = "hi-IN"  # Hindi (India)


class Timezone(str, Enum):
    """Common timezones"""
    ASIA_KOLKATA = "Asia/Kolkata"
    AMERICA_NEW_YORK = "America/New_York"
    AMERICA_LOS_ANGELES = "America/Los_Angeles"
    EUROPE_LONDON = "Europe/London"
    EUROPE_PARIS = "Europe/Paris"
    AUSTRALIA_SYDNEY = "Australia/Sydney"


# ---------- Company Enums ----------

class CompanySize(str, Enum):
    """Company size ranges"""
    STARTUP = "1-10"
    SMALL = "11-50"
    MEDIUM = "51-200"
    LARGE = "201-1000"
    ENTERPRISE = "1000+"


class Industry(str, Enum):
    """Industry categories"""
    TECHNOLOGY = "technology"
    FINANCE = "finance"
    HEALTHCARE = "healthcare"
    RETAIL = "retail"
    MANUFACTURING = "manufacturing"
    EDUCATION = "education"
    GOVERNMENT = "government"
    NON_PROFIT = "non-profit"
    OTHER = "other"


# ---------- Activity Enums ----------

class ActivityAction(str, Enum):
    """Activity log actions"""
    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"
    ARCHIVED = "archived"
    RESTORED = "restored"


# ---------- CapEx/Finance Enums ----------

class Status(str, Enum):
    """Generic status enumeration for proposals and workflows"""
    DRAFT = "draft"
    SUBMITTED = "submitted" 
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    ON_HOLD = "on_hold"
    CANCELLED = "cancelled"
    ACTIVE = "active"
    COMPLETED = "completed"


class Priority(str, Enum):
    """Priority levels for proposals and projects"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ApprovalAction(str, Enum):
    """Actions that can be taken during approval workflow"""
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_INFO = "request_info"
    DELEGATE = "delegate"
    SKIP = "skip"


class ProposalType(str, Enum):
    """CapEx proposal types"""
    BUDGETED = "budgeted"
    UNBUDGETED = "unbudgeted"


class ProposalCategory(str, Enum):
    """CapEx proposal categories"""
    MAINTENANCE = "maintenance"
    EXPANSION = "expansion"
    NEW_PROJECT = "new_project"
    TECHNOLOGY = "technology"
    REGULATORY = "regulatory"
    IT_INFRASTRUCTURE = "it_infrastructure"
    EQUIPMENT = "equipment"
    FACILITIES = "facilities"
    SOFTWARE = "software"
    VEHICLES = "vehicles"
    RESEARCH = "research"
    OTHER = "other"



class ProposalStatus(str, Enum):
    """CapEx proposal status"""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    RETURNED = "returned"
    CANCELLED = "cancelled"