"""
Generic Workflow Reason Enums

This module contains generic reason enums that can apply to any type of workflow,
not just approval workflows. These are designed to be universal across different
business processes.
"""

import enum


class GenericHoldReason(enum.Enum):
    """Generic reasons for putting any workflow/step on hold"""
    
    # Waiting reasons
    WAITING_FOR_INPUT = "WAITING_FOR_INPUT"  # Waiting for data/information
    WAITING_FOR_RESOURCE = "WAITING_FOR_RESOURCE"  # Resource not available
    WAITING_FOR_EXTERNAL = "WAITING_FOR_EXTERNAL"  # External dependency
    WAITING_FOR_DECISION = "WAITING_FOR_DECISION"  # Awaiting decision
    
    # Scheduling reasons
    SCHEDULED_PAUSE = "SCHEDULED_PAUSE"  # Planned pause (maintenance, meeting, etc.)
    TIMING_CONSTRAINT = "TIMING_CONSTRAINT"  # Can't proceed until specific time
    
    # Review/Quality reasons
    QUALITY_CHECK = "QUALITY_CHECK"  # Quality review needed
    VERIFICATION_REQUIRED = "VERIFICATION_REQUIRED"  # Need to verify something
    
    # Technical reasons
    TECHNICAL_ISSUE = "TECHNICAL_ISSUE"  # Technical problem blocking progress
    SYSTEM_UNAVAILABLE = "SYSTEM_UNAVAILABLE"  # Required system is down
    
    # Process reasons
    PROCESS_EXCEPTION = "PROCESS_EXCEPTION"  # Exception to normal process
    CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"  # Need clarification
    
    OTHER = "OTHER"  # Other reason (specify in comments)


class GenericRejectReason(enum.Enum):
    """Generic reasons for rejecting/failing any workflow/step"""
    
    # Validation failures
    VALIDATION_FAILED = "VALIDATION_FAILED"  # Input/data validation failed
    CRITERIA_NOT_MET = "CRITERIA_NOT_MET"  # Doesn't meet required criteria
    OUT_OF_BOUNDS = "OUT_OF_BOUNDS"  # Outside acceptable parameters
    
    # Resource issues
    INSUFFICIENT_RESOURCES = "INSUFFICIENT_RESOURCES"  # Not enough resources
    CAPACITY_EXCEEDED = "CAPACITY_EXCEEDED"  # Over capacity
    
    # Quality issues
    QUALITY_STANDARDS_NOT_MET = "QUALITY_STANDARDS_NOT_MET"  # Failed quality check
    INCOMPLETE = "INCOMPLETE"  # Missing required elements
    
    # Policy/Rules
    POLICY_VIOLATION = "POLICY_VIOLATION"  # Violates policy/rules
    NOT_AUTHORIZED = "NOT_AUTHORIZED"  # Not authorized
    
    # Business reasons
    NO_LONGER_REQUIRED = "NO_LONGER_REQUIRED"  # Requirement changed
    DUPLICATE = "DUPLICATE"  # Duplicate of existing
    
    # Technical failures
    TECHNICAL_ERROR = "TECHNICAL_ERROR"  # Technical failure
    DEPENDENCY_FAILED = "DEPENDENCY_FAILED"  # Required dependency failed
    
    OTHER = "OTHER"  # Other reason (specify in comments)


class GenericEscalateReason(enum.Enum):
    """Generic reasons for escalating any workflow/step"""
    
    EXCEPTION_HANDLING = "EXCEPTION_HANDLING"  # Needs exception handling
    SPECIAL_CASE = "SPECIAL_CASE"  # Special case requiring attention
    THRESHOLD_EXCEEDED = "THRESHOLD_EXCEEDED"  # Exceeded normal thresholds
    TIME_CRITICAL = "TIME_CRITICAL"  # Time-sensitive escalation
    MANUAL_INTERVENTION = "MANUAL_INTERVENTION"  # Requires manual intervention
    AUTHORITY_REQUIRED = "AUTHORITY_REQUIRED"  # Needs higher authority
    CONFLICT_RESOLUTION = "CONFLICT_RESOLUTION"  # Conflict needs resolution
    OTHER = "OTHER"


