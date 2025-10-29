"""
Workflow Detail Response Contract

Provides a flattened, UI-friendly response for workflow run details.
All nested data is flattened, IDs have corresponding display names,
and calculated fields are included for direct UI consumption.
"""

from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class WorkflowStepDetail(BaseModel):
    """Detailed workflow step with all UI-friendly fields"""
    
    # Core identification
    id: str = Field(..., description="Step run ID")
    step_id: str = Field(..., description="Step definition ID")
    step_name: str = Field(..., description="Human-readable step name")
    step_type: str = Field(..., description="Type of step (approval, notification, etc)")
    sequence: int = Field(..., description="Step order/sequence number")
    
    # Status information
    status: str = Field(..., description="Current step status")
    status_semantic: Literal['success', 'error', 'warning', 'processing', 'neutral'] = Field(
        ..., description="Semantic status for UI styling"
    )
    status_label: str = Field(..., description="Human-readable status label")
    
    # Assignee information (flattened from context)
    assigned_to_id: Optional[str] = Field(None, description="ID of assigned user")
    assigned_to_name: Optional[str] = Field(None, description="Name of assigned user")
    assigned_to_email: Optional[str] = Field(None, description="Email of assigned user")
    assigned_on: Optional[datetime] = Field(None, description="When step was assigned")
    
    # Completer information
    completed_by_id: Optional[str] = Field(None, description="ID of user who completed")
    completed_by_name: Optional[str] = Field(None, description="Name of user who completed")
    completed_by_email: Optional[str] = Field(None, description="Email of user who completed")
    
    # Role/Level information (flattened from context.step_config)
    role: Optional[str] = Field(None, description="Required role (GM, VP, etc)")
    level: Optional[int] = Field(None, description="Approval level")
    required: bool = Field(True, description="Whether step is required")
    
    # SLA/Timing
    due_date: Optional[datetime] = Field(None, description="Step due date")
    sla_status: Optional[Literal['on_track', 'at_risk', 'breached']] = Field(
        None, description="SLA status"
    )
    sla_status_semantic: Optional[Literal['success', 'warning', 'error']] = Field(
        None, description="SLA status for UI styling"
    )
    timeout_hours: Optional[int] = Field(None, description="Timeout in hours")
    days_pending: int = Field(0, description="Days since step started/assigned")
    
    # Timestamps - Raw values
    started_at: Optional[datetime] = Field(None, description="When step started")
    completed_at: Optional[datetime] = Field(None, description="When step completed")
    
    # Timestamps - Formatted display values
    started_at_display: Optional[str] = Field(None, description="Formatted start date")
    started_at_relative: Optional[str] = Field(None, description="Relative start time")
    completed_at_display: Optional[str] = Field(None, description="Formatted completion date")
    completed_at_relative: Optional[str] = Field(None, description="Relative completion time")
    assigned_on_display: Optional[str] = Field(None, description="Formatted assignment date")
    assigned_on_relative: Optional[str] = Field(None, description="Relative assignment time")
    due_date_display: Optional[str] = Field(None, description="Formatted due date")
    due_date_relative: Optional[str] = Field(None, description="Relative due time")
    
    # Business context
    amount_threshold: Optional[float] = Field(None, description="Amount threshold for this step")
    amount_threshold_display: Optional[str] = Field(None, description="Formatted amount threshold")
    
    # Cross-utilization metadata (for external cross-util steps)
    is_cross_util_step: Optional[bool] = Field(None, description="Whether this is a cross-util step")
    cross_util_action: Optional[str] = Field(None, description="Cross-util action type (allocate_budget_sources, etc)")
    
    # User permissions
    can_approve: bool = Field(False, description="Can current user approve")
    can_reject: bool = Field(False, description="Can current user reject")
    can_delegate: bool = Field(False, description="Can current user delegate")
    can_comment: bool = Field(True, description="Can current user comment")
    
    # Error handling
    error_message: Optional[str] = Field(None, description="Error message if failed")
    retry_count: int = Field(0, description="Number of retries")


class CurrentStepInfo(BaseModel):
    """Current step summary information"""
    id: str = Field(..., description="Current step ID")
    name: str = Field(..., description="Current step name")
    number: int = Field(..., description="Current step number")
    assignee_id: Optional[str] = Field(None, description="Current assignee ID")
    assignee_name: Optional[str] = Field(None, description="Current assignee name")


