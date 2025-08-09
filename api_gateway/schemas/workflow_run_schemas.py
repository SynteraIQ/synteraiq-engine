"""
Pydantic schemas for Workflow Run API endpoints.

Request and response models for workflow execution operations.
"""

from pydantic import BaseModel, Field, validator, UUID4
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum


class WorkflowRunStatus(str, Enum):
    """Workflow run status enum."""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    FAILED = "failed"
    TIMEOUT = "timeout"
    RESUBMITTED = "resubmitted"


class StepRunStatus(str, Enum):
    """Step run status enum."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


# Request Models

class StartWorkflowRunRequest(BaseModel):
    """Request to start a new workflow run."""
    slug: str = Field(..., description="Workflow definition slug")
    version: Optional[str] = Field(None, description="Specific version (latest if not specified)")
    target_entity_type: str = Field("CapExProposal", description="Type of entity being processed")
    target_entity_id: UUID4 = Field(..., description="ID of the target entity")
    context_extra: Dict[str, Any] = Field(
        default_factory=dict, 
        description="Additional context data to merge with system context"
    )
    
    class Config:
        schema_extra = {
            "example": {
                "slug": "capex-approval-workflow",
                "version": None,
                "target_entity_type": "CapExProposal",
                "target_entity_id": "123e4567-e89b-12d3-a456-426614174000",
                "context_extra": {
                    "amount": 50000,
                    "currency": "USD",
                    "department": "IT",
                    "project_name": "Cloud Migration",
                    "cost_center": "CC-IT-001",
                    "budget_code": "BUD-2024-IT"
                }
            }
        }


class ResubmitWorkflowRunRequest(BaseModel):
    """Request to resubmit a workflow run."""
    revision_comment: str = Field(..., description="Comment explaining the changes")
    context_updates: Dict[str, Any] = Field(
        default_factory=dict,
        description="Updated context values"
    )
    
    class Config:
        schema_extra = {
            "example": {
                "revision_comment": "Reduced budget and adjusted timeline",
                "context_updates": {
                    "amount": 45000,
                    "timeline_days": 60
                }
            }
        }


# Response Models

class StepRunResponse(BaseModel):
    """Response for a step run."""
    id: UUID4
    step_id: str
    status: StepRunStatus
    assigned_to: List[str] = Field(default_factory=list, description="User IDs assigned to this step")
    approvals_received: List[str] = Field(default_factory=list, description="User IDs who approved")
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    # Additional computed fields
    is_active: bool = Field(description="Whether step is currently active")
    can_approve: bool = Field(description="Whether current user can approve this step")
    
    class Config:
        orm_mode = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }


class WorkflowRunResponse(BaseModel):
    """Response for a workflow run."""
    id: UUID4 = Field(description="Workflow run ID")
    workflow_id: UUID4 = Field(description="Legacy workflow ID")
    definition_id: Optional[UUID4] = Field(description="Workflow definition ID")
    definition_version: Optional[str] = Field(description="Definition version at runtime")
    target_entity_type: str
    target_entity_id: UUID4
    status: WorkflowRunStatus
    context: Dict[str, Any] = Field(description="Runtime context")
    
    # Resubmission tracking
    resubmitted_from: Optional[UUID4] = None
    revision_comment: Optional[str] = None
    
    # Timestamps
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    timeout_at: Optional[datetime] = None
    
    # Computed fields
    elapsed_hours: Optional[float] = Field(None, description="Hours since start")
    is_overdue: bool = Field(False, description="Whether run exceeded timeout")
    
    class Config:
        orm_mode = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }


class WorkflowRunDetailResponse(BaseModel):
    """Detailed response with run and step information."""
    run: WorkflowRunResponse
    steps: List[StepRunResponse] = Field(default_factory=list)
    definition_snapshot: Optional[Dict[str, Any]] = Field(
        None, 
        description="Immutable snapshot of definition at runtime"
    )
    
    # Statistics
    stats: Dict[str, Any] = Field(
        default_factory=dict,
        description="Run statistics"
    )
    
    class Config:
        schema_extra = {
            "example": {
                "run": {
                    "id": "123e4567-e89b-12d3-a456-426614174000",
                    "status": "running",
                    "created_at": "2024-01-15T10:00:00Z"
                },
                "steps": [
                    {
                        "id": "456e7890-e89b-12d3-a456-426614174000",
                        "step_id": "validate",
                        "status": "completed",
                        "started_at": "2024-01-15T10:01:00Z",
                        "completed_at": "2024-01-15T10:02:00Z"
                    },
                    {
                        "id": "789e0123-e89b-12d3-a456-426614174000",
                        "step_id": "manager_approval",
                        "status": "in_progress",
                        "assigned_to": ["user-123"],
                        "started_at": "2024-01-15T10:02:00Z"
                    }
                ],
                "stats": {
                    "total_steps": 5,
                    "completed_steps": 1,
                    "pending_approvals": 1,
                    "elapsed_hours": 2.5
                }
            }
        }


class StartWorkflowRunResponse(BaseModel):
    """Response after starting a workflow run."""
    workflow_run_id: UUID4
    status: WorkflowRunStatus = WorkflowRunStatus.PENDING
    temporal_workflow_id: str = Field(description="Temporal workflow ID for tracking")
    message: str = Field(default="Workflow run started successfully")
    
    class Config:
        schema_extra = {
            "example": {
                "workflow_run_id": "123e4567-e89b-12d3-a456-426614174000",
                "status": "pending",
                "temporal_workflow_id": "workflow-run-123e4567-e89b-12d3-a456-426614174000",
                "message": "Workflow run started successfully"
            }
        }


class WorkflowRunListResponse(BaseModel):
    """Response for listing workflow runs."""
    items: List[WorkflowRunResponse]
    total: int
    page: int
    page_size: int
    has_more: bool
    
    class Config:
        schema_extra = {
            "example": {
                "items": [],
                "total": 25,
                "page": 1,
                "page_size": 10,
                "has_more": True
            }
        }


class WorkflowRunError(BaseModel):
    """Error response for workflow run operations."""
    error: str
    detail: Optional[str] = None
    code: Optional[str] = None
    
    class Config:
        schema_extra = {
            "example": {
                "error": "Workflow definition not found",
                "detail": "No published workflow with slug 'capex-approval' found",
                "code": "WORKFLOW_NOT_FOUND"
            }
        }


# Query Parameters

class WorkflowRunQueryParams(BaseModel):
    """Query parameters for listing workflow runs."""
    status: Optional[WorkflowRunStatus] = Field(None, description="Filter by status")
    target_entity_type: Optional[str] = Field(None, description="Filter by entity type")
    target_entity_id: Optional[UUID4] = Field(None, description="Filter by entity ID")
    definition_id: Optional[UUID4] = Field(None, description="Filter by definition")
    created_after: Optional[datetime] = Field(None, description="Filter by creation date")
    created_before: Optional[datetime] = Field(None, description="Filter by creation date")
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(10, ge=1, le=100, description="Items per page")
    sort_by: Literal["created_at", "updated_at", "status"] = Field("created_at")
    sort_order: Literal["asc", "desc"] = Field("desc")