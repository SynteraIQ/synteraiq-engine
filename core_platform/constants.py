"""
Application constants using string literals for better compatibility.

Using string literals instead of enums for:
- Better database migration compatibility
- Easier backward compatibility
- Simpler TypeScript generation
- No enum constraints in database
"""

from typing import Any, Dict, List, Literal, get_args, FrozenSet, Optional
from enum import Enum

# ============================================================================
# ACCOUNT CONSTANTS
# ============================================================================

# Account Types
ACCOUNT_TYPE_INDIVIDUAL = "individual"
ACCOUNT_TYPE_BUSINESS = "business"
ACCOUNT_TYPE_ENTERPRISE = "enterprise"
ACCOUNT_TYPE_DEMO = "demo"
ACCOUNT_TYPE_INTERNAL = "internal"

AccountType = Literal[
    "individual",
    "business",
    "enterprise",
    "demo",
    "internal"
]

# Account Status
ACCOUNT_STATUS_TRIAL = "trial"
ACCOUNT_STATUS_ACTIVE = "active"
ACCOUNT_STATUS_SUSPENDED = "suspended"
ACCOUNT_STATUS_INACTIVE = "inactive"
ACCOUNT_STATUS_CANCELLED = "cancelled"

AccountStatus = Literal[
    "trial",
    "active",
    "suspended",
    "inactive",
    "cancelled"
]

# ============================================================================
# USER CONSTANTS
# ============================================================================

# User Status
USER_STATUS_ACTIVE = "active"
USER_STATUS_INACTIVE = "inactive"
USER_STATUS_SUSPENDED = "suspended"
USER_STATUS_DELETED = "deleted"

UserStatus = Literal[
    "active",
    "inactive",
    "suspended",
    "deleted"
]

# Membership Status
MEMBERSHIP_STATUS_ACTIVE = "active"
MEMBERSHIP_STATUS_PENDING = "pending"
MEMBERSHIP_STATUS_INVITED = "invited"
MEMBERSHIP_STATUS_SUSPENDED = "suspended"

MembershipStatus = Literal[
    "active",
    "pending",
    "invited",
    "suspended"
]

# User Roles
USER_ROLE_ADMIN = "admin"
USER_ROLE_MANAGER = "manager"
USER_ROLE_USER = "user"
USER_ROLE_VIEWER = "viewer"

UserRole = Literal[
    "admin",
    "manager",
    "user",
    "viewer"
]

# ============================================================================
# RBAC — CapEx proposal initiation
# ============================================================================

# Never implied by global system.admin / *.admin or by capex.admin alone.
# Assign explicitly to initiator (or other) roles that may draft and submit proposals.
CAPEX_PROPOSAL_INITIATION_PERMISSION_KEYS: FrozenSet[str] = frozenset({
    "capex.proposal.create",
    "capex.proposal.submit",
})


def is_read_permission_key(permission_key: str) -> bool:
    """
    True if the key denotes read/browse access (e.g. *.read, audit.read.own).

    Used so ``system.admin`` can explicitly satisfy every read permission regardless
    of other product rules that may narrow write/initiation access.
    """
    if not permission_key:
        return False
    if permission_key.endswith(".read"):
        return True
    if ".read." in permission_key:
        return True
    return False


# ============================================================================
# SUBSCRIPTION CONSTANTS
# ============================================================================

# Subscription Tiers
SUBSCRIPTION_TRIAL = "trial"
SUBSCRIPTION_STARTER = "starter"
SUBSCRIPTION_PROFESSIONAL = "professional"
SUBSCRIPTION_ENTERPRISE = "enterprise"
SUBSCRIPTION_CUSTOM = "custom"

SubscriptionTier = Literal[
    "trial",
    "starter",
    "professional",
    "enterprise",
    "custom"
]

# ============================================================================
# FINANCE CONSTANTS
# ============================================================================

# Approval Permissions (Granular levels for workflow-based approvals)
APPROVAL_PERMISSION_VIEW = "capex.approval.view"  # View approval requests
APPROVAL_PERMISSION_LEVEL_1 = "capex.approval.level_1"  # Department level
APPROVAL_PERMISSION_LEVEL_2 = "capex.approval.level_2"  # Division level
APPROVAL_PERMISSION_LEVEL_3 = "capex.approval.level_3"  # GM level
APPROVAL_PERMISSION_LEVEL_4 = "capex.approval.level_4"  # VP level
APPROVAL_PERMISSION_LEVEL_5 = "capex.approval.level_5"  # EVP level
APPROVAL_PERMISSION_LEVEL_6 = "capex.approval.level_6"  # Deputy CEO level
APPROVAL_PERMISSION_LEVEL_7 = "capex.approval.level_7"  # CEO level
APPROVAL_PERMISSION_OVERRIDE = "capex.approval.override"  # Override approval flow
APPROVAL_PERMISSION_DELEGATE = "capex.approval.delegate"  # Delegate approval
APPROVAL_PERMISSION_URGENT = "capex.approval.urgent"  # Handle urgent approvals

