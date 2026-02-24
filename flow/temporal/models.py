"""
Type-Safe Models for Temporal Workflows

All models use Pydantic for type safety and validation.
These models define the contracts between workflows, activities, and agents.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum

from flow.core.models import Step, WorkflowStatus


class WorkflowInput(BaseModel):
    """
    Type-safe input for workflow execution.

    This is the contract for starting a workflow.

    NOTE: Execution uses step_runs from database (already created at submission time).
    No workflow definition needed - step_runs are the source of truth.
    """
    workflow_run_id: UUID = Field(..., description="Unique workflow run identifier")

    # Entity context (domain-agnostic)
    entity_type: str = Field(..., description="Type of entity (e.g., 'capex_proposal', 'job_application')")
    entity_id: UUID = Field(..., description="Entity identifier")
    entity_data: Dict[str, Any] = Field(..., description="Entity data snapshot")

    # Execution context
    workspace_id: Optional[UUID] = Field(None, description="Workspace identifier (optional - can be None for account-level workflows)")
    account_id: UUID = Field(..., description="Account identifier")
    started_by: UUID = Field(..., description="User who started the workflow")

    # Optional overrides
    sla_deadline: Optional[datetime] = Field(None, description="SLA deadline override")
    context: Dict[str, Any] = Field(default_factory=dict, description="Additional context")

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        json_schema_extra={
            "example": {
                "workflow_run_id": "550e8400-e29b-41d4-a716-446655440000",
                "entity_type": "capex_proposal",
                "entity_id": "650e8400-e29b-41d4-a716-446655440000",
                "entity_data": {"amount": 50000, "category": "equipment"},
                "workspace_id": "750e8400-e29b-41d4-a716-446655440000",
                "account_id": "850e8400-e29b-41d4-a716-446655440000",
                "started_by": "950e8400-e29b-41d4-a716-446655440000"
            }
        }
    )


class WorkflowOutput(BaseModel):
    """Type-safe output from workflow execution"""
    workflow_run_id: UUID
    status: WorkflowStatus
    completed_steps: List[str] = Field(default_factory=list)
    failed_steps: List[str] = Field(default_factory=list)
    outputs: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    duration_seconds: float

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        use_enum_values=True
    )


class WorkflowState(BaseModel):
    """
    Complete workflow state - stored in workflow instance.

    This state survives workflow restarts and can be queried.
    """
    status: WorkflowStatus
    current_step_id: Optional[str] = None
    current_step_group_index: int = 0
    completed_steps: List[str] = Field(default_factory=list)
    failed_steps: List[str] = Field(default_factory=list)
    pending_approvals: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    outputs: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    start_time: Optional[Any] = None  # Workflow start time for duration calculation

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "status": self.status.value,
            "current_step_id": self.current_step_id,
            "current_step_group_index": self.current_step_group_index,
            "completed_steps": self.completed_steps,
            "failed_steps": self.failed_steps,
            "pending_approvals": self.pending_approvals,
            "context": self.context,
            "outputs": self.outputs,
            "error": self.error
        }

    model_config = ConfigDict(use_enum_values=True)


class StepExecutionInput(BaseModel):
    """Input for step execution activity"""
    workflow_run_id: UUID
    step: Step
    context: Dict[str, Any] = Field(default_factory=dict)
    entity_type: str
    entity_id: UUID
    workspace_id: Optional[UUID] = None
    account_id: UUID

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        from_attributes=True
    )


class StepExecutionResult(BaseModel):
    """Result from step execution"""
    step_id: str
    status: str  # 'completed', 'failed', 'skipped'
    outputs: Dict[str, Any] = Field(default_factory=dict)
    duration_ms: int
    error: Optional[str] = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "step_id": "approval-1",
                "status": "completed",
                "outputs": {"decision": "approved", "decided_by": "user-123"},
                "duration_ms": 1500,
                "error": None
            }
        }
    )


class TrackingEvent(BaseModel):
    """Workflow tracking event for observability"""
    workflow_run_id: UUID
    event_type: str
    step_id: Optional[str] = None
    step_name: Optional[str] = None
    actor_id: Optional[UUID] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: Optional[datetime] = None

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        json_schema_extra={
            "example": {
                "workflow_run_id": "550e8400-e29b-41d4-a716-446655440000",
                "event_type": "step_completed",
                "step_id": "approval-1",
                "step_name": "Finance Approval",
                "metadata": {"duration_ms": 1500}
            }
        }
    )


class ApprovalDecision(BaseModel):
    """Approval decision from user"""
    step_id: str
    decision: str  # 'approved', 'rejected'
    actor_id: Optional[UUID] = None
    comment: Optional[str] = None
    decided_at: Optional[datetime] = None
    project_selections: Optional[List[Dict[str, Any]]] = None  # For cross-util HOD allocations
    approved_amount: Optional[float] = None  # Final approver only - if differs from requested, triggers linked workflow

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        json_schema_extra={
            "example": {
                "step_id": "approval-1",
                "decision": "approved",
                "actor_id": "user-123",
                "comment": "Approved for budget allocation",
                "decided_at": "2025-10-20T12:00:00Z",
                "project_selections": [
                    {"project_id": "abc", "project_name": "Project A", "amount": 50}
                ]
            }
        }
    )


class AgentExecutionInput(BaseModel):
    """Input for agent execution"""
    step_id: str
    step_type: str
    agent_type: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    entity_type: str
    entity_id: UUID
    workspace_id: Optional[UUID] = None
    account_id: UUID

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        json_schema_extra={
            "example": {
                "step_id": "budget-check-1",
                "step_type": "validation",
                "agent_type": "budget_check_agent",
                "inputs": {"amount": 50000, "department_id": "dept-123"},
                "context": {"entity": {"amount": 50000}},
                "entity_type": "capex_proposal",
                "entity_id": "proposal-123",
                "workspace_id": "workspace-123",
                "account_id": "account-123"
            }
        }
    )


class AgentExecutionResult(BaseModel):
    """Result from agent execution"""
    success: bool
    outputs: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "outputs": {
                    "budget_available": True,
                    "current_budget": 100000,
                    "utilized": 30000,
                    "remaining": 70000
                },
                "error": None,
                "metadata": {"check_type": "departmental"}
            }
        }
    )


class WorkerConfig(BaseModel):
    """Configuration for Temporal worker"""
    task_queue: str
    max_concurrent_activities: int = 100
    max_concurrent_workflows: int = 100
    worker_identity: Optional[str] = None
    namespace: str = "default"

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "task_queue": "workflow-execution-queue",
                "max_concurrent_activities": 100,
                "max_concurrent_workflows": 100,
                "namespace": "default"
            }
        }
    )

