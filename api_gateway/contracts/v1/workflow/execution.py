"""
Workflow execution contracts for API endpoints.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


class WorkflowRunStatus(str, Enum):
    """Workflow run status values"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SUSPENDED = "suspended"
    PAUSED = "paused"


class StartWorkflowRunRequest(BaseRequest):
    """Request to start a workflow run"""
    workflow_definition_id: UUID
    entity_type: str
    entity_id: UUID
    input_data: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)


class ResubmitWorkflowRunRequest(BaseRequest):
    """Request to resubmit a workflow run"""
    reason: Optional[str] = None
    updated_data: Optional[Dict[str, Any]] = None


class StepRunResponse(BaseModel):
    """Response for a step run"""
    id: UUID
    step_id: str
    step_name: str
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    input_data: Dict[str, Any]
    output_data: Optional[Dict[str, Any]]
    metadata: Dict[str, Any]


class WorkflowRunResponse(BaseResponse):
    """Response for a workflow run"""
    id: UUID
    workflow_definition_id: UUID
    entity_type: str
    entity_id: UUID
    status: WorkflowRunStatus
    current_step: int
    total_steps: int
    current_step_name: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    context: Dict[str, Any]
    output_data: Optional[Dict[str, Any]]
    steps: Optional[List[StepRunResponse]] = None


class StartWorkflowRunResponse(BaseResponse):
    """Response after starting a workflow run"""
    workflow_run_id: UUID
    status: WorkflowRunStatus
    message: str


class WorkflowRunDetailResponse(WorkflowRunResponse):
    """Detailed response for a workflow run with all steps"""
    steps: List[StepRunResponse]
    input_data: Dict[str, Any]
    entity_data: Dict[str, Any]


class WorkflowRunListResponse(BaseResponse):
    """Response for listing workflow runs"""
    runs: List[WorkflowRunResponse]
    total: int
    page: int
    page_size: int


class WorkflowRunError(BaseModel):
    """Error details for workflow run"""
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None