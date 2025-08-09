"""
Pydantic schemas for Workflow Definition API I/O.

Supports creating, updating, publishing, and querying workflow definitions
with proper validation and multi-tenant context.
"""

from pydantic import BaseModel, Field, validator, UUID4
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum
import re


class WorkflowDefinitionStatus(str, Enum):
    """Workflow definition status enum."""
    DRAFT = "draft"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"


class WorkflowDefinitionBase(BaseModel):
    """Base schema for workflow definition."""
    name: str = Field(..., min_length=1, max_length=255, description="Name of the workflow")
    slug: str = Field(..., min_length=1, max_length=255, regex="^[a-z0-9-]+$", description="URL-friendly identifier")
    description: Optional[str] = Field(None, description="Detailed description")
    category: Optional[str] = Field(None, max_length=100, description="Category for organization")
    tags: List[str] = Field(default_factory=list, description="Tags for search/filtering")
    
    # CapEx specific fields
    requires_dop: Optional[str] = Field(None, description="Required Delegation of Power level")
    sla_days: Optional[int] = Field(None, ge=0, description="Service Level Agreement in days")
    tat_hours: Optional[int] = Field(None, ge=0, description="Turn Around Time in hours")
    approval_matrix: Optional[Dict[str, Any]] = Field(None, description="Approval thresholds and rules")
    
    @validator('slug')
    def validate_slug(cls, v):
        """Ensure slug is URL-friendly."""
        if not re.match(r'^[a-z0-9-]+$', v):
            raise ValueError('Slug must contain only lowercase letters, numbers, and hyphens')
        return v


class WorkflowSchemaDefinition(BaseModel):
    """The actual workflow schema structure."""
    steps: List[Dict[str, Any]] = Field(..., description="List of workflow steps")
    step_groups: List[Dict[str, Any]] = Field(default_factory=list, description="Step groupings")
    triggers: List[Dict[str, Any]] = Field(default_factory=list, description="Event triggers")
    inputs_schema: Dict[str, Any] = Field(default_factory=dict, description="Required inputs schema")
    outputs_schema: Dict[str, Any] = Field(default_factory=dict, description="Expected outputs schema")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    @validator('steps')
    def validate_steps(cls, v):
        """Ensure steps have required fields."""
        if not v:
            raise ValueError('At least one step is required')
        for step in v:
            if 'id' not in step or 'name' not in step:
                raise ValueError('Each step must have id and name')
        return v


class WorkflowDefinitionCreate(WorkflowDefinitionBase):
    """Schema for creating a workflow definition."""
    version: str = Field("1.0.0", regex=r'^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$', description="Semantic version")
    schema_json: WorkflowSchemaDefinition = Field(..., description="Workflow schema definition")
    workspace_id: Optional[UUID4] = Field(None, description="Workspace ID (optional)")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    @validator('version')
    def validate_version(cls, v):
        """Validate semantic version format."""
        if not re.match(r'^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$', v):
            raise ValueError('Version must follow semantic versioning (e.g., 1.0.0)')
        return v
    
    class Config:
        schema_extra = {
            "example": {
                "name": "CapEx Approval Workflow",
                "slug": "capex-approval",
                "description": "Multi-level approval workflow for capital expenditures",
                "version": "1.0.0",
                "category": "finance",
                "tags": ["capex", "approval", "finance"],
                "requires_dop": "L3",
                "sla_days": 5,
                "tat_hours": 24,
                "schema_json": {
                    "steps": [
                        {
                            "id": "validate",
                            "name": "Validate Proposal",
                            "type": "validation",
                            "agent_type": "validation"
                        },
                        {
                            "id": "approve_l1",
                            "name": "Level 1 Approval",
                            "type": "approval",
                            "agent_type": "approval"
                        }
                    ],
                    "step_groups": [],
                    "metadata": {"compliance": ["SOX", "ISO"]}
                }
            }
        }


