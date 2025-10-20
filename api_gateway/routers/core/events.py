"""
Workflow events for core API functionality.

Event definitions that can be broadcast when core actions occur.
"""
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any

from flow.events.base import BaseEvent, EventType
from flow.events.registry import register_event


@register_event("approval_approved")
class ApprovalApprovedEvent(BaseEvent):
    """
    Event triggered when an approval is granted.
    
    This event is broadcast to all running workflows when
    a user approves a workflow step.
    """
    
    event_name = "approval_approved"
    description = "Approval granted"
    event_type = EventType.SIGNAL
    signal_name = "approval_approved"
    
    class Payload(BaseModel):
        workflow_run_id: str = Field(..., description="Workflow run ID")
        user_id: str = Field(..., description="User who approved")
        comment: Optional[str] = Field(None, description="Optional approval comment")
        metadata: Optional[Dict[str, Any]] = Field(default=None, description="Additional metadata")


@register_event("approval_rejected")
class ApprovalRejectedEvent(BaseEvent):
    """
    Event triggered when an approval is rejected.
    
    This event is broadcast to all running workflows when
    a user rejects a workflow step.
    """
    
    event_name = "approval_rejected"
    description = "Approval rejected"
    event_type = EventType.SIGNAL
    signal_name = "approval_rejected"
    
    class Payload(BaseModel):
        workflow_run_id: str = Field(..., description="Workflow run ID")
        user_id: str = Field(..., description="User who rejected")
        comment: Optional[str] = Field(None, description="Optional rejection reason")
        metadata: Optional[Dict[str, Any]] = Field(default=None, description="Additional metadata")


@register_event("workflow_step_completed")
class WorkflowStepCompletedEvent(BaseEvent):
    """
    Event triggered when a workflow step is completed.
    
    Broadcast to notify other workflows or services that
    a step has finished execution.
    """
    
    event_name = "workflow_step_completed"
    description = "Workflow step completed"
    event_type = EventType.INTERNAL
    signal_name = "step_completed"
    
    class Payload(BaseModel):
        workflow_run_id: str = Field(..., description="Workflow run ID")
        step_id: str = Field(..., description="Step ID that completed")
        step_name: str = Field(..., description="Step name")
        status: str = Field(..., description="Completion status")
        outputs: Optional[Dict[str, Any]] = Field(default=None, description="Step outputs")


@register_event("notification_sent")
class NotificationSentEvent(BaseEvent):
    """
    Event triggered when a notification is sent.
    
    Useful for tracking notification delivery and
    triggering follow-up actions.
    """
    
    event_name = "notification_sent"
    description = "Notification sent to user"
    event_type = EventType.INTERNAL
    
    class Payload(BaseModel):
        notification_id: str = Field(..., description="Notification ID")
        user_id: str = Field(..., description="Recipient user ID")
        notification_type: str = Field(..., description="Type of notification")
        title: str = Field(..., description="Notification title")
        category: Optional[str] = Field(None, description="Notification category")