class GenericCancelReason(enum.Enum):
    """Generic reasons for cancelling any workflow/step"""
    
    USER_REQUESTED = "USER_REQUESTED"  # User requested cancellation
    NO_LONGER_NEEDED = "NO_LONGER_NEEDED"  # No longer required
    SUPERSEDED = "SUPERSEDED"  # Replaced by something else
    ERROR_RECOVERY = "ERROR_RECOVERY"  # Cancelling due to error
    TIMEOUT = "TIMEOUT"  # Timed out
    RESOURCE_CONSTRAINT = "RESOURCE_CONSTRAINT"  # Resource no longer available
    EXTERNAL_FACTOR = "EXTERNAL_FACTOR"  # External factor caused cancellation
    OTHER = "OTHER"


class GenericReturnReason(enum.Enum):
    """Generic reasons for returning/sending back any workflow/step"""
    
    NEEDS_CORRECTION = "NEEDS_CORRECTION"  # Needs to be corrected
    MISSING_INFORMATION = "MISSING_INFORMATION"  # Information missing
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"  # Requires clarification
    FAILED_VALIDATION = "FAILED_VALIDATION"  # Failed validation, can retry
    NEEDS_MODIFICATION = "NEEDS_MODIFICATION"  # Needs changes
    WRONG_PATH = "WRONG_PATH"  # Sent to wrong path/person
    OTHER = "OTHER"


class GenericSkipReason(enum.Enum):
    """Generic reasons for skipping any workflow/step"""
    
    NOT_APPLICABLE = "NOT_APPLICABLE"  # Step not applicable
    ALREADY_COMPLETED = "ALREADY_COMPLETED"  # Already done
    CONDITION_NOT_MET = "CONDITION_NOT_MET"  # Condition for step not met
    BYPASSED = "BYPASSED"  # Intentionally bypassed
    AUTOMATED = "AUTOMATED"  # Automated handling
    DELEGATED = "DELEGATED"  # Handled by delegation
    OTHER = "OTHER"


# Alternative approach: Single reason enum with categories
class UniversalWorkflowReason(enum.Enum):
    """Universal reasons that can be used for any action type"""
    
    # Resource related
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    RESOURCE_CONSTRAINT = "RESOURCE_CONSTRAINT"
    CAPACITY_ISSUE = "CAPACITY_ISSUE"
    
    # Timing related
    TIMING_CONSTRAINT = "TIMING_CONSTRAINT"
    SCHEDULED_EVENT = "SCHEDULED_EVENT"
    TIMEOUT = "TIMEOUT"
    
    # Validation/Quality
    VALIDATION_FAILED = "VALIDATION_FAILED"
    QUALITY_ISSUE = "QUALITY_ISSUE"
    CRITERIA_NOT_MET = "CRITERIA_NOT_MET"
    
    # Information related
    MISSING_INFORMATION = "MISSING_INFORMATION"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    AWAITING_INPUT = "AWAITING_INPUT"
    
    # Process related
    PROCESS_EXCEPTION = "PROCESS_EXCEPTION"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    ALREADY_HANDLED = "ALREADY_HANDLED"
    
    # Authority/Policy
    AUTHORIZATION_REQUIRED = "AUTHORIZATION_REQUIRED"
    POLICY_CONSTRAINT = "POLICY_CONSTRAINT"
    COMPLIANCE_ISSUE = "COMPLIANCE_ISSUE"
    
    # External factors
    EXTERNAL_DEPENDENCY = "EXTERNAL_DEPENDENCY"
    THIRD_PARTY_ISSUE = "THIRD_PARTY_ISSUE"
    
    # Change related
    REQUIREMENT_CHANGED = "REQUIREMENT_CHANGED"
    SUPERSEDED = "SUPERSEDED"
    CANCELLED_BY_USER = "CANCELLED_BY_USER"
    
    # Technical
    TECHNICAL_ISSUE = "TECHNICAL_ISSUE"
    SYSTEM_ERROR = "SYSTEM_ERROR"
    
    # Generic
    MANUAL_OVERRIDE = "MANUAL_OVERRIDE"
    SPECIAL_HANDLING = "SPECIAL_HANDLING"
    OTHER = "OTHER"


