"""
Workflow Builder API Contracts

Data contracts for workflow builder endpoints that support React Flow visual editor.
"""

from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from uuid import UUID


class NodeTypeResponse(BaseModel):
    """Available node type for React Flow palette"""
    
    type: str = Field(..., description="Node type identifier (e.g., 'approval', 'notification')")
    label: str = Field(..., description="Human-readable label")
    description: str = Field(..., description="Description of what this node does")
    icon: Optional[str] = Field(None, description="Icon name or class for UI")
    category: str = Field(..., description="Category for grouping (e.g., 'control', 'approval', 'notification')")
    color: Optional[str] = Field(None, description="Color code for visual distinction")
    default_config: Dict[str, Any] = Field(default_factory=dict, description="Default configuration for this node type")
    
    class Config:
        json_schema_extra = {
            "example": {
                "type": "approval",
                "label": "Approval Node",
                "description": "Requires approval from assigned roles or users",
                "icon": "check-circle",
                "category": "approval",
                "color": "#10b981",
                "default_config": {
                    "timeout_hours": 72,
                    "notify_via": ["email", "in_app"]
                }
            }
        }


class AgentTypeResponse(BaseModel):
    """Agent configuration for a specific node type"""
    
    agent_type: str = Field(..., description="Agent identifier (e.g., 'approval', 'email_notification')")
    name: str = Field(..., description="Human-readable agent name")
    description: str = Field(..., description="What this agent does")
    node_type: str = Field(..., description="Compatible node type")
    input_schema: Dict[str, Any] = Field(..., description="JSON schema for agent inputs")
    output_schema: Dict[str, Any] = Field(..., description="JSON schema for agent outputs")
    required_inputs: List[str] = Field(default_factory=list, description="Required input fields")
    supports_retry: bool = Field(True, description="Whether this agent supports retries")
    default_timeout_seconds: int = Field(300, description="Default timeout in seconds")
    
    class Config:
        json_schema_extra = {
            "example": {
                "agent_type": "approval",
                "name": "Approval Agent",
                "description": "Handles approval requests with role/user assignment",
                "node_type": "approval",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "assigned_roles": {"type": "array", "items": {"type": "string"}},
                        "assigned_users": {"type": "array", "items": {"type": "string"}},
                        "timeout_hours": {"type": "integer", "minimum": 1},
                        "notify_via": {"type": "array", "items": {"type": "string"}}
                    }
                },
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "decision": {"type": "string", "enum": ["approved", "rejected"]},
                        "decided_by": {"type": "string"},
                        "decided_at": {"type": "string", "format": "date-time"}
                    }
                },
                "required_inputs": ["assigned_roles", "timeout_hours"],
                "supports_retry": False,
                "default_timeout_seconds": 259200
            }
        }


class WorkspaceRoleResponse(BaseModel):
    """Role available for assignment in workflow"""
    
    id: UUID = Field(..., description="Role UUID")
    name: str = Field(..., description="Role name")
    description: Optional[str] = Field(None, description="Role description")
    permissions: List[str] = Field(default_factory=list, description="List of permission keys")
    member_count: int = Field(0, description="Number of users with this role")
    is_system: bool = Field(False, description="Whether this is a system-defined role")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "name": "Manager",
                "description": "Department managers with approval authority",
                "permissions": ["proposal.approve", "proposal.view"],
                "member_count": 5,
                "is_system": False
            }
        }


class WorkspaceUserResponse(BaseModel):
    """User available for assignment in workflow"""
    
    id: UUID = Field(..., description="User UUID")
    email: str = Field(..., description="User email")
    first_name: Optional[str] = Field(None, description="First name")
    last_name: Optional[str] = Field(None, description="Last name")
    display_name: str = Field(..., description="Display name for UI")
    roles: List[str] = Field(default_factory=list, description="Role names")
    is_active: bool = Field(True, description="Whether user is active")
    avatar_url: Optional[str] = Field(None, description="Avatar image URL")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440001",
                "email": "john.doe@company.com",
                "first_name": "John",
                "last_name": "Doe",
                "display_name": "John Doe",
                "roles": ["Manager", "Approver"],
                "is_active": True,
                "avatar_url": None
            }
        }


class WorkflowValidationError(BaseModel):
    """Individual validation error"""
    
    field: str = Field(..., description="Field or node that has the error")
    message: str = Field(..., description="Error message")
    severity: str = Field("error", description="Severity: error, warning, info")
    node_id: Optional[str] = Field(None, description="ID of the node with error (if applicable)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "field": "nodes.approval_1.assigned_roles",
                "message": "At least one role or user must be assigned",
                "severity": "error",
                "node_id": "approval_1"
            }
        }