ApprovalPermission = Literal[
    "capex.approval.view",
    "capex.approval.level_1",
    "capex.approval.level_2",
    "capex.approval.level_3",
    "capex.approval.level_4",
    "capex.approval.level_5",
    "capex.approval.level_6",
    "capex.approval.level_7",
    "capex.approval.override",
    "capex.approval.delegate",
    "capex.approval.urgent"
]

# Proposal Status
PROPOSAL_STATUS_DRAFT = "draft"
PROPOSAL_STATUS_PENDING_APPROVAL = "pending_approval"
PROPOSAL_STATUS_APPROVED = "approved"
PROPOSAL_STATUS_REJECTED = "rejected"
PROPOSAL_STATUS_ON_HOLD = "on_hold"
PROPOSAL_STATUS_CANCELLED = "cancelled"
PROPOSAL_STATUS_WITHDRAWN = "withdrawn"
PROPOSAL_STATUS_FAILED = "failed"

ProposalStatus = Literal[
    "draft",
    "pending_approval",
    "approved",
    "rejected",
    "on_hold",
    "cancelled",
    "withdrawn",
    "failed"
]

# Proposal Priority
PROPOSAL_PRIORITY_LOW = "low"
PROPOSAL_PRIORITY_MEDIUM = "medium"
PROPOSAL_PRIORITY_HIGH = "high"
PROPOSAL_PRIORITY_CRITICAL = "critical"

ProposalPriority = Literal[
    "low",
    "medium",
    "high",
    "critical"
]

# Proposal Category
PROPOSAL_CATEGORY_IT = "it"
PROPOSAL_CATEGORY_FACILITIES = "facilities"
PROPOSAL_CATEGORY_EQUIPMENT = "equipment"
PROPOSAL_CATEGORY_INFRASTRUCTURE = "infrastructure"
PROPOSAL_CATEGORY_SOFTWARE = "software"
PROPOSAL_CATEGORY_MARKETING = "marketing"
PROPOSAL_CATEGORY_HR = "hr"
PROPOSAL_CATEGORY_OTHER = "other"

ProposalCategory = Literal[
    "it",
    "facilities",
    "equipment",
    "infrastructure",
    "software",
    "marketing",
    "hr",
    "other"
]

# Approval Actions
APPROVAL_ACTION_APPROVE = "approve"
APPROVAL_ACTION_REJECT = "reject"
APPROVAL_ACTION_REQUEST_INFO = "request_info"
APPROVAL_ACTION_ESCALATE = "escalate"
APPROVAL_ACTION_HOLD = "hold"
APPROVAL_ACTION_DELEGATE = "delegate"

ApprovalAction = Literal[
    "approve",
    "reject",
    "request_info",
    "escalate",
    "hold",
    "delegate"
]

# Reject Reasons
REJECT_REASON_BUDGET = "budget_constraints"
REJECT_REASON_PRIORITY = "low_priority"
REJECT_REASON_INCOMPLETE = "incomplete_information"
REJECT_REASON_DUPLICATE = "duplicate_request"
REJECT_REASON_NOT_ALIGNED = "not_aligned_with_strategy"
REJECT_REASON_OTHER = "other"

RejectReason = Literal[
    "budget_constraints",
    "low_priority",
    "incomplete_information",
    "duplicate_request",
    "not_aligned_with_strategy",
    "other"
]

# ============================================================================
# WORKFLOW CONSTANTS
# ============================================================================

# Workflow Run Status
RUN_STATUS_PENDING = "pending"
RUN_STATUS_RUNNING = "running"
RUN_STATUS_COMPLETED = "completed"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_CANCELLED = "cancelled"
RUN_STATUS_PAUSED = "paused"
RUN_STATUS_EXPIRED = "expired"

RunStatus = Literal[
    "pending",
    "running",
    "completed",
    "failed",
    "cancelled",
    "paused",
    "expired"
]

