"""
Pydantic schemas for Workflow Definition API endpoints.

Request and response models for workflow authoring operations.
"""

from pydantic import BaseModel, Field, validator, UUID4
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum


class WorkflowDefinitionStatus(str, Enum):
    """Workflow definition status enum."""
    DRAFT = "draft"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"


# Request Models

class StepDefinition(BaseModel):
    """Individual step definition."""
    id: str = Field(..., description="Unique step identifier")
    name: str = Field(..., description="Step display name")
    type: str = Field(..., description="Step type (approval, validation, etc.)")
    agent_type: str = Field(..., description="Agent implementation to use")
    inputs: Dict[str, Any] = Field(default_factory=dict, description="Step inputs")
    outputs_schema: Dict[str, Any] = Field(default_factory=dict, description="Expected outputs")
    timeout_seconds: int = Field(300, description="Step timeout")
    retries: int = Field(0, description="Number of retries")
    rules: List[Dict[str, Any]] = Field(default_factory=list, description="Step rules")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Step metadata")


class StepGroupDefinition(BaseModel):
    """Step group definition."""
    id: str = Field(..., description="Group identifier")
    name: str = Field(..., description="Group display name")
    description: Optional[str] = None
    execution_type: Literal["sequential", "parallel"] = Field("sequential")
    steps: List[StepDefinition] = Field(..., description="Steps in this group")
    stop_on_failure: bool = Field(True)
    max_parallel: Optional[int] = Field(None, description="Max parallel executions")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WorkflowSchemaDefinition(BaseModel):
    """Complete workflow schema structure."""
    name: str = Field(..., description="Workflow name")
    description: str = Field(..., description="Workflow description")
    version: str = Field("1.0.0", pattern=r'^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$')
    steps: List[StepDefinition] = Field(default_factory=list, description="Direct steps")
    step_groups: List[StepGroupDefinition] = Field(default_factory=list, description="Step groups")
    triggers: List[Dict[str, Any]] = Field(default_factory=list, description="Event triggers")
    inputs_schema: Dict[str, Any] = Field(default_factory=dict, description="Required inputs")
    outputs_schema: Dict[str, Any] = Field(default_factory=dict, description="Expected outputs")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    tags: List[str] = Field(default_factory=list, description="Workflow tags")
    
    @validator('steps', 'step_groups')
    def validate_has_steps_or_groups(cls, v, values):
        """Ensure workflow has at least one step or group."""
        if 'steps' in values:
            if not values['steps'] and not v:
                raise ValueError('Workflow must have at least one step or step group')
        return v


class CreateWorkflowDefinitionRequest(BaseModel):
    """Request to create a new workflow definition."""
    name: str = Field(..., min_length=1, max_length=255, description="Workflow name")
    slug: Optional[str] = Field(None, pattern=r'^[a-z0-9-]+$', description="URL-friendly identifier")
    description: str = Field(..., description="Workflow description")
    schema_json: WorkflowSchemaDefinition = Field(..., description="Workflow schema")
    category: Optional[str] = Field(None, max_length=100, description="Workflow category")
    tags: List[str] = Field(default_factory=list, description="Search tags")
    
    # CapEx specific fields
    requires_dop: Optional[str] = Field(None, description="Required Delegation of Power level")
    sla_days: Optional[int] = Field(None, ge=0, le=365, description="SLA in days")
    tat_hours: Optional[int] = Field(None, ge=0, le=8760, description="TAT in hours")
    approval_matrix: Optional[Dict[str, Any]] = Field(None, description="Approval thresholds")
    
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    class Config:
        schema_extra = {
            "example": {
                "name": "CapEx Approval Workflow",
                "description": "Multi-level approval for capital expenditures",
                "schema_json": {
                    "name": "CapEx Approval Workflow",
                    "description": "Multi-level approval workflow",
                    "version": "1.0.0",
                    "steps": [
                        {
                            "id": "validate",
                            "name": "Validate Proposal",
                            "type": "validation",
                            "agent_type": "validation",
                            "inputs": {"required_fields": ["amount", "department"]}
                        }
                    ],
                    "step_groups": [],
                    "metadata": {"compliance": ["SOX"]}
                },
                "category": "finance",
                "tags": ["capex", "approval"],
                "requires_dop": "L3",
                "sla_days": 5,
                "tat_hours": 24
            }
        }


