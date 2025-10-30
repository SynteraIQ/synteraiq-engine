"""
Temporal activity definitions.

Activities are the building blocks of workflows, organized by concern:
- execution.py: Step execution and validation
- persistence.py: Database operations for workflow state
- notifications.py: Sending notifications via various channels
- rules.py: Rule evaluation for conditional logic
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
    send_workflow_status_activity
)

# Entity update activities
from flow.temporal.activities.entity_updates import (
    update_entity_status_activity
)

# Approval persistence activities
from flow.temporal.activities.approval_persistence import (
    update_approval_request_activity
)

# Workflow persistence activities
from flow.temporal.activities.workflow_persistence import (
    track_workflow_event_activity,
    update_workflow_state_activity
)

# Decision handler activities (post-approval business logic)
from flow.temporal.activities.decision_handler import (
    handle_approval_decision_activity,
    handle_rejection_decision_activity
)

# Backward compatibility aliases
track_event_activity = track_workflow_event_activity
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
    
    # Entity Updates
    "update_entity_status_activity",
    
    # Approval Persistence
    "update_approval_request_activity",
    
    # Workflow Persistence
    "track_workflow_event_activity",
    "update_workflow_state_activity",
    
    # Decision Handlers
    "handle_approval_decision_activity",
    "handle_rejection_decision_activity",
    
    # Backward compatibility
    "track_event_activity",
    "send_approval_notification_activity",
    "cleanup_workflow_resources_activity"
]