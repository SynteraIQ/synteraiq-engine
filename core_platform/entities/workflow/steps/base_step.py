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

from .assignment_types import AssignmentType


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

    # ========== Assignment (Common to All Steps) ==========
    assigned_to_type: AssignmentType = Field(
        description="How assignees are determined"
    )

    # Assignment targets (ONE will be populated based on assigned_to_type)
    assigned_to_users: Optional[List[UUID]] = Field(
        default=None,
        description="User IDs (if assigned_to_type=USER)"
    )

    assigned_to_role: Optional[str] = Field(
        default=None,
        description="System role slug (if assigned_to_type=ROLE)"
    )

    assigned_to_business_role: Optional[str] = Field(
        default=None,
        description="Business role name (if assigned_to_type=BUSINESS_ROLE)"
    )

    assigned_to_dynamic: Optional[str] = Field(
        default=None,
        description="Dot notation path (if assigned_to_type=DYNAMIC)"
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

    # ========== Validators ==========

    @validator('assigned_to_users')
    def validate_user_assignment(cls, v, values):
        """Ensure assigned_to_users is provided if type=USER."""
        if values.get('assigned_to_type') == AssignmentType.USER:
            if not v or len(v) == 0:
                raise ValueError("assigned_to_users required for USER assignment type")
        return v

    @validator('assigned_to_role')
    def validate_role_assignment(cls, v, values):
        """Ensure assigned_to_role is provided if type=ROLE."""
        if values.get('assigned_to_type') == AssignmentType.ROLE:
            if not v:
                raise ValueError("assigned_to_role required for ROLE assignment type")
        return v

    @validator('assigned_to_business_role')
    def validate_business_role_assignment(cls, v, values):
        """Ensure assigned_to_business_role is provided if type=BUSINESS_ROLE."""
        if values.get('assigned_to_type') == AssignmentType.BUSINESS_ROLE:
            if not v:
                raise ValueError("assigned_to_business_role required for BUSINESS_ROLE assignment type")
        return v

    @validator('assigned_to_dynamic')
    def validate_dynamic_assignment(cls, v, values):
        """Ensure assigned_to_dynamic is provided if type=DYNAMIC."""
        if values.get('assigned_to_type') == AssignmentType.DYNAMIC:
            if not v:
                raise ValueError("assigned_to_dynamic required for DYNAMIC assignment type")
        return v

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

