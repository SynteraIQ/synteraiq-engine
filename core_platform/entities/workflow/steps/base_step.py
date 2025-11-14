"""
Base Step Configuration

Abstract base class for all workflow step types.
Includes common fields like assignment, status, display properties.
"""

from abc import ABC
from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, Any, List, Literal
from uuid import UUID
from datetime import datetime

from .assignment_types import Assignment


class BaseStepConfig(BaseModel, ABC):
    """
    Abstract base class for all workflow step configurations.

    ALL step types inherit from this and get:
    - Assignment fields (5 types: user, role, business_role, dynamic, none)
    - Status management
    - Display properties (icon, color, description)
    - Metadata storage

    Child classes just add their specific fields.
    """

    # ========== Step Identification ==========
    id: str = Field(description="Unique step ID within workflow")
    name: str = Field(description="Human-readable step name")
    type: str = Field(description="Step type (trigger, approval, automation, etc.)")

    # ========== Agent Configuration ==========
    agent_type: Optional[str] = Field(
        default=None,
        description="Agent type to execute this step (defaults per step type if not specified)"
    )

    # ========== Assignment (Polymorphic - Clean!) ==========
    assignment: Assignment = Field(
        discriminator='type',
        description="Step assignment (polymorphic: user, role, business_role, dynamic, none)"
    )

    # ========== Status Management ==========
    status: str = Field(
        default="pending",
        description="Current step status"
    )

    # ========== Ordering ==========
    sequence: Optional[int] = Field(
        default=None,
        description="Step sequence number (for ordering)"
    )

    level: Optional[int] = Field(
        default=None,
        description="Approval level (if applicable)"
    )

    level_order: Optional[int] = Field(
        default=None,
        description="Order within approval level"
    )

    # ========== SLA/Timing ==========
    sla_hours: Optional[int] = Field(
        default=None,
        description="SLA in hours (optional)"
    )

    # ========== Display Properties ==========
    icon: str = Field(
        default="📋",
        description="Emoji/icon for UI display"
    )

    color: str = Field(
        default="gray",
        description="Color for UI (green, blue, red, yellow, gray)"
    )

    description: Optional[str] = Field(
        default=None,
        description="Step description (can be auto-generated)"
    )

    # ========== Extensible Metadata ==========
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata (extensible)"
    )

    # ========== Helper Properties ==========

    @property
    def assignment_type(self) -> str:
        """Get assignment type as string (backward compatibility)."""
        return self.assignment.type

    @property
    def is_assigned_to_user(self) -> bool:
        """Check if assigned to specific users."""
        from .assignment_types import UserAssignment
        return isinstance(self.assignment, UserAssignment)

    @property
    def is_runtime_resolution(self) -> bool:
        """Check if assignment requires runtime resolution."""
        from .assignment_types import RoleAssignment, BusinessRoleAssignment, DynamicAssignment
        return isinstance(self.assignment, (RoleAssignment, BusinessRoleAssignment, DynamicAssignment))

    # ========== Helper Properties ==========

    @property
    def display_name(self) -> str:
        """Display name with icon."""
        return f"{self.icon} {self.name}"

    @property
    def is_auto_complete(self) -> bool:
        """Check if step is auto-completed."""
        return self.status == "completed"

    @property
    def requires_human_action(self) -> bool:
        """Check if step requires human action."""
        return self.assigned_to_type != AssignmentType.NONE

    def get_assignment_source(self) -> Optional[Any]:
        """
        Get the assignment source value based on type.

        Returns:
            The value of whichever assignment field is active
        """
        if self.assigned_to_type == AssignmentType.USER:
            return self.assigned_to_users
        elif self.assigned_to_type == AssignmentType.ROLE:
            return self.assigned_to_role
        elif self.assigned_to_type == AssignmentType.BUSINESS_ROLE:
            return self.assigned_to_business_role
        elif self.assigned_to_type == AssignmentType.DYNAMIC:
            return self.assigned_to_dynamic
        else:
            return None

    class Config:
        """Pydantic config."""
        use_enum_values = True  # Serialize enums as values
        validate_assignment = True  # Run validators

