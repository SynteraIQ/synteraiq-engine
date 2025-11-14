"""
Automation Step - System-Executed Step

Auto-executed steps for system actions like validation, budget checks, notifications.
"""

from pydantic import Field
from typing import Literal, Optional, Dict, Any
from uuid import UUID

from .base_step import BaseStepConfig
from .assignment_types import AssignmentType


class AutomationStepConfig(BaseStepConfig):
    """
    Automation step - system-executed action.

    No human interaction needed.
    Examples: budget validation, send notification, update status, allocate resources.
    """

    # Step type (fixed)
    type: Literal["automation"] = "automation"

    # Agent type (automation steps use entity_agent)
    agent_type: str = Field(
        default="entity_agent",
        description="Agent type for automation steps"
    )

    # Assignment (always none - system executed)
    assigned_to_type: Literal[AssignmentType.NONE] = AssignmentType.NONE

    # Automation action
    action: str = Field(
        description="Action to execute (e.g., 'budget.validate', 'email.send', 'status.update')"
    )

    # Action parameters
    action_params: Dict[str, Any] = Field(
        default_factory=dict,
        description="Parameters for the action"
    )

    # Auto-execute
    auto_execute: bool = True

    # Status (pending until executed, then completed/failed)
    status: Literal["pending", "running", "completed", "failed"] = "pending"

    # Display
    icon: str = "⚙️"
    color: str = "purple"

    # Error handling
    retry_on_failure: bool = Field(
        default=True,
        description="Whether to retry if action fails"
    )

    max_retries: int = Field(
        default=3,
        description="Maximum retry attempts"
    )

    @property
    def description(self) -> str:
        """Generate human-readable description."""
        return f"System action: {self.action}"

    class Config:
        """Pydantic config with examples."""
        json_schema_extra = {
            "examples": [
                {
                    "id": "validate_budget",
                    "name": "Validate Budget Availability",
                    "type": "automation",
                    "assigned_to_type": "none",
                    "action": "budget.validate",
                    "action_params": {
                        "check_type": "availability",
                        "fail_on_shortage": True
                    },
                    "auto_execute": True,
                    "status": "pending"
                },
                {
                    "id": "send_approval_email",
                    "name": "Send Approval Notification",
                    "type": "automation",
                    "assigned_to_type": "none",
                    "action": "email.send",
                    "action_params": {
                        "template": "approval_request",
                        "to": "approvers"
                    },
                    "auto_execute": True,
                    "status": "pending"
                }
            ]
        }