class WorkflowDetailResponse(BaseModel):
    """Complete workflow run detail with all UI-friendly fields"""
    
    # Workflow Run Information
    id: str = Field(..., description="Workflow run ID")
    run_number: str = Field(..., description="Human-readable run number")
    workflow_definition_id: str = Field(..., description="Workflow definition ID")
    workflow_definition_name: str = Field(..., description="Workflow definition name")
    
    # Status
    status: str = Field(..., description="Current workflow status")
    status_semantic: Literal['success', 'error', 'warning', 'processing', 'neutral'] = Field(
        ..., description="Semantic status for UI styling"
    )
    status_label: str = Field(..., description="Human-readable status label")
    
    # Entity Information (flattened from context)
    entity_type: str = Field(..., description="Type of entity")
    entity_id: str = Field(..., description="Entity ID")
    entity_no: str = Field(..., description="Entity number/code")
    entity_name: str = Field(..., description="Entity name")
    
    # Business Context (flattened from context)
    amount: float = Field(..., description="Amount value")
    amount_display: str = Field(..., description="Formatted amount for display")
    category: str = Field(..., description="Category (budgeted/unbudgeted)")
    priority: str = Field(..., description="Priority level")
    priority_display: str = Field(..., description="Formatted priority for display")
    
    # People (with names, not just IDs)
    started_by_id: str = Field(..., description="User ID who started workflow")
    started_by_name: str = Field(..., description="Name of user who started")
    started_by_email: Optional[str] = Field(None, description="Email of user who started")
    
    submitter_id: Optional[str] = Field(None, description="Submitter ID")
    submitter_name: Optional[str] = Field(None, description="Submitter name")
    
    # Organization
    workspace_id: str = Field(..., description="Workspace ID")
    workspace_name: str = Field(..., description="Workspace name")
    department_ids: List[str] = Field(default_factory=list, description="Department IDs")
    department_names: List[str] = Field(default_factory=list, description="Department names")
    account_id: str = Field(..., description="Account ID")
    
    # Progress Summary
    current_step: Optional[CurrentStepInfo] = Field(None, description="Current step info")
    total_steps: int = Field(..., description="Total number of steps")
    completed_steps: int = Field(..., description="Number of completed steps")
    progress_percentage: float = Field(..., description="Progress percentage (0-100)")
    
    # Timestamps - Raw values
    started_at: datetime = Field(..., description="When workflow started")
    completed_at: Optional[datetime] = Field(None, description="When workflow completed")
    updated_at: datetime = Field(..., description="Last update time")
    
    # Timestamps - Formatted display values
    started_at_display: str = Field(..., description="Formatted start date (DD/MM/YYYY)")
    started_at_relative: str = Field(..., description="Relative start time (e.g., '2 hours ago')")
    completed_at_display: Optional[str] = Field(None, description="Formatted completion date")
    completed_at_relative: Optional[str] = Field(None, description="Relative completion time")
    updated_at_display: str = Field(..., description="Formatted last update date")
    updated_at_relative: str = Field(..., description="Relative last update time")
    
    # Progress display
    progress_display: str = Field(..., description="Formatted progress (e.g., '2 of 4 steps')")
    
    # Steps Array - Simplified Structure
    steps: List[WorkflowStepDetail] = Field(..., description="List of workflow steps")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "5da35d92-531f-48ff-bd40-6c73fe9231a9",
                "run_number": "WF-2025-0001",
                "workflow_definition_name": "Capex Approval Workflow",
                "status": "running",
                "status_semantic": "processing",
                "status_label": "In Progress",
                "entity_type": "capex_proposal",
                "entity_id": "d0e0fa17-cf8c-4c59-beb5-57c12e93c49c",
                "entity_no": "CAPEX-202509032338",
                "entity_name": "WhatsApp Chatbot for GHIAL",
                "amount": 3000000,
                "amount_display": "₹30.0 L",
                "category": "unbudgeted",
                "priority": "medium",
                "priority_display": "Medium Priority",
                "started_by_id": "e3a75703-fd13-4ec7-860e-77e82b49ecd5",
                "started_by_name": "Jane Smith",
                "workspace_name": "GHIAL",
                "department_name": "IT",
                "current_step": {
                    "id": "approval_gm_1",
                    "name": "General Manager Approval",
                    "number": 1,
                    "assignee_id": "e3a75703-fd13-4ec7-860e-77e82b49ecd5",
                    "assignee_name": "John Doe"
                },
                "total_steps": 4,
                "completed_steps": 0,
                "progress_percentage": 0.0,
                "steps": []
            }
        }
    )