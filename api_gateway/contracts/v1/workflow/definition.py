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
    name: str
    description: Optional[str] = None
    definition: Dict[str, Any]
    workspace_id: UUID
    tags: Optional[List[str]] = None


class UpdateWorkflowDefinitionRequest(BaseRequest):
    """Request to update a workflow definition"""
    name: Optional[str] = None
    description: Optional[str] = None
    definition: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None


class PublishWorkflowDefinitionRequest(BaseRequest):
    """Request to publish a workflow definition"""
    version: Optional[str] = None
    release_notes: Optional[str] = None


class ValidationResult(BaseModel):
    """Result of workflow validation"""
    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class WorkflowDefinitionResponse(BaseResponse):
    """Response for a workflow definition"""
    id: UUID
    name: str
    description: Optional[str]
    status: WorkflowDefinitionStatus
    version: str
    workspace_id: UUID
    definition: Dict[str, Any]
    tags: List[str]
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]


class WorkflowDefinitionDetailResponse(WorkflowDefinitionResponse):
    """Detailed response for a workflow definition"""
    validation_result: Optional[ValidationResult] = None
    run_count: int = 0
    last_run_at: Optional[datetime] = None


class WorkflowDefinitionListResponse(BaseResponse):
    """Response for listing workflow definitions"""
    definitions: List[WorkflowDefinitionResponse]
    total: int
    page: int
    page_size: int


class WorkflowError(BaseModel):
    """Error details for workflow operations"""
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None