"""
Approval Chain Step - Approval Step Template for Dynamic Expansion

An approval step template that expands into N identical approval steps at runtime
based on a resolver (e.g., one step per donor department).

This is an APPROVAL STEP TEMPLATE, not a step group.
"""

from pydantic import Field
from typing import Literal, Dict, Any, List

from core_platform.entities.base import BaseStepGroup
from .assignment_types import Assignment


class ApprovalChainStep(BaseStepGroup):
    """
    Approval chain step - approval step template that expands at runtime.

    This is an APPROVAL STEP TEMPLATE that gets cloned N times based on resolver:
    - 'donors': One approval step per donor department
    - 'source': One approval step for requesting department
    - 'strategic': One approval step (account-level)

    Key characteristics:
    - Has assignment field (like ApprovalStep) - the template with role UUID
    - Has resolver field - determines how many clones to create
    - All approval step properties - cloned to each expanded step
    - No expansion_config needed - all info in assignment + resolver

    Usage:
        # In workflow definition:
        approval_chain = ApprovalChainStep(
            id="donor_hod_approvals",
            name="Donor HOD Approvals",
            type="approval_chain",
            assignment=BusinessRoleAssignment(
                type="business_role",
                role_id=uuid("..."),  # HOD role UUID
                role_code="HOD",
                role_name="Head of Department"
            ),
            resolver="donors",  # Create one step per donor department
            level=3,
            sla_hours=72
        )

        # At runtime:
        # - Strategy reads assignment (has role UUID)
        # - Strategy reads resolver ('donors')
        # - Strategy gets donor departments from current_selections
        # - Strategy creates N ApprovalStep clones (one per department)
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

    # ========== ASSIGNMENT TEMPLATE (Like ApprovalStep) ==========
    assignment: Assignment = Field(
        discriminator='type',
        description="Approval assignment template (cloned to each expanded step)"
    )

    # ========== RESOLVER (Determines Expansion) ==========
    resolver: Literal["donors", "source", "strategic", "account"] = Field(
        description="How to expand: 'donors' (N steps per dept), 'source' (1 step), 'strategic' (1 step)"
    )

    # ========== Approval Properties (Template) ==========
    sla_hours: int = Field(
        default=72,
        description="SLA in hours (cloned to each expanded step)"
    )

    allows_delegation: bool = Field(
        default=True,
        description="Whether approval can be delegated (cloned to each expanded step)"
    )

    requires_comments: bool = Field(
        default=False,
        description="Whether comments are mandatory (cloned to each expanded step)"
    )

    decision_type: Literal["any", "all", "majority"] = Field(
        default="any",
        description="How decision is made with multiple approvers (cloned to each expanded step)"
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
        """Generate description based on resolver."""
        resolver_descriptions = {
            "donors": "Approval from donor department HODs",
            "source": "Approval from requesting department",
            "strategic": "Strategic approval",
            "account": "Account-level approval"
        }
        return resolver_descriptions.get(
            self.resolver,
            f"Approval chain ({self.resolver})"
        )

    class Config:
        """Pydantic config with examples."""
        json_schema_extra = {
            "title": "Approval Chain Step Group",
            "description": "Dynamic step group that expands into multiple approval steps at runtime",
            "examples": [
                {
                    # Donor HOD Approvals
                    "id": "donor_hod_approvals",
                    "name": "Donor Department HoD Approvals",
                    "type": "approval_chain",
                    "execution_type": "sequential",
                    "steps": [],  # Empty - populated at runtime
                    "strategy": "approval_matrix",
                    "assignment": {
                        "type": "business_role",
                        "role_code": "HOD",
                        "role_name": "Head of Department"
                    },
                    "resolver": "donors",
                    "level": 3,
                    "sla_hours": 72,
                    "decision_type": "any",
                    "metadata": {
                        "is_cross_util": True
                    }
                }
            ]
        }