# Step Status
STEP_STATUS_PENDING = "pending"
STEP_STATUS_NOT_STARTED = "not_started"
STEP_NOT_STARTED = STEP_STATUS_NOT_STARTED  # Legacy alias
STEP_STATUS_RUNNING = "running"
STEP_STATUS_COMPLETED = "completed"
STEP_STATUS_FAILED = "failed"
STEP_STATUS_SKIPPED = "skipped"
STEP_STATUS_WAITING = "waiting"
STEP_STATUS_ON_HOLD = "on_hold"
STEP_STATUS_CANCELLED = "cancelled"
STEP_STATUS_PAUSED = "paused"
STEP_STATUS_SUCCESS = "success"
STEP_STATUS_ERROR = "error"
STEP_STATUS_EXPIRED = "expired"
STEP_STATUS_APPROVED = "approved"
STEP_STATUS_REJECTED = "rejected"

StepStatus = Literal[
    "pending",
    "not_started",
    "running",
    "completed",
    "failed",
    "skipped",
    "waiting",
    "on_hold",
    "cancelled",
    "paused",
    "success",
    "error",
    "expired",
    "approved",
    "rejected"
]


class StepStatusEnum(str, Enum):
    """Enum wrapper for step statuses with helper predicates."""

    PENDING = STEP_STATUS_PENDING
    NOT_STARTED = STEP_STATUS_NOT_STARTED
    RUNNING = STEP_STATUS_RUNNING
    COMPLETED = STEP_STATUS_COMPLETED
    FAILED = STEP_STATUS_FAILED
    SKIPPED = STEP_STATUS_SKIPPED
    WAITING = STEP_STATUS_WAITING
    ON_HOLD = STEP_STATUS_ON_HOLD
    CANCELLED = STEP_STATUS_CANCELLED
    PAUSED = STEP_STATUS_PAUSED
    SUCCESS = STEP_STATUS_SUCCESS
    ERROR = STEP_STATUS_ERROR
    EXPIRED = STEP_STATUS_EXPIRED
    APPROVED = STEP_STATUS_APPROVED
    REJECTED = STEP_STATUS_REJECTED

    @classmethod
    def final_states(cls) -> FrozenSet["StepStatusEnum"]:
        """Statuses that represent a terminal outcome for a step."""
        return frozenset({
            cls.COMPLETED,
            cls.APPROVED,
            cls.REJECTED,
            cls.SKIPPED,
            cls.CANCELLED,
            cls.FAILED,
            cls.SUCCESS,
            cls.ERROR,
            cls.EXPIRED,
        })

    @classmethod
    def is_final(cls, status: str) -> bool:
        """Check whether a raw status string represents a terminal state."""
        try:
            return cls(status) in cls.final_states()
        except ValueError:
            return False

    @classmethod
    def normalize_for_display(cls, status: Optional[str]) -> str:
        """Map raw statuses to canonical UI-friendly values."""

        if not status:
            return cls.PENDING.value

        status_lower = str(status).lower()

        normalization_map = {
            cls.APPROVED.value: cls.COMPLETED.value,
            cls.SUCCESS.value: cls.COMPLETED.value,
            cls.REJECTED.value: cls.FAILED.value,
            cls.ERROR.value: cls.FAILED.value,
            cls.CANCELLED.value: cls.FAILED.value,
            cls.EXPIRED.value: cls.FAILED.value,
            cls.NOT_STARTED.value: cls.PENDING.value,
        }

        return normalization_map.get(status_lower, status_lower)


# Style mappings for statuses (used by backend + UI integration)
def _build_status_style(
    *,
    color: str,
    bg: str,
    text: str = "text-white",
    dot: Optional[str] = None,
    border: Optional[str] = None,
    ring: Optional[str] = None,
) -> Dict[str, str]:
    return {
        "color": color,
        "bg": bg,
        "text": text,
        "dot": dot or bg,
        "border": border or "",
        "ring": ring or "",
    }


