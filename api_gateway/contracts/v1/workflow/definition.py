"""
Workflow definition contracts for API endpoints.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


class WorkflowDefinitionStatus(str, Enum):
    """Workflow definition status values"""
    DRAFT = "draft"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


class CreateWorkflowDefinitionRequest(BaseRequest):
    """Request to create a workflow definition"""
    name: str = Field(..., description="Workflow name")
    description: Optional[str] = Field(None, description="Workflow description")
    workflow_schema: Dict[str, Any] = Field(..., description="Workflow schema definition")
    category: Optional[str] = Field(None, description="Workflow category")
    tags: Optional[List[str]] = Field(default_factory=list, description="Workflow tags")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")
    requires_dop: Optional[bool] = Field(False, description="Requires DOP approval")
    sla_days: Optional[int] = Field(None, description="SLA in days")
    tat_hours: Optional[int] = Field(None, description="Turnaround time in hours")
    approval_matrix: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Approval matrix")


class UpdateWorkflowDefinitionRequest(BaseRequest):
    """Request to update a workflow definition"""
    name: Optional[str] = Field(None, description="Workflow name")
    description: Optional[str] = Field(None, description="Workflow description")
    workflow_schema: Optional[Dict[str, Any]] = Field(None, description="Workflow schema definition")
    category: Optional[str] = Field(None, description="Workflow category")
    tags: Optional[List[str]] = Field(None, description="Workflow tags")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    requires_dop: Optional[bool] = Field(None, description="Requires DOP approval")
    sla_days: Optional[int] = Field(None, description="SLA in days")
    tat_hours: Optional[int] = Field(None, description="Turnaround time in hours")
    approval_matrix: Optional[Dict[str, Any]] = Field(None, description="Approval matrix")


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


class WorkflowDefinitionResponse(BaseResponse):
    """Response for a workflow definition"""
    id: UUID
    account_id: UUID
    workspace_id: UUID
    name: str
    slug: str
    description: Optional[str]
    status: WorkflowDefinitionStatus
    workflow_schema: Dict[str, Any]
    category: Optional[str]
    tags: List[str]
    requires_dop: bool
    sla_days: Optional[int]
    tat_hours: Optional[int]
    approval_matrix: Dict[str, Any]
    metadata: Dict[str, Any]
    created_by: UUID
    updated_by: Optional[UUID]
    published_at: Optional[datetime]
    published_by: Optional[UUID]
    created_at: datetime
    updated_at: datetime
    is_editable: bool
    can_publish: bool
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