"""
Workflow definition contracts for API endpoints.

Uses typed step configs from domain layer for validation.
"""

from typing import List, Optional, Dict, Any, Union
from uuid import UUID
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse

# Import step configs from domain layer (single source of truth!)
from core_platform.entities.workflow.steps import (
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig,
)


# ============================================================================
# Step Type Union (Validated Step Types)
# ============================================================================

StepConfig = Union[
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
]
"""
Union of all valid step types.
Pydantic will validate that each step matches one of these types.
"""


# ============================================================================
# Workflow Structure Models (Type-Safe)
# ============================================================================

class StepGroup(BaseModel):
    """
    A group of workflow steps that execute together.

    Steps within a group can be sequential or parallel depending
    on the workflow execution logic.
    """
    group_id: str = Field(
        ...,
        description="Unique identifier for this step group",
        pattern=r"^group_[a-z0-9_]+$",
        examples=["group_approval_chain", "group_notifications"]
    )
    group_name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Human-readable name for this group",
        examples=["Approval Chain", "Notification Steps"]
    )
    steps: List[StepConfig] = Field(
        ...,
        description="Ordered list of steps in this group",
        min_length=1
    )
    description: Optional[str] = Field(
        None,
        max_length=500,
        description="Optional description of what this group does"
    )

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )


class WorkflowDefinitionData(BaseModel):
    """
    Complete workflow definition with typed, validated steps.

    This is the core structure that defines how a workflow executes.
    All steps are validated using Pydantic models from the domain layer.

    Uses the unified 'items' format where each item can be:
    - A StepGroup (containing multiple steps)
    - A direct StepConfig (single step)
    """
    items: List[Union[StepGroup, StepConfig]] = Field(
        ...,
        description="Ordered list of workflow items (StepGroups or direct Steps)",
        min_length=1
    )

    # Optional metadata about the workflow structure
    layout: Optional[Dict[str, Any]] = Field(
        None,
        description="UI layout information for workflow builder (positions, connections, etc.)"
    )

    variables: Optional[Dict[str, Any]] = Field(
        None,
        description="Workflow-level variables and their default values"
    )

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )


class WorkflowDefinitionStatus(str, Enum):
    """Workflow definition status values"""
    DRAFT = "draft"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


# ============================================================================
# Request Contracts (Using Typed Step Definitions)
# ============================================================================

class CreateWorkflowDefinitionRequest(BaseRequest):
    """
    Request to create a new workflow definition.

    The workflow definition includes typed, validated steps using Pydantic models.
    All step types, assignments, and configurations are validated at the HTTP layer.
    """
    name: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="Workflow name",
        examples=["CapEx Approval Workflow", "Purchase Order Flow"]
    )

    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Workflow description"
    )

    definition: WorkflowDefinitionData = Field(
        ...,
        description="Workflow definition with typed, validated steps"
    )

    # Metadata fields (kept for backward compatibility)
    category: Optional[str] = Field(
        None,
        max_length=100,
        description="Workflow category"
    )

    tags: Optional[List[str]] = Field(
        default_factory=list,
        description="Workflow tags for categorization"
    )

    metadata: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Additional metadata"
    )

    requires_dop: Optional[bool] = Field(
        False,
        description="Requires DOP approval"
    )

    sla_days: Optional[int] = Field(
        None,
        ge=1,
        description="SLA in days"
    )

    tat_hours: Optional[int] = Field(
        None,
        ge=1,
        description="Turnaround time in hours"
    )


class UpdateWorkflowDefinitionRequest(BaseRequest):
    """
    Request to update an existing workflow definition.

    All fields are optional. Only provided fields will be updated.
    """
    name: Optional[str] = Field(
        None,
        min_length=3,
        max_length=255,
        description="Workflow name"
    )

    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Workflow description"
    )

    definition: Optional[WorkflowDefinitionData] = Field(
        None,
        description="Workflow definition with typed, validated steps"
    )

    category: Optional[str] = Field(
        None,
        max_length=100,
        description="Workflow category"
    )

    tags: Optional[List[str]] = Field(
        None,
        description="Workflow tags"
    )

    metadata: Optional[Dict[str, Any]] = Field(
        None,
        description="Additional metadata"
    )

    requires_dop: Optional[bool] = Field(
        None,
        description="Requires DOP approval"
    )

    sla_days: Optional[int] = Field(
        None,
        ge=1,
        description="SLA in days"
    )

    tat_hours: Optional[int] = Field(
        None,
        ge=1,
        description="Turnaround time in hours"
    )

    is_active: Optional[bool] = Field(
        None,
        description="Whether the workflow is active"
    )


class PublishWorkflowDefinitionRequest(BaseRequest):
    """Request to publish a workflow definition"""
    version: Optional[str] = Field(None, description="Version number to publish")
    publish_message: Optional[str] = Field(None, description="Publication message")
    force: bool = Field(False, description="Force publish even with validation warnings")


class ValidationResult(BaseModel):
    """Result of workflow validation"""
    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


# ============================================================================
# Response Contracts
# ============================================================================

class WorkflowDefinitionResponse(BaseResponse):
    """
    Response for a workflow definition.

    Includes the typed workflow definition with all validated steps.
    """
    id: UUID
    account_id: UUID
    workspace_id: UUID
    name: str
    slug: str
    description: Optional[str]
    status: WorkflowDefinitionStatus

    # Typed workflow definition (not generic dict!)
    definition: WorkflowDefinitionData = Field(
        ...,
        description="Workflow definition with typed steps"
    )

    category: Optional[str]
    tags: List[str]
    requires_dop: bool
    sla_days: Optional[int]
    tat_hours: Optional[int]
    metadata: Dict[str, Any]

    # Audit fields
    created_by: UUID
    updated_by: Optional[UUID]
    published_at: Optional[datetime]
    published_by: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    # Permission flags
    is_editable: bool
    can_publish: bool

    # Validation status
    validation_status: Optional[str]


class WorkflowDefinitionDetailResponse(WorkflowDefinitionResponse):
    """Detailed response for a workflow definition"""
    validation_result: Optional[ValidationResult] = None
    run_count: int = 0
    last_run_at: Optional[datetime] = None


class WorkflowDefinitionListResponse(BaseResponse):
    """Response for listing workflow definitions"""
    items: List[WorkflowDefinitionResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


class WorkflowError(BaseModel):
    """Error details for workflow operations"""
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None