STEP_STATUS_STYLE_MAP: Dict[str, Dict[str, str]] = {
    StepStatusEnum.COMPLETED.value: _build_status_style(
        color="emerald-500",
        bg="bg-emerald-500",
    ),
    StepStatusEnum.APPROVED.value: _build_status_style(
        color="emerald-500",
        bg="bg-emerald-500",
    ),
    StepStatusEnum.SUCCESS.value: _build_status_style(
        color="emerald-500",
        bg="bg-emerald-500",
    ),
    StepStatusEnum.RUNNING.value: _build_status_style(
        color="sky-500",
        bg="bg-sky-500",
    ),
    StepStatusEnum.PENDING.value: _build_status_style(
        color="sky-500",
        bg="bg-sky-500",
    ),
    StepStatusEnum.NOT_STARTED.value: _build_status_style(
        color="sky-400",
        bg="bg-sky-400",
    ),
    StepStatusEnum.WAITING.value: _build_status_style(
        color="blue-500",
        bg="bg-blue-500",
    ),
    StepStatusEnum.ON_HOLD.value: _build_status_style(
        color="amber-500",
        bg="bg-amber-500",
    ),
    StepStatusEnum.PAUSED.value: _build_status_style(
        color="amber-500",
        bg="bg-amber-500",
    ),
    StepStatusEnum.SKIPPED.value: _build_status_style(
        color="slate-400",
        bg="bg-slate-400",
    ),
    StepStatusEnum.FAILED.value: _build_status_style(
        color="rose-500",
        bg="bg-rose-500",
    ),
    StepStatusEnum.REJECTED.value: _build_status_style(
        color="rose-500",
        bg="bg-rose-500",
    ),
    StepStatusEnum.ERROR.value: _build_status_style(
        color="rose-500",
        bg="bg-rose-500",
    ),
    StepStatusEnum.CANCELLED.value: _build_status_style(
        color="rose-500",
        bg="bg-rose-500",
    ),
    StepStatusEnum.EXPIRED.value: _build_status_style(
        color="violet-500",
        bg="bg-violet-500",
    ),
    "default": _build_status_style(
        color="slate-400",
        bg="bg-slate-400",
    ),
}


STEP_STATUS_SEMANTIC_MAP: Dict[str, str] = {
    StepStatusEnum.COMPLETED.value: "success",
    StepStatusEnum.APPROVED.value: "success",
    StepStatusEnum.SUCCESS.value: "success",
    StepStatusEnum.RUNNING.value: "info",
    StepStatusEnum.PENDING.value: "info",
    StepStatusEnum.NOT_STARTED.value: "info",
    StepStatusEnum.WAITING.value: "info",
    StepStatusEnum.ON_HOLD.value: "warning",
    StepStatusEnum.PAUSED.value: "warning",
    StepStatusEnum.SKIPPED.value: "neutral",
    StepStatusEnum.FAILED.value: "error",
    StepStatusEnum.REJECTED.value: "error",
    StepStatusEnum.ERROR.value: "error",
    StepStatusEnum.CANCELLED.value: "error",
    StepStatusEnum.EXPIRED.value: "error",
}

# Step Type
STEP_TYPE_TRIGGER = "trigger"          # New: Workflow initiation step
STEP_TYPE_APPROVAL = "approval"
STEP_TYPE_APPROVAL_CHAIN = "approval_chain"  # Composite step that expands to multiple approvals
STEP_TYPE_AUTOMATION = "automation"    # New: Automated task step
STEP_TYPE_CONDITIONAL = "conditional"  # New: Branching logic step
STEP_TYPE_NOTIFICATION = "notification"
STEP_TYPE_CONDITION = "condition"       # Legacy: Use CONDITIONAL instead
STEP_TYPE_ACTION = "action"
STEP_TYPE_PARALLEL = "parallel"
STEP_TYPE_WAIT = "wait"

StepType = Literal[
    "trigger",      # New typed step
    "approval",
    "approval_chain",  # Composite approval chain
    "automation",   # New typed step
    "conditional",  # New typed step
    "notification",
    "condition",    # Legacy
    "action",
    "parallel",
    "wait"
]

# ============================================================================
# LOCALE CONSTANTS
# ============================================================================

# Currencies (ISO 4217)
CURRENCY_USD = "USD"
CURRENCY_EUR = "EUR"
CURRENCY_GBP = "GBP"
CURRENCY_INR = "INR"
CURRENCY_AED = "AED"
CURRENCY_SAR = "SAR"

Currency = Literal[
    "USD",
    "EUR",
    "GBP",
    "INR",
    "AED",
    "SAR"
]

# Languages
LANGUAGE_EN_US = "en_US"
LANGUAGE_EN_GB = "en_GB"
LANGUAGE_EN_IN = "en_IN"
LANGUAGE_AR_AE = "ar_AE"

Language = Literal[
    "en_US",
    "en_GB",
    "en_IN",
    "ar_AE"
]

