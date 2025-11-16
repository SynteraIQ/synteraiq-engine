"""
Approval Chain Step - Composite Step for Dynamic Approval Chains

A composite step type that expands into multiple approval steps at runtime
based on a strategy (e.g., approval matrix, multi-department approvals).

This step type is a PLACEHOLDER at design time and EXPANDS at runtime.
"""

from pydantic import Field
from typing import Literal, Dict, Any

from .base_step import BaseStep
from .assignment_types import NoAssignment


class ApprovalChainStep(BaseStep):
    """
    Approval chain composite step - expands into multiple approval steps at runtime.

    This is a PLACEHOLDER step in the workflow definition that gets expanded
    into concrete approval steps during workflow execution based on the strategy.

    Key characteristics:
    - Design-time: Single placeholder step in workflow definition
    - Runtime: Expands into 1-N approval steps based on context
    - Strategy-based: Pluggable expansion logic (approval_matrix, multi_hod, etc.)
    - Entity-aware: Strategies load triggering entity directly, no path configuration needed

    Supported strategies:
    - approval_matrix: Query approval matrix based on entity attributes (amount, category, etc.)
    - multi_hod: Multiple HoD approvals for departments (from workflow context)

    Usage:
        # In workflow definition (design-time):
        approval_chain = ApprovalChainStep(
            id="main_approvals",
            name="Senior Management Approval",
            type="approval_chain",
            strategy="approval_matrix",
            assignment=NoAssignment(),  # No direct assignment (expands at runtime)
            level=2
        )

        # At runtime:
        # - Executor loads triggering entity (e.g., CapExProposal)
        # - Calls ApprovalMatrixStrategy.expand(entity)
        # - Strategy extracts amount, category from entity
        # - Queries approval matrix with entity attributes
        # - Returns: [GM, VP, CEO] approval steps based on matrix
        # - These steps are created and executed sequentially
    """

    # Step type (fixed)
    type: Literal["approval_chain"] = "approval_chain"

    # Agent type (approval chain executor)
    agent_type: str = Field(
        default="approval_chain_executor",
        description="Agent type for approval chain expansion"
    )

    # Strategy to use for expansion
    strategy: str = Field(
        description="Strategy name: 'approval_matrix', 'multi_hod', etc."
    )

    # Strategy-specific configuration
    config: Dict[str, Any] = Field(
        default_factory=dict,
        description="Strategy-specific configuration (e.g., parallel: true, departments_source: 'cross_util.donor_departments')"
    )

    # Assignment (always NoAssignment - assignment happens in expanded steps)
    assignment: NoAssignment = Field(
        default_factory=NoAssignment,
        description="Approval chain has no direct assignment (expanded steps have assignments)"
    )

    # Approval level for expanded steps
    level: int = Field(
        description="Approval level for all expanded steps"
    )

    # Status (composite step statuses)
    status: Literal[
        "pending",      # Not yet expanded
        "expanding",    # Currently expanding
        "in_progress",  # Expanded steps running
        "completed",    # All expanded steps completed
        "failed"        # Expansion or execution failed
    ] = "pending"

    # Display
    icon: str = "🔗"
    color: str = "purple"

    @property
    def description(self) -> str:
        """Generate description based on strategy."""
        strategy_descriptions = {
            "approval_matrix": "Approval chain based on approval matrix configuration",
            "multi_hod": "Multiple Head of Department approvals",
        }
        return strategy_descriptions.get(
            self.strategy,
            f"Approval chain using {self.strategy} strategy"
        )

    class Config:
        """Pydantic config with examples."""
        json_schema_extra = {
            "title": "Approval Chain Step",
            "description": "Composite step that expands into multiple approval steps at runtime",
            "examples": [
                {
                    # Approval Matrix Strategy
                    "id": "main_approvals",
                    "name": "Senior Management Approval",
                    "type": "approval_chain",
                    "strategy": "approval_matrix",
                    "config": {},
                    "assignment": {
                        "type": "none"
                    },
                    "level": 2,
                    "sequence": 2,
                    "status": "pending",
                    "icon": "🔗",
                    "color": "purple"
                },
                {
                    # Multi-HoD Strategy
                    "id": "donor_hod_approvals",
                    "name": "Donor Department HoD Approvals",
                    "type": "approval_chain",
                    "strategy": "multi_hod",
                    "config": {
                        "parallel": True,
                        "departments_source": "cross_util.donor_departments"
                    },
                    "assignment": {
                        "type": "none"
                    },
                    "level": 3,
                    "sequence": 3,
                    "status": "pending",
                    "icon": "🔗",
                    "color": "purple"
                }
            ]
        }
