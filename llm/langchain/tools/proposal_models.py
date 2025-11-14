"""
Pydantic models for proposal-related tools
"""

from typing import Optional
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, field_validator


class ProposalCategory(str, Enum):
    """Valid proposal categories"""
    BUDGETED = "budgeted"
    UNBUDGETED = "unbudgeted"


class WorkflowStepAction(str, Enum):
    """Valid workflow step actions"""
    REJECT = "reject"
    HOLD = "hold"
    RELEASE = "release"


class ProposalInitialData(BaseModel):
    """Initial data for pre-filling proposal form fields"""
    category: Optional[ProposalCategory] = Field(
        default=None,
        description="Category: 'budgeted' or 'unbudgeted'"
    )
    name: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=255,
        description="Proposal name/title (min 3 chars, max 255 chars)"
    )
    justification: Optional[str] = Field(
        default=None,
        min_length=10,
        max_length=5000,
        description="Business justification (min 10 chars, max 5000 chars)"
    )
    description: Optional[str] = Field(
        default=None,
        min_length=10,
        max_length=2000,
        description="Project description (min 10 chars, max 2000 chars)"
    )
    payback_roi: Optional[str] = Field(
        default=None,
        max_length=1000,
        description="Expected ROI or payback period details (max 1000 chars)"
    )
    proposed_start_date: Optional[str] = Field(
        default=None,
        description="Proposed start date (ISO 8601 format, e.g., '2025-01-15T00:00:00Z')"
    )
    proposed_end_date: Optional[str] = Field(
        default=None,
        description="Proposed end date (ISO 8601 format, e.g., '2025-12-31T00:00:00Z')"
    )
    amount: Optional[float] = Field(
        default=None,
        gt=0,
        description="Budget amount requested (must be positive, in Lacs by default)"
    )
    total_budget: Optional[float] = Field(
        default=None,
        description="Total project budget (uses same currency as amount field)"
    )

    @field_validator('proposed_start_date', 'proposed_end_date')
    @classmethod
    def validate_date_format(cls, v: Optional[str]) -> Optional[str]:
        """Validate date is in ISO 8601 format"""
        if v is None:
            return v
        try:
            # Try to parse the date string to validate format
            datetime.fromisoformat(v.replace('Z', '+00:00'))
            return v
        except (ValueError, AttributeError):
            # If invalid, return None to exclude it (don't raise error)
            return None

    @field_validator('name', 'justification', 'description', 'payback_roi')
    @classmethod
    def validate_string_fields(cls, v: Optional[str]) -> Optional[str]:
        """Validate string fields and strip whitespace, return None if invalid"""
        if v is None:
            return v

        # Strip whitespace
        v = v.strip()

        # If empty after stripping, return None
        if not v:
            return None

        return v

    @field_validator('amount', 'total_budget')
    @classmethod
    def validate_amounts(cls, v: Optional[float]) -> Optional[float]:
        """Validate amounts are positive, return None if invalid"""
        if v is None:
            return v

        # If not positive, return None to exclude it
        if v <= 0:
            return None

        return v


class ProposalWorkflowStepActionInput(BaseModel):
    """Input for workflow step action on a proposal"""
    workflow_run_id: str = Field(description="Workflow run ID (UUID)")
    step_id: str = Field(description="Step ID (UUID)")
    proposal_name: str = Field(description="Name of the proposal")
    proposal_id: str = Field(description="Proposal ID (UUID)")
    action: WorkflowStepAction = Field(description="Action:'reject', 'hold', or 'release'")
    workspace_id: Optional[str] = Field(default=None, description="Workspace ID")
    account_id: str = Field(description="Account ID")