# Timezones
TIMEZONE_UTC = "UTC"
TIMEZONE_US_EASTERN = "America/New_York"
TIMEZONE_UK = "Europe/London"
TIMEZONE_INDIA = "Asia/Kolkata"
TIMEZONE_UAE = "Asia/Dubai"

Timezone = Literal[
    "UTC",
    "America/New_York",
    "Europe/London",
    "Asia/Kolkata",
    "Asia/Dubai"
]

# ============================================================================
# BUSINESS CONSTANTS
# ============================================================================

# Industries
INDUSTRY_TECHNOLOGY = "technology"
INDUSTRY_FINANCE = "finance"
INDUSTRY_HEALTHCARE = "healthcare"
INDUSTRY_RETAIL = "retail"
INDUSTRY_MANUFACTURING = "manufacturing"
INDUSTRY_EDUCATION = "education"
INDUSTRY_GOVERNMENT = "government"
INDUSTRY_OTHER = "other"

Industry = Literal[
    "technology",
    "finance",
    "healthcare",
    "retail",
    "manufacturing",
    "education",
    "government",
    "other"
]

# Company Size
COMPANY_SIZE_STARTUP = "startup"       # 1-10 employees
COMPANY_SIZE_SMALL = "small"           # 11-50 employees
COMPANY_SIZE_MEDIUM = "medium"         # 51-200 employees
COMPANY_SIZE_LARGE = "large"           # 201-1000 employees
COMPANY_SIZE_ENTERPRISE = "enterprise" # 1000+ employees

CompanySize = Literal[
    "startup",
    "small",
    "medium",
    "large",
    "enterprise"
]

# ============================================================================
# AUDIT CONSTANTS
# ============================================================================

# Audit Actions
AUDIT_ACTION_CREATE = "create"
AUDIT_ACTION_UPDATE = "update"
AUDIT_ACTION_DELETE = "delete"
AUDIT_ACTION_VIEW = "view"
AUDIT_ACTION_EXPORT = "export"
AUDIT_ACTION_LOGIN = "login"
AUDIT_ACTION_LOGOUT = "logout"

AuditAction = Literal[
    "create",
    "update",
    "delete",
    "view",
    "export",
    "login",
    "logout"
]

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_valid_values(literal_type: type) -> List[str]:
    """
    Get valid values from a Literal type.

    Args:
        literal_type: A Literal type definition

    Returns:
        List of valid values

    Example:
        >>> get_valid_values(ProposalStatus)
        ['draft', 'pending_approval', 'approved', ...]
    """
    return list(get_args(literal_type))


def validate_value(value: str, literal_type: type, field_name: str = "value") -> str:
    """
    Validate that a value is valid for a given Literal type.

    Args:
        value: The value to validate
        literal_type: The Literal type to validate against
        field_name: Name of the field for error messages

    Returns:
        The validated value

    Raises:
        ValueError: If the value is not valid
    """
    valid_values = get_valid_values(literal_type)
    if value not in valid_values:
        raise ValueError(
            f"Invalid {field_name}: '{value}'. "
            f"Must be one of: {', '.join(valid_values)}"
        )
    return value


def is_valid_value(value: str, literal_type: type) -> bool:
    """
    Check if a value is valid for a given Literal type.

    Args:
        value: The value to check
        literal_type: The Literal type to check against

    Returns:
        True if valid, False otherwise
    """
    return value in get_valid_values(literal_type)


# ============================================================================
# DEFAULT VALUES
# ============================================================================

DEFAULT_ACCOUNT_TYPE = ACCOUNT_TYPE_BUSINESS
DEFAULT_ACCOUNT_STATUS = ACCOUNT_STATUS_TRIAL
DEFAULT_USER_STATUS = USER_STATUS_ACTIVE
DEFAULT_MEMBERSHIP_STATUS = MEMBERSHIP_STATUS_PENDING
DEFAULT_USER_ROLE = USER_ROLE_USER
DEFAULT_SUBSCRIPTION_TIER = SUBSCRIPTION_TRIAL
DEFAULT_PROPOSAL_STATUS = PROPOSAL_STATUS_DRAFT
DEFAULT_PROPOSAL_PRIORITY = PROPOSAL_PRIORITY_MEDIUM
DEFAULT_CURRENCY = CURRENCY_INR
DEFAULT_LANGUAGE = LANGUAGE_EN_US
DEFAULT_TIMEZONE = TIMEZONE_UTC
DEFAULT_COMPANY_SIZE = COMPANY_SIZE_SMALL
