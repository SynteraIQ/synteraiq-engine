"""
Base Step Group

Base class for all workflow step groups (containers of steps).
Includes static groups (predefined steps) and dynamic groups (runtime-generated steps).
"""

from abc import ABC
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Literal


class BaseStepGroup(BaseModel, ABC):
    """
    Abstract base class for all workflow step groups.

    Step groups are containers that hold multiple steps and control their execution.

    Types of step groups:
    - Static groups: Steps defined at design time (e.g., "Onboarding Tasks")
    - Dynamic groups: Steps generated at runtime (e.g., ApprovalChainStep)

    ALL step group types inherit from this and get:
    - Child steps management (steps list)
    - Execution control (sequential, parallel, dynamic)
    - Group-level configuration (stop_on_failure, max_parallel)
    - Display properties (icon, color, description)
    - Metadata storage

    Child classes add their specific fields and behaviors.
    """

    # ========== Group Identification ==========
    id: str = Field(description="Unique step group ID within workflow")
    name: str = Field(description="Human-readable group name")
    type: str = Field(description="Step group type (step_group, approval_chain, etc.)")

    # ========== Execution Configuration ==========
    execution_type: Literal["sequential", "parallel", "dynamic"] = Field(
        default="sequential",
        description="How child steps execute: sequential (one-by-one), parallel (concurrent), dynamic (conditional)"
    )

    # ========== Child Steps ==========
    steps: List[Any] = Field(
        default_factory=list,
        description="Child steps in this group (can be empty for dynamic groups, populated at runtime)"
    )

    # ========== Execution Control ==========
    stop_on_failure: bool = Field(
        default=True,
        description="Stop executing remaining steps if one fails (sequential execution only)"
    )

    max_parallel: Optional[int] = Field(
        default=None,
        description="Maximum number of parallel steps (for parallel execution, None = unlimited)"
    )

    # ========== Ordering ==========
    sequence: Optional[int] = Field(
        default=None,
        description="Group sequence number in workflow (for ordering)"
    )

    level: Optional[int] = Field(
        default=None,
        description="Approval level (if applicable to group type)"
    )

    # ========== Display Properties ==========
    icon: str = Field(
        default="📦",
        description="Emoji/icon for UI display"
    )

    color: str = Field(
        default="gray",
        description="Color for UI (green, blue, red, yellow, gray, purple)"
    )

    description: Optional[str] = Field(
        default=None,
        description="Group description (can be auto-generated)"
    )

    # ========== Extensible Metadata ==========
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata (extensible)"
    )

    # ========== Helper Properties ==========

    @property
    def display_name(self) -> str:
        """Display name with icon."""
        return f"{self.icon} {self.name}"

    @property
    def is_dynamic(self) -> bool:
        """Check if this is a dynamic group (steps generated at runtime)."""
        # Override in subclasses
        return False

    @property
    def step_count(self) -> int:
        """Number of steps in this group."""
        return len(self.steps)

    @property
    def is_empty(self) -> bool:
        """Check if group has no steps."""
        return len(self.steps) == 0

    @property
    def is_sequential(self) -> bool:
        """Check if group executes sequentially."""
        return self.execution_type == "sequential"

    @property
    def is_parallel(self) -> bool:
        """Check if group executes in parallel."""
        return self.execution_type == "parallel"

    class Config:
        """Pydantic config."""
        use_enum_values = True  # Serialize enums as values
        validate_assignment = True  # Run validators
