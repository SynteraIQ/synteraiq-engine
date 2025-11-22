"""
Approval Step - Human Decision Step

Flexible approval step supporting all assignment strategies.
Works across all playbooks (CapEx, Procurement, Contracts, HR, etc.).
"""

from pydantic import Field
from typing import Literal, Optional, Dict, Any

from .base_step import BaseStep
from .assignment_types import UserAssignment, BusinessRoleAssignment, RoleAssignment, DynamicAssignment


class ApprovalStep(BaseStep):
    """
    Approval step - requires human decision.

    Supports ALL 5 assignment strategies:
    - USER: Specific users by ID
    - ROLE: Users with system role
    - BUSINESS_ROLE: Users with business role
    - DYNAMIC: Resolved from entity properties
    - NONE: Not applicable for approvals

    Works across all playbooks - entity-agnostic.
    """

    # Step type (fixed)
    type: Literal["approval"] = "approval"

    # Agent type (approval steps use approval_agent)
    agent_type: str = Field(
        default="approval_agent",
        description="Agent type for approval steps"
    )

    # Approval level (for ordering)
    level: Optional[int] = Field(
        default=None,
        description="Approval level (1, 2, 3, ...). Defaults to sequence number if not provided."
    )

    level_order: Optional[int] = Field(
        default=1,
        description="Order within level (for parallel approvals at same level). Defaults to 1 if not provided."
    )

    # Status (approval-specific)
    status: Literal[
        "pending",
        "in_progress",
        "completed",
        "approved",
        "rejected",
        "on_hold",
        "delegated"
    ] = "pending"

    # Decision logic (when multiple approvers)
    decision_type: Literal["any", "all", "majority"] = Field(
        default="any",
        description="How decision is made with multiple approvers"
    )

    # SLA (default 72 hours for approvals)
    sla_hours: int = Field(
        default=72,
        description="SLA in hours for this approval"
    )

    # Display (approval-specific)
    icon: str = "✅"
    color: str = "blue"

    # Approval metadata
    approval_type: Optional[str] = Field(
        default=None,
        description="Type of approval (budget, legal, technical, etc.)"
    )

    requires_comments: bool = Field(
        default=False,
        description="Whether comments are mandatory"
    )

    allows_delegation: bool = Field(
        default=True,
        description="Whether this approval can be delegated"
    )

    # Conditional approval (optional)
    conditional_on: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Conditions that must be met (optional)"
    )

    @property
    def description(self) -> str:
        """Generate human-readable description based on polymorphic assignment."""
        if isinstance(self.assignment, BusinessRoleAssignment):
            return f"Approval required from {self.assignment.role_code} ({self.assignment.role_name or 'Business Role'})"
        elif isinstance(self.assignment, RoleAssignment):
            return f"Approval required from {self.assignment.role_slug} role"
        elif isinstance(self.assignment, DynamicAssignment):
            return f"Approval required from {self.assignment.path}"
        elif isinstance(self.assignment, UserAssignment):
            return f"Approval required from {len(self.assignment.users)} user(s)"
        else:
            level_str = f"level {self.level}" if self.level is not None else "pending level assignment"
            return f"Approval required at {level_str}"

    class Config:
        """Pydantic config with examples."""
        json_schema_extra = {
            "title": "Approval Step",
            "description": "Human approval decision step",
            "examples": [
                {
                    # Business Role Assignment
                    "id": "cfo_approval",
                    "name": "CFO Approval",
                    "type": "approval",
                    "assignment": {
                        "type": "business_role",
                        "role_code": "CFO",
                        "role_id": "uuid-here",
                        "role_name": "Chief Financial Officer"
                    },
                    "level": 2,
                    "level_order": 1,
                    "status": "pending",
                    "decision_type": "any",
                    "sla_hours": 48,
                    "icon": "✅",
                    "color": "blue",
                    "approval_type": "budget",
                    "requires_comments": True
                },
                {
                    # Dynamic Assignment
                    "id": "dept_head_approval",
                    "name": "Department Head Approval",
                    "type": "approval",
                    "assignment": {
                        "type": "dynamic",
                        "path": "entity.department.head"
                    },
                    "level": 1,
                    "level_order": 1,
                    "status": "pending"
                },
                {
                    # User Assignment
                    "id": "ceo_approval",
                    "name": "CEO Final Approval",
                    "type": "approval",
                    "assignment": {
                        "type": "user",
                        "users": ["ceo-user-uuid"]
                    },
                    "level": 3,
                    "level_order": 1,
                    "status": "pending"
                },
                {
                    # Role Assignment
                    "id": "admin_approval",
                    "name": "Admin Approval",
                    "type": "approval",
                    "assignment": {
                        "type": "role",
                        "role_slug": "admin"
                    },
                    "level": 1,
                    "level_order": 1,
                    "status": "pending"
                }
            ]
        }

