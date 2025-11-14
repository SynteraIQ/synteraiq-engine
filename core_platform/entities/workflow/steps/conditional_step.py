"""
Conditional Step - Branching Logic

Evaluates conditions and routes workflow to different paths.
"""

from pydantic import Field
from typing import Literal, Optional, Dict, Any, List
from uuid import UUID

from .base_step import BaseStepConfig
from .assignment_types import AssignmentType


class ConditionalStepConfig(BaseStepConfig):
    """
    Conditional step - evaluates conditions and branches.

    Examples:
    - If amount > ₹10 Lacs → Go to CFO approval
    - If priority = Critical → Escalate immediately
    - If department = IT → Add CTO approval
    """

    # Step type (fixed)
    type: Literal["conditional"] = "conditional"

    # Agent type (conditional steps use workflow_agent)
    agent_type: str = Field(
        default="workflow_agent",
        description="Agent type for conditional steps"
    )

    # Assignment (none - system evaluated)
    assigned_to_type: Literal[AssignmentType.NONE] = AssignmentType.NONE

    # Condition expression
    condition: str = Field(
        description="Condition expression (e.g., 'entity.amount > 1000000')"
    )

    # Branching
    on_true: Optional[str] = Field(
        default=None,
        description="Step ID to go to if condition is true"
    )

    on_false: Optional[str] = Field(
        default=None,
        description="Step ID to go to if condition is false"
    )

    # Multiple branches (alternative to on_true/on_false)
    branches: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Multiple conditional branches"
    )

    # Auto-execute
    auto_execute: bool = True

    # Status
    status: Literal["pending", "completed", "failed"] = "pending"

    # Display
    icon: str = "🔀"
    color: str = "orange"

    @property
    def description(self) -> str:
        """Generate human-readable description."""
        return f"Evaluate: {self.condition}"

    class Config:
        """Pydantic config with examples."""
        json_schema_extra = {
            "examples": [
                {
                    "id": "check_amount",
                    "name": "Check Amount Threshold",
                    "type": "conditional",
                    "assigned_to_type": "none",
                    "condition": "entity.amount > 1000000",
                    "on_true": "ceo_approval",
                    "on_false": "cfo_approval",
                    "status": "pending"
                },
                {
                    "id": "check_priority",
                    "name": "Check Priority Level",
                    "type": "conditional",
                    "assigned_to_type": "none",
                    "condition": "entity.priority == 'critical'",
                    "branches": [
                        {"condition": "entity.priority == 'critical'", "next": "urgent_approval"},
                        {"condition": "entity.priority == 'high'", "next": "fast_track_approval"},
                        {"default": "standard_approval"}
                    ]
                }
            ]
        }

