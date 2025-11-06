"""
Workflow execution contracts for API endpoints.

Request/response models for workflow run execution and step actions.

Response serialization uses mappers (WorkflowRunMapper, StepRunMapper) for
display formatting, while request contracts handle validation.
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


# ============================================================================
# Request Contracts
# ============================================================================

class WorkflowStepActionRequest(BaseRequest):
    """
    Unified request for all workflow step actions.

    Supports all step action types (approve, reject, hold, release) through
    a single endpoint with action-specific validation.

    Usage:
        POST /workflows/runs/{run_id}/steps/{step_id}/action
        {
            "action": "approve",
            "comment": "Approved - looks good"
        }

    Flow:
        1. Validates user permissions (RBAC)
        2. Sends signal to Temporal workflow
        3. Temporal executes activity
        4. Activity updates domain entity (async)
    """
    action: Literal["approve", "reject", "hold", "release"] = Field(
        ...,
        description="Action to perform on the workflow step"
    )

    comment: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional comment for the action (used for approve/release)"
    )

    reason: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional reason for the action (used for reject/hold, alias for comment)"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "action": "approve",
                    "comment": "Approved - looks good"
                },
                {
                    "action": "reject",
                    "reason": "Missing required documentation"
                },
                {
                    "action": "hold",
                    "reason": "Pending additional review from stakeholders"
                },
                {
                    "action": "release",
                    "comment": "Review complete, releasing hold"
                }
            ]
        }
    )


# ============================================================================
# Response Contracts (Optional - Using Mappers for Display Data)
# ============================================================================

class WorkflowStepActionResponse(BaseResponse):
    """
    Response after executing a workflow step action.

    Indicates whether the signal was sent successfully to Temporal.
    Actual state changes happen asynchronously via Temporal activities.

    Note: Detailed workflow/step data returned via mappers
    (WorkflowRunMapper, StepRunMapper) not response contracts.
    """
    action: str = Field(..., description="Action that was executed")
    workflow_run_id: str = Field(..., description="Workflow run ID")
    step_id: str = Field(..., description="Step ID")
    temporal_signal_sent: bool = Field(
        True,
        description="Whether the Temporal signal was sent successfully"
    )
    message: str = Field(..., description="Success message")


# Export all contracts
__all__ = [
    "WorkflowStepActionRequest",
    "WorkflowStepActionResponse",
]