class WorkflowDefinitionUpdate(BaseModel):
    """Schema for updating a workflow definition (creates new version)."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    version: str = Field(..., regex=r'^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$', description="New version number")
    schema_json: Optional[WorkflowSchemaDefinition] = None
    category: Optional[str] = Field(None, max_length=100)
    tags: Optional[List[str]] = None
    requires_dop: Optional[str] = None
    sla_days: Optional[int] = Field(None, ge=0)
    tat_hours: Optional[int] = Field(None, ge=0)
    approval_matrix: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None
    change_summary: Optional[str] = Field(None, description="Summary of changes in this version")
    
    class Config:
        schema_extra = {
            "example": {
                "version": "1.1.0",
                "change_summary": "Added director approval for amounts over $100k",
                "schema_json": {
                    "steps": [
                        {
                            "id": "validate",
                            "name": "Validate Proposal",
                            "type": "validation",
                            "agent_type": "validation"
                        },
                        {
                            "id": "approve_l1",
                            "name": "Level 1 Approval",
                            "type": "approval",
                            "agent_type": "approval"
                        },
                        {
                            "id": "approve_director",
                            "name": "Director Approval",
                            "type": "approval",
                            "agent_type": "approval",
                            "conditions": {"amount_gt": 100000}
                        }
                    ]
                }
            }
        }


class WorkflowDefinitionPublish(BaseModel):
    """Schema for publishing a workflow definition."""
    publish_message: Optional[str] = Field(None, description="Optional message for publishing")
    force: bool = Field(False, description="Force publish even if validation warnings exist")
    
    class Config:
        schema_extra = {
            "example": {
                "publish_message": "Approved by finance team for production use",
                "force": False
            }
        }


class WorkflowDefinitionDeprecate(BaseModel):
    """Schema for deprecating a workflow definition."""
    deprecation_reason: str = Field(..., min_length=1, description="Reason for deprecation")
    replacement_definition_id: Optional[UUID4] = Field(None, description="ID of replacement definition")
    
    class Config:
        schema_extra = {
            "example": {
                "deprecation_reason": "Replaced by new compliance-compliant version",
                "replacement_definition_id": "550e8400-e29b-41d4-a716-446655440000"
            }
        }


class WorkflowDefinitionResponse(WorkflowDefinitionBase):
    """Schema for workflow definition response."""
    id: UUID4
    account_id: UUID4
    workspace_id: Optional[UUID4]
    version: str
    status: WorkflowDefinitionStatus
    schema_json: Dict[str, Any]
    metadata: Dict[str, Any]
    
    # Audit fields
    created_by: UUID4
    updated_by: Optional[UUID4]
    published_at: Optional[datetime]
    published_by: Optional[UUID4]
    deprecated_at: Optional[datetime]
    deprecated_by: Optional[UUID4]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        orm_mode = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }


class WorkflowDefinitionVersionResponse(BaseModel):
    """Schema for workflow definition version response."""
    id: UUID4
    definition_id: UUID4
    version_number: int
    version_tag: str
    schema_snapshot: Dict[str, Any]
    metadata_snapshot: Dict[str, Any]
    change_summary: Optional[str]
    change_type: Optional[Literal["major", "minor", "patch"]]
    created_by: UUID4
    created_at: datetime
    
    class Config:
        orm_mode = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }


class WorkflowDefinitionListResponse(BaseModel):
    """Schema for listing workflow definitions."""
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


class WorkflowDefinitionQuery(BaseModel):
    """Schema for querying workflow definitions."""
    account_id: Optional[UUID4] = Field(None, description="Filter by account")
    workspace_id: Optional[UUID4] = Field(None, description="Filter by workspace")
    status: Optional[WorkflowDefinitionStatus] = Field(None, description="Filter by status")
    category: Optional[str] = Field(None, description="Filter by category")
    tags: Optional[List[str]] = Field(None, description="Filter by tags (OR condition)")
    search: Optional[str] = Field(None, description="Search in name and description")
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(10, ge=1, le=100, description="Items per page")
    sort_by: Literal["name", "created_at", "updated_at", "version"] = Field("updated_at", description="Sort field")
    sort_order: Literal["asc", "desc"] = Field("desc", description="Sort order")
    
    class Config:
        schema_extra = {
            "example": {
                "status": "published",
                "category": "finance",
                "tags": ["capex"],
                "page": 1,
                "page_size": 10,
                "sort_by": "updated_at",
                "sort_order": "desc"
            }
        }


class WorkflowRunSnapshot(BaseModel):
    """Schema for workflow run with definition snapshot."""
    workflow_run_id: UUID4
    definition_id: Optional[UUID4]
    definition_version: Optional[str]
    definition_snapshot: Dict[str, Any] = Field(..., description="Immutable snapshot of workflow definition")
    context: Dict[str, Any] = Field(default_factory=dict, description="Runtime context")
    target_entity_type: str
    target_entity_id: UUID4
    
    class Config:
        schema_extra = {
            "example": {
                "workflow_run_id": "550e8400-e29b-41d4-a716-446655440000",
                "definition_id": "660e8400-e29b-41d4-a716-446655440001",
                "definition_version": "1.0.0",
                "definition_snapshot": {
                    "name": "CapEx Approval",
                    "version": "1.0.0",
                    "steps": [],
                    "metadata": {}
                },
                "context": {
                    "proposal_amount": 50000,
                    "department": "IT"
                },
                "target_entity_type": "CapExProposal",
                "target_entity_id": "770e8400-e29b-41d4-a716-446655440002"
            }
        }