# Category mapping for UI organization
REASON_CATEGORIES = {
    "Resource": [
        UniversalWorkflowReason.RESOURCE_UNAVAILABLE,
        UniversalWorkflowReason.RESOURCE_CONSTRAINT,
        UniversalWorkflowReason.CAPACITY_ISSUE,
    ],
    "Timing": [
        UniversalWorkflowReason.TIMING_CONSTRAINT,
        UniversalWorkflowReason.SCHEDULED_EVENT,
        UniversalWorkflowReason.TIMEOUT,
    ],
    "Validation": [
        UniversalWorkflowReason.VALIDATION_FAILED,
        UniversalWorkflowReason.QUALITY_ISSUE,
        UniversalWorkflowReason.CRITERIA_NOT_MET,
    ],
    "Information": [
        UniversalWorkflowReason.MISSING_INFORMATION,
        UniversalWorkflowReason.NEEDS_CLARIFICATION,
        UniversalWorkflowReason.AWAITING_INPUT,
    ],
    "Process": [
        UniversalWorkflowReason.PROCESS_EXCEPTION,
        UniversalWorkflowReason.NOT_APPLICABLE,
        UniversalWorkflowReason.ALREADY_HANDLED,
    ],
    "Authority": [
        UniversalWorkflowReason.AUTHORIZATION_REQUIRED,
        UniversalWorkflowReason.POLICY_CONSTRAINT,
        UniversalWorkflowReason.COMPLIANCE_ISSUE,
    ],
    "External": [
        UniversalWorkflowReason.EXTERNAL_DEPENDENCY,
        UniversalWorkflowReason.THIRD_PARTY_ISSUE,
    ],
    "Change": [
        UniversalWorkflowReason.REQUIREMENT_CHANGED,
        UniversalWorkflowReason.SUPERSEDED,
        UniversalWorkflowReason.CANCELLED_BY_USER,
    ],
    "Technical": [
        UniversalWorkflowReason.TECHNICAL_ISSUE,
        UniversalWorkflowReason.SYSTEM_ERROR,
    ],
    "Other": [
        UniversalWorkflowReason.MANUAL_OVERRIDE,
        UniversalWorkflowReason.SPECIAL_HANDLING,
        UniversalWorkflowReason.OTHER,
    ],
}


# Workflow-specific reason configuration
class WorkflowReasonConfig:
    """
    Configuration for workflow-specific reasons.
    Allows workflows to define their own custom reasons while still
    maintaining structure.
    """
    
    def __init__(self, workflow_type: str):
        self.workflow_type = workflow_type
        self.custom_reasons = {}
    
    def add_custom_reasons(self, action_type: str, reasons: list):
        """Add custom reasons for a specific action type in this workflow"""
        self.custom_reasons[action_type] = reasons
    
    def get_reasons_for_action(self, action_type: str):
        """Get all valid reasons for an action type"""
        # Return custom reasons if defined, otherwise use generic
        return self.custom_reasons.get(action_type, [])


# Example of workflow-specific configuration
WORKFLOW_CONFIGS = {
    "capex_approval": {
        "HOLD": [
            "BUDGET_MEETING_SCHEDULED",
            "AWAITING_VENDOR_QUOTE",
            "FINANCIAL_REVIEW",
        ],
        "REJECTED": [
            "BUDGET_EXCEEDED",
            "NOT_IN_BUDGET_PLAN",
            "ROI_TOO_LOW",
        ]
    },
    "manufacturing": {
        "HOLD": [
            "MATERIAL_SHORTAGE",
            "EQUIPMENT_MAINTENANCE",
            "QUALITY_INSPECTION",
        ],
        "REJECTED": [
            "DEFECT_FOUND",
            "SPEC_NOT_MET",
            "SAFETY_VIOLATION",
        ]
    },
    "hr_onboarding": {
        "HOLD": [
            "BACKGROUND_CHECK_PENDING",
            "AWAITING_DOCUMENTATION",
            "OFFICE_SETUP_PENDING",
        ],
        "REJECTED": [
            "BACKGROUND_CHECK_FAILED",
            "POSITION_CANCELLED",
            "CANDIDATE_WITHDREW",
        ]
    }
}