class UpdateWorkflowDefinitionRequest(BaseModel):
    """Request to update a workflow definition."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    schema_json: Optional[WorkflowSchemaDefinition] = None
    category: Optional[str] = Field(None, max_length=100)
    tags: Optional[List[str]] = None
    requires_dop: Optional[str] = None
    sla_days: Optional[int] = Field(None, ge=0, le=365)
    tat_hours: Optional[int] = Field(None, ge=0, le=8760)
    approval_matrix: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class PublishWorkflowDefinitionRequest(BaseModel):
    """Request to publish a workflow definition."""
    version: Optional[str] = Field(
        None,
        pattern=r'^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$',
        description="New version (optional)"
    )
    publish_message: Optional[str] = Field(None, description="Publish message for audit")
    force: bool = Field(False, description="Force publish with warnings")
    
    class Config:
        schema_extra = {
            "example": {
                "version": "1.0.0",
                "publish_message": "Initial release for production",
                "force": False
            }
        }


# Response Models

class WorkflowDefinitionResponse(BaseModel):
    """Response for a workflow definition."""
    id: UUID4
    account_id: UUID4
    workspace_id: Optional[UUID4]
    name: str
    slug: str
    description: str
    version: str
    status: WorkflowDefinitionStatus
    schema_json: Dict[str, Any]
    category: Optional[str]
    tags: List[str]
    
    # CapEx fields
    requires_dop: Optional[str]
    sla_days: Optional[int]
    tat_hours: Optional[int]
    approval_matrix: Optional[Dict[str, Any]]
    
    metadata: Dict[str, Any]
    
    # Audit fields
    created_by: UUID4
    updated_by: Optional[UUID4]
    published_at: Optional[datetime]
    published_by: Optional[UUID4]
    created_at: datetime
    updated_at: datetime
    
    # Computed fields
    is_editable: bool = Field(description="Whether definition can be edited")
    can_publish: bool = Field(description="Whether user can publish")
    validation_status: Optional[str] = Field(None, description="Validation status")
    
    class Config:
        orm_mode = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }


class WorkflowDefinitionListResponse(BaseModel):
    """Response for listing workflow definitions."""
    items: List[WorkflowDefinitionResponse]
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


class WorkflowDefinitionDetailResponse(BaseModel):
    """Detailed response with version history."""
    definition: WorkflowDefinitionResponse
    versions: List[Dict[str, Any]] = Field(default_factory=list, description="Version history")
    stats: Dict[str, Any] = Field(default_factory=dict, description="Usage statistics")
    
    class Config:
        schema_extra = {
            "example": {
                "definition": {},
                "versions": [
                    {
                        "version": "1.0.0",
                        "created_at": "2024-01-15T10:00:00Z",
                        "created_by": "user-id",
                        "change_summary": "Initial version"
                    }
                ],
                "stats": {
                    "total_runs": 150,
                    "active_runs": 3,
                    "avg_completion_time_hours": 48,
                    "success_rate": 0.92
                }
            }
        }


class ValidationResult(BaseModel):
    """Schema validation result."""
    valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    
    class Config:
        schema_extra = {
            "example": {
                "valid": True,
                "errors": [],
                "warnings": ["CapEx workflow should have at least one approval step"]
            }
        }


class WorkflowQueryParams(BaseModel):
    """Query parameters for listing workflows."""
    status: Optional[WorkflowDefinitionStatus] = Field(None, description="Filter by status")
    category: Optional[str] = Field(None, description="Filter by category")
    tags: Optional[List[str]] = Field(None, description="Filter by tags")
    search: Optional[str] = Field(None, description="Search in name and description")
    workspace_id: Optional[UUID4] = Field(None, description="Filter by workspace")
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(10, ge=1, le=100, description="Items per page")
    sort_by: Literal["name", "created_at", "updated_at", "status"] = Field("updated_at")
    sort_order: Literal["asc", "desc"] = Field("desc")


# Error Models

class WorkflowError(BaseModel):
    """Error response for workflow operations."""
    error: str
    detail: Optional[str] = None
    validation_errors: Optional[List[str]] = None
    code: Optional[str] = None
    
    class Config:
        schema_extra = {
            "example": {
                "error": "Workflow definition not found",
                "detail": "No workflow definition with ID xxx exists",
                "code": "WORKFLOW_NOT_FOUND"
            }
        }