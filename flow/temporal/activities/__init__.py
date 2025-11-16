"""
Temporal activity definitions.

Activities are the building blocks of workflows, organized by concern:
- execution.py: Step execution and validation
- workflow_persistence.py: Workflow and step state persistence
- workflow_tracking.py: Event tracking and step status updates
- notifications.py: Sending notifications via various channels
- approval_persistence.py: Approval request updates
"""

# Execution activities
from flow.temporal.activities.execution import (
    run_step_activity,
    execute_step_activity,
    validate_step_activity,
    get_agent_info_activity
)

# Notification activities
from flow.temporal.activities.notifications import (
    send_notification_activity,
    send_bulk_notifications_activity,
    send_approval_request_activity,
    send_workflow_status_activity,
    send_approval_decision_notification_activity,
    send_approval_timeout_notification_activity
)

# Approval persistence activities
from flow.temporal.activities.approval_persistence import (
    update_approval_request_activity
)

# Workflow tracking activities (event tracking and step status)
from flow.temporal.activities.workflow_tracking import (
    track_workflow_event_activity,
    update_step_status_activity
)

# Workflow persistence activities (step recording)
from flow.temporal.activities.workflow_persistence import (
    record_step_started,
    record_step_completed,
    record_workflow_started,
    record_workflow_held,
    record_workflow_released,
    get_workflow_step_statuses
)

# NOTE: CapEx-specific activities are in flow.temporal.activities.capex_activities
# Import them directly from that module to maintain clean separation

# Backward compatibility aliases
send_approval_notification_activity = send_approval_request_activity

# Placeholder for cleanup activity (if not implemented yet)
from temporalio import activity

@activity.defn(name="cleanup_workflow_resources_activity")
async def cleanup_workflow_resources_activity(workflow_run_id: str) -> None:
    """Cleanup workflow resources (placeholder implementation)."""
    # No-op placeholder to satisfy worker registration; expand as needed.
    return None

__all__ = [
    # Execution
    "run_step_activity",
    "execute_step_activity",
    "validate_step_activity",
    "get_agent_info_activity",

    # Notifications
    "send_notification_activity",
    "send_bulk_notifications_activity",
    "send_approval_request_activity",
    "send_workflow_status_activity",
    "send_approval_decision_notification_activity",
    "send_approval_timeout_notification_activity",

    # Approval Persistence
    "update_approval_request_activity",

    # Workflow Tracking
    "track_workflow_event_activity",
    "update_step_status_activity",

    # Workflow Persistence
    "record_step_started",
    "record_step_completed",
    "get_workflow_step_statuses",
    "record_workflow_started",
    "record_workflow_held",
    "record_workflow_released",

    # Backward compatibility
    "send_approval_notification_activity",
    "cleanup_workflow_resources_activity"
]
