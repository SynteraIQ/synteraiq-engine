"""
Notification type definitions for CapEx workflow notifications.
"""
from enum import Enum


class NotificationType(str, Enum):
    """
    Enum for all notification types across CapEx modules.
    Each type maps to a specific workflow event that triggers notifications.
    """

    # ========== AOP Module ==========
    AOP_UPLOAD_SUCCESS = "aop_upload_success"       # AOP Data Upload Successful
    AOP_UPLOAD_FAILURE = "aop_upload_failure"       # AOP Data Upload Failed – Validation Errors
    UNBUDGETED_PROJECT_CREATED = "unbudgeted_project_created"  # Unbudgeted AOP project with zero total planned – notify HOD/SPG

    # ========== Proposals Module ==========
    PROPOSAL_SUBMITTED = "proposal_submitted"       # Proposal Submitted Successfully
    PROPOSAL_ASSIGNED = "proposal_assigned"         # New Proposal Awaiting Your Approval
    PROPOSAL_REJECTED = "proposal_rejected"         # Proposal Status Update – Rejected
    PROPOSAL_HELD = "proposal_held"                 # Proposal Status Update – Held
    PROPOSAL_RELEASED = "proposal_released"         # Proposal released from hold → pending approval
    PROPOSAL_APPROVED = "proposal_approved"         # Proposal Approved
    PROPOSAL_STATUS_CHANGED = "proposal_status_changed"  # Proposal Status Updated

    # Cross Utilization
    CROSS_UTIL_RAISED = "cross_util_raised"         # Cross Utilization request raised by {dept}
    CROSS_UTIL_ALLOCATED = "cross_util_allocated"   # Request raised by SPG to cross-utilize from {project}
    CROSS_UTIL_DECISION = "cross_util_decision"     # Your request for cross-utilization approved/rejected

    # ========== Approval Module ==========
    APPROVAL_ASSIGNED = "approval_assigned"         # Approval Request Assigned
    MEETING_REQUESTED = "meeting_requested"         # Meeting Requested by Approver
    QUESTION_POSTED = "question_posted"             # Query Raised on Proposal
    PROPOSAL_RESUBMITTED = "proposal_resubmitted"   # Proposal Resubmitted

    # ========== IO/WBS Module ==========
    IOWBS_SUBMITTED = "iowbs_submitted"             # IO/WBS initiated by {dept}
    IOWBS_GENERATED = "iowbs_generated"             # IO/WBS generated for your proposal

    # ========== User Management ==========
    ROLE_CHANGED = "role_changed"                   # Role Updated in Capex to {role}


class NotificationChannel(str, Enum):
    """
    Available notification delivery channels.
    """
    EMAIL = "email"
    IN_APP = "in_app"
    TEAMS = "teams"


class NotificationPriority(str, Enum):
    """
    Notification priority levels.
    """
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class NotificationCategory(str, Enum):
    """
    Categories for grouping notifications.
    """
    AOP = "aop"
    PROPOSAL = "proposal"
    APPROVAL = "approval"
    IOWBS = "iowbs"
    USER = "user"
    SYSTEM = "system"


# Mapping of notification types to their categories
NOTIFICATION_TYPE_CATEGORY = {
    NotificationType.AOP_UPLOAD_SUCCESS: NotificationCategory.AOP,
    NotificationType.AOP_UPLOAD_FAILURE: NotificationCategory.AOP,
    NotificationType.UNBUDGETED_PROJECT_CREATED: NotificationCategory.AOP,

    NotificationType.PROPOSAL_SUBMITTED: NotificationCategory.PROPOSAL,
    NotificationType.PROPOSAL_ASSIGNED: NotificationCategory.PROPOSAL,
    NotificationType.PROPOSAL_REJECTED: NotificationCategory.PROPOSAL,
    NotificationType.PROPOSAL_HELD: NotificationCategory.PROPOSAL,
    NotificationType.PROPOSAL_RELEASED: NotificationCategory.PROPOSAL,
    NotificationType.PROPOSAL_APPROVED: NotificationCategory.PROPOSAL,
    NotificationType.PROPOSAL_STATUS_CHANGED: NotificationCategory.PROPOSAL,
    NotificationType.CROSS_UTIL_RAISED: NotificationCategory.PROPOSAL,
    NotificationType.CROSS_UTIL_ALLOCATED: NotificationCategory.PROPOSAL,
    NotificationType.CROSS_UTIL_DECISION: NotificationCategory.PROPOSAL,

    NotificationType.APPROVAL_ASSIGNED: NotificationCategory.APPROVAL,
    NotificationType.MEETING_REQUESTED: NotificationCategory.APPROVAL,
    NotificationType.QUESTION_POSTED: NotificationCategory.APPROVAL,
    NotificationType.PROPOSAL_RESUBMITTED: NotificationCategory.APPROVAL,

    NotificationType.IOWBS_SUBMITTED: NotificationCategory.IOWBS,
    NotificationType.IOWBS_GENERATED: NotificationCategory.IOWBS,

    NotificationType.ROLE_CHANGED: NotificationCategory.USER,
}


# Default priority for each notification type
NOTIFICATION_TYPE_PRIORITY = {
    NotificationType.AOP_UPLOAD_SUCCESS: NotificationPriority.NORMAL,
    NotificationType.AOP_UPLOAD_FAILURE: NotificationPriority.HIGH,
    NotificationType.UNBUDGETED_PROJECT_CREATED: NotificationPriority.HIGH,

    NotificationType.PROPOSAL_SUBMITTED: NotificationPriority.NORMAL,
    NotificationType.PROPOSAL_ASSIGNED: NotificationPriority.HIGH,
    NotificationType.PROPOSAL_REJECTED: NotificationPriority.HIGH,
    NotificationType.PROPOSAL_HELD: NotificationPriority.NORMAL,
    NotificationType.PROPOSAL_RELEASED: NotificationPriority.NORMAL,
    NotificationType.PROPOSAL_APPROVED: NotificationPriority.HIGH,
    NotificationType.PROPOSAL_STATUS_CHANGED: NotificationPriority.NORMAL,
    NotificationType.CROSS_UTIL_RAISED: NotificationPriority.HIGH,
    NotificationType.CROSS_UTIL_ALLOCATED: NotificationPriority.HIGH,
    NotificationType.CROSS_UTIL_DECISION: NotificationPriority.HIGH,

    NotificationType.APPROVAL_ASSIGNED: NotificationPriority.HIGH,
    NotificationType.MEETING_REQUESTED: NotificationPriority.NORMAL,
    NotificationType.QUESTION_POSTED: NotificationPriority.NORMAL,
    NotificationType.PROPOSAL_RESUBMITTED: NotificationPriority.HIGH,

    NotificationType.IOWBS_SUBMITTED: NotificationPriority.NORMAL,
    NotificationType.IOWBS_GENERATED: NotificationPriority.HIGH,

    NotificationType.ROLE_CHANGED: NotificationPriority.HIGH,
}