class ValidationResponse(BaseModel):
    """Workflow validation result"""
    
    valid: bool = Field(..., description="Whether the workflow is valid")
    errors: List[WorkflowValidationError] = Field(default_factory=list, description="Validation errors")
    warnings: List[WorkflowValidationError] = Field(default_factory=list, description="Validation warnings")
    node_count: int = Field(0, description="Total number of nodes")
    edge_count: int = Field(0, description="Total number of edges")
    has_start_node: bool = Field(False, description="Whether START node exists")
    has_end_node: bool = Field(False, description="Whether END node exists")
    has_cycles: bool = Field(False, description="Whether the workflow has cycles")
    unreachable_nodes: List[str] = Field(default_factory=list, description="IDs of unreachable nodes")
    
    class Config:
        json_schema_extra = {
            "example": {
                "valid": True,
                "errors": [],
                "warnings": [],
                "node_count": 5,
                "edge_count": 4,
                "has_start_node": True,
                "has_end_node": True,
                "has_cycles": False,
                "unreachable_nodes": []
            }
        }


class WorkflowTemplateResponse(BaseModel):
    """Workflow template for React Flow"""
    
    id: UUID = Field(..., description="Template UUID")
    name: str = Field(..., description="Template name")
    description: str = Field(..., description="Template description")
    category: str = Field(..., description="Template category (budgeted, unbudgeted)")
    react_flow_json: Dict[str, Any] = Field(..., description="React Flow JSON structure")
    is_default: bool = Field(False, description="Whether this is a default template")
    created_at: str = Field(..., description="Creation timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440002",
                "name": "Three-Level Approval (Budgeted)",
                "description": "Manager → Director → Executive approval flow",
                "category": "budgeted",
                "react_flow_json": {
                    "nodes": [],
                    "edges": []
                },
                "is_default": True,
                "created_at": "2025-10-22T00:00:00Z"
            }
        }


class WorkflowCreateRequest(BaseModel):
    """Request to create a new workflow"""
    
    name: str = Field(..., description="Workflow name", min_length=1, max_length=255)
    description: Optional[str] = Field(None, description="Workflow description")
    react_flow: Dict[str, Any] = Field(..., description="React Flow JSON (nodes, edges, viewport)")
    workflow_type: str = Field(..., description="Type of workflow (e.g., 'capex_approval')")
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "Approval Flow",
                "description": "Approval workflow",
                "workflow_type": "approval",
                "react_flow": {
                    "nodes": [
                        {
                            "id": "start-1",
                            "type": "start",
                            "position": {"x": 400, "y": 100},
                            "data": {
                                "nodeType": "start",
                                "label": "On Proposal Submit"
                            }
                        }
                    ],
                    "edges": []
                }
            }
        }


class UpdateWorkflowRequest(BaseModel):
    """Request to update an existing workflow"""
    
    react_flow: Dict[str, Any] = Field(..., description="Updated React Flow JSON (nodes, edges, viewport)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "react_flow": {
                    "nodes": [
                        {
                            "id": "start-1",
                            "type": "start",
                            "position": {"x": 400, "y": 100},
                            "data": {
                                "nodeType": "start",
                                "label": "On Proposal Submit"
                            }
                        }
                    ],
                    "edges": []
                }
            }
        }


class WorkflowDefinitionResponse(BaseModel):
    """Workflow definition response with React Flow and executable format"""
    
    id: UUID = Field(..., description="Workflow definition UUID")
    name: str = Field(..., description="Workflow name")
    description: Optional[str] = Field(None, description="Workflow description")
    workflow_type: str = Field(..., description="Type of workflow (e.g., 'capex_approval')")
    workflow_flavor: str = Field(..., description="How workflow was created: 'visual', 'code', 'template'")
    is_active: bool = Field(..., description="Whether workflow is active")
    react_flow: Optional[Dict[str, Any]] = Field(None, description="React Flow JSON (ui_definition)")
    definition: Dict[str, Any] = Field(..., description="Executable workflow definition (steps)")
    settings: Optional[Dict[str, Any]] = Field(None, description="Workflow settings and metadata")
    created_at: str = Field(..., description="Creation timestamp")
    updated_at: str = Field(..., description="Last update timestamp")
    created_by: Optional[UUID] = Field(None, description="User who created the workflow")
    updated_by: Optional[UUID] = Field(None, description="User who last updated the workflow")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440003",
                "name": "CapEx Approval Flow",
                "description": "Three-level approval workflow",
                "workflow_type": "capex_approval",
                "workflow_flavor": "visual",
                "is_active": True,
                "react_flow": {
                    "nodes": [],
                    "edges": []
                },
                "definition": {
                    "steps": []
                },
                "settings": {
                    "node_count": 5,
                    "edge_count": 4,
                    "step_count": 3
                },
                "created_at": "2025-10-22T00:00:00Z",
                "updated_at": "2025-10-22T00:00:00Z",
                "created_by": "550e8400-e29b-41d4-a716-446655440001",
                "updated_by": "550e8400-e29b-41d4-a716-446655440001"
            }
        }

