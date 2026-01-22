"""
React Flow Workflow Contracts

Request/response models for workflow API endpoints.
Handles workflows created from React Flow visual builder.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


class CreateWorkflowFromBuilderRequest(BaseRequest):
    """Request to create a workflow from React Flow visual builder."""
    name: str = Field(..., description="Workflow name", min_length=1, max_length=255)
    description: Optional[str] = Field(None, description="Workflow description")
    workflow_type: str = Field(
        default="approval",
        description="Type of workflow (approval, review, etc.)"
    )
    react_flow_data: Dict[str, Any] = Field(
        ...,
        description="React Flow JSON with nodes and edges"
    )


class UpdateWorkflowRequest(BaseRequest):
    """Request to update a workflow."""
    react_flow_data: Dict[str, Any] = Field(
        ...,
        description="Updated React Flow JSON with nodes and edges"
    )


class ValidateWorkflowRequest(BaseRequest):
    """Request to validate a workflow without saving."""
    react_flow_data: Dict[str, Any] = Field(
        ...,
        description="React Flow JSON to validate"
    )


class WorkflowResponse(BaseResponse):
    """Response for a workflow."""
    id: UUID = Field(..., description="Workflow ID")
    name: str = Field(..., description="Workflow name")
    description: Optional[str] = Field(None, description="Workflow description")
    workflow_type: str = Field(..., description="Workflow type")
    workflow_flavor: str = Field(..., description="How workflow was created (visual/code/template)")
    is_active: bool = Field(..., description="Whether workflow is active")
    node_count: int = Field(0, description="Number of nodes in workflow")
    total_items: int = Field(0, description="Number of workflow items (Steps or StepGroups)")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")


class WorkflowDetailResponse(WorkflowResponse):
    """Detailed response for a workflow with execution format."""
    definition: Dict[str, Any] = Field(..., description="Executable workflow definition")
    settings: Dict[str, Any] = Field(default_factory=dict, description="Workflow settings")


class WorkflowWithUIResponse(WorkflowDetailResponse):
    """Response including UI definition (React Flow JSON)."""
    ui_definition: Dict[str, Any] = Field(..., description="React Flow JSON for UI")


class ValidationResultResponse(BaseResponse):
    """Response for workflow validation."""
    is_valid: bool = Field(..., description="Whether validation passed")
    errors: List[str] = Field(default_factory=list, description="Validation errors")
    warnings: List[str] = Field(default_factory=list, description="Validation warnings")
    summary: Optional[Dict[str, Any]] = Field(None, description="Workflow summary")
    node_count: int = Field(0, description="Number of nodes")
    edge_count: int = Field(0, description="Number of edges")
    total_items: int = Field(0, description="Number of workflow items (Steps or StepGroups)")
    total_steps: int = Field(0, description="Total number of steps")


class WorkflowListResponse(BaseResponse):
    """Response for listing workflows."""
    workflows: List[WorkflowResponse] = Field(
        default_factory=list,
        description="List of workflows"
    )
    total: int = Field(0, description="Total count")
    workspace_id: UUID = Field(..., description="Workspace ID")


class ExecuteWorkflowRequest(BaseRequest):
    """Request to execute a workflow manually."""
    entity_type: str = Field(..., description="Type of entity (e.g., 'proposal')")
    entity_id: UUID = Field(..., description="ID of the entity to execute workflow for")
    inputs: Dict[str, Any] = Field(
        default_factory=dict,
        description="Input data for workflow execution"
    )


class ExecuteWorkflowResponse(BaseResponse):
    """Response for workflow execution."""
    workflow_run_id: UUID = Field(..., description="ID of the created workflow run")
    workflow_id: UUID = Field(..., description="ID of the workflow definition")
    status: str = Field(..., description="Initial status of the workflow run")
    current_step: Optional[str] = Field(None, description="Current step ID")
    started_at: Optional[datetime] = Field(None, description="When execution started")
    temporal_workflow_id: Optional[str] = Field(None, description="Temporal workflow ID")
    message: str = Field(default="", description="Result message")

