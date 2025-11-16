"""
Approval Chain Step - Dynamic Step Group for Approval Chains

A dynamic step group that expands into multiple approval steps at runtime
based on a strategy (e.g., approval matrix, multi-department approvals).

This step group is a CONTAINER at design time and EXPANDS at runtime.
"""

from pydantic import Field
from typing import Literal, Dict, Any, List

from core_platform.entities.base import BaseStepGroup


class ApprovalChainStep(BaseStepGroup):
    """
    Approval chain dynamic step group - expands into multiple approval steps at runtime.

    This is a DYNAMIC STEP GROUP that acts as a container for approval steps.

    Key characteristics:
    - Design-time: Empty step group in workflow definition (steps=[])
    - Runtime: Expands into 1-N approval steps based on strategy and context
    - Strategy-based: Pluggable expansion logic (approval_matrix, multi_hod, etc.)
    - Entity-aware: Strategies load triggering entity directly, no path configuration needed
    - Logical container: No step_run created for the group itself, only for child approvals

    Supported strategies:
    - approval_matrix: Query approval matrix based on entity attributes (amount, category, etc.)
    - multi_hod: Multiple HoD approvals for departments (from workflow context)

    Usage:
        # In workflow definition (design-time):
        approval_chain = ApprovalChainStep(
            id="main_approvals",
            name="Senior Management Approval",
            type="approval_chain",
            execution_type="sequential",
            steps=[],  # Empty - populated at runtime
            strategy="approval_matrix",
            level=2
        )

        # At runtime:
        # - Executor detects approval_chain group in workflow definition
        # - Calls ApprovalMatrixStrategy.expand(entity)
        # - Strategy queries approval matrix, returns: [GM, VP, CEO]
        # - Creates step_runs for GM, VP, CEO (with parent_group_id pointing to approval_chain)
        # - Executes steps sequentially
        # - NO step_run created for approval_chain itself (logical container only)
    """

    # ========== Group Type (Fixed) ==========
    type: Literal["approval_chain"] = "approval_chain"

    # ========== Execution Type (Fixed to Sequential) ==========
    execution_type: Literal["sequential"] = "sequential"

    # ========== Child Steps (Empty at Design Time) ==========
    steps: List[Any] = Field(
        default_factory=list,
        description="Child approval steps (empty at design time, populated at runtime during expansion)"
    )

    # ========== Expansion Strategy ==========
    strategy: str = Field(
        description="Strategy name for expansion: 'approval_matrix', 'multi_hod', etc."
    )

    # ========== Strategy Configuration ==========
    expansion_config: Dict[str, Any] = Field(
        default_factory=dict,
        description="Strategy-specific configuration (e.g., cross_util_type, departments_source)"
    )

    # ========== Group Level ==========
    level: int = Field(
        description="Approval level for all expanded steps"
    )

    # ========== Display Properties ==========
    icon: str = "🔗"
    color: str = "purple"

    # ========== Dynamic Group Flag ==========
    @property
    def is_dynamic(self) -> bool:
        """This is a dynamic group - steps generated at runtime."""
        return True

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
            "title": "Approval Chain Step Group",
            "description": "Dynamic step group that expands into multiple approval steps at runtime",
            "examples": [
                {
                    # Approval Matrix Strategy
                    "id": "main_approvals",
                    "name": "Senior Management Approval",
                    "type": "approval_chain",
                    "execution_type": "sequential",
                    "steps": [],  # Empty - populated at runtime
                    "strategy": "approval_matrix",
                    "expansion_config": {},
                    "level": 2,
                    "sequence": 2,
                    "icon": "🔗",
                    "color": "purple",
                    "metadata": {
                        "matrix_id": "default_matrix",
                        "expected_levels": 3
                    }
                },
                {
                    # Multi-HoD Strategy (Cross-Util)
                    "id": "donor_hod_approvals",
                    "name": "Donor Department HoD Approvals",
                    "type": "approval_chain",
                    "execution_type": "sequential",
                    "steps": [],  # Empty - populated at runtime
                    "strategy": "multi_hod",
                    "expansion_config": {
                        "departments_source": "cross_util.donor_departments",
                        "cross_util_type": "internal"
                    },
                    "level": 3,
                    "sequence": 3,
                    "icon": "🔗",
                    "color": "purple",
                    "metadata": {
                        "is_cross_util": True
                    }
                }
            ]
        }
