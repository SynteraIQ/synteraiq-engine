"""
Example event definitions.

Shows how to define events that can be broadcast to workflows.
"""
from pydantic import BaseModel, Field

from flow.events.base import BaseEvent, EventType
from flow.events.registry import register_event


@register_event("payment_received")
class PaymentReceivedEvent(BaseEvent):
    """
    Event triggered when a payment is received.
    
    This event can be broadcast to all running workflows that
    are listening for payment events.
    """
    
    event_name = "payment_received"
    description = "Triggered when a payment is received"
    event_type = EventType.WEBHOOK
    signal_name = "payment_signal"  # Optional: custom signal name
    
    class Payload(BaseModel):
        payment_id: str = Field(..., description="Payment ID")
        amount: float = Field(..., description="Payment amount")
        user_id: str = Field(..., description="User who made payment")
        currency: str = Field(default="USD", description="Currency code")


@register_event("approval_decision")
class ApprovalDecisionEvent(BaseEvent):
    """
    Event triggered when an approval decision is made.
    
    Workflows waiting for approval can listen for this event.
    """
    
    event_name = "approval_decision"
    description = "Triggered when approval decision is made"
    event_type = EventType.EXTERNAL
    
    class Payload(BaseModel):
        approval_id: str = Field(..., description="Approval request ID")
        decision: str = Field(..., description="Decision: approved or rejected")
        approver_id: str = Field(..., description="User who approved")
        comment: str = Field(default="", description="Optional comment")


@register_event("workflow_trigger")
class WorkflowTriggerEvent(BaseEvent):
    """
    Generic event to trigger workflow actions.
    """
    
    event_name = "workflow_trigger"
    description = "Generic trigger event for workflows"
    event_type = EventType.INTERNAL
    
    class Payload(BaseModel):
        trigger_type: str = Field(..., description="Type of trigger")
        data: dict = Field(default_factory=dict, description="Event data")

