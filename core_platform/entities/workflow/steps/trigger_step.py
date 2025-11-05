"""
Trigger Step - Workflow Initiation Step

Entity-agnostic step that shows who/what initiated the workflow.
Works for any entity type (Proposal, PO, Contract, Leave Request, etc.).
"""

from pydantic import Field
from typing import Literal, Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime

from .base_step import BaseStepConfig
from .assignment_types import AssignmentType


class TriggerStepConfig(BaseStepConfig):
    """
    Workflow trigger step - shows who initiated the workflow.

    Entity-agnostic: Works for ANY entity type across all playbooks.
    Always auto-completed with status='completed'.

    Usage Examples:
    - CapEx: "Proposal Submitted by Roja Rani"
    - Procurement: "PO Created by Procurement Team"
    - Contracts: "Contract Submitted for Review by Legal"
    - HR: "Leave Requested by Employee"
    - Finance: "Invoice Submitted for Approval"
    """

    # Step type (fixed)
    type: Literal["trigger"] = "trigger"

    # Assignment (always user - the initiator)
    assigned_to_type: Literal[AssignmentType.USER] = AssignmentType.USER
    assigned_to_users: list[UUID] = Field(description="Initiator user ID")

    # Entity context (generic - works for any entity)
    entity_type: str = Field(
        description="Entity type (CapExProposal, PurchaseOrder, Contract, LeaveRequest, etc.)"
    )
    entity_id: UUID = Field(
        description="Entity ID"
    )
    entity_number: str = Field(
        description="Human-readable entity ID (CAPEX-2025-001, PO-2025-001, etc.)"
    )
    entity_name: Optional[str] = Field(
        default=None,
        description="Entity title/name/description if applicable"
    )

    # Initiator details (always a user)
    initiator_id: UUID = Field(
        description="User ID who initiated the workflow"
    )
    initiator_name: str = Field(
        description="Full name of initiator"
    )
    initiator_email: Optional[str] = Field(
        default=None,
        description="Email of initiator"
    )
    initiator_role: Optional[str] = Field(
        default=None,
        description="Role of initiator at time of submission"
    )

    # Trigger context
    trigger_type: Literal["manual", "auto", "scheduled", "api"] = Field(
        default="manual",
        description="How workflow was triggered"
    )
    triggered_at: datetime = Field(
        description="When workflow was triggered"
    )
    trigger_reason: Optional[str] = Field(
        default=None,
        description="Why workflow was triggered (optional)"
    )

    # Status (always completed - trigger is a record of past action, not future action)
    status: Literal["completed"] = Field(
        default="completed",
        description="Trigger steps are always completed (they record what already happened)"
    )

    # Auto-complete flag
    auto_complete: bool = True

    # Display (can be customized per playbook)
    icon: str = "🚀"
    color: str = "green"

    @property
    def description(self) -> str:
        """
        Generate human-readable description.

        Format: "{entity_number} [{entity_name}] submitted by {initiator_name}"
        """
        base = self.entity_number
        if self.entity_name:
            base += f" ({self.entity_name})"
        return f"{base} submitted by {self.initiator_name}"

    class Config:
        """Pydantic config with examples."""
        json_schema_extra = {
            "title": "Trigger Step",
            "description": "Shows who initiated the workflow",
            "examples": [
                {
                    # CapEx Example
                    "id": "trigger_submit",
                    "name": "Proposal Submitted",
                    "type": "trigger",
                    "entity_type": "CapExProposal",
                    "entity_id": "74fd7960-f189-4bae-a576-4b631796e85a",
                    "entity_number": "CAPEX-2025-001",
                    "entity_name": "Airport Expansion Project",
                    "initiator_id": "3e737000-b486-4056-8e2f-b8c1a085d020",
                    "initiator_name": "Roja Rani",
                    "initiator_email": "roja@example.com",
                    "initiator_role": "Project Manager",
                    "trigger_type": "manual",
                    "triggered_at": "2025-11-04T09:32:16Z",
                    "assigned_to_type": "user",
                    "assigned_to_users": ["3e737000-b486-4056-8e2f-b8c1a085d020"],
                    "status": "completed"
                },
                {
                    # Purchase Order Example
                    "id": "trigger_submit",
                    "name": "Purchase Order Created",
                    "type": "trigger",
                    "entity_type": "PurchaseOrder",
                    "entity_id": "uuid",
                    "entity_number": "PO-2025-001",
                    "entity_name": "Office Supplies",
                    "initiator_id": "user-uuid",
                    "initiator_name": "Procurement Team",
                    "trigger_type": "manual",
                    "triggered_at": "2025-11-04T10:00:00Z",
                    "assigned_to_type": "user",
                    "assigned_to_users": ["user-uuid"],
                    "status": "completed"
                }
            ]
        }

