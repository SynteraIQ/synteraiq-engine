"""
React Flow Models (Type-Safe)

Pydantic models for React Flow JSON format.
These models provide strict type validation for visual workflow data.

Type Safety Features:
- Pydantic BaseModel for all structures
- Enum for node types (prevents typos)
- Field validation
- Nested model validation
- Extra fields forbidden
"""

from typing import Dict, Any, List, Optional, Literal
from pydantic import BaseModel, Field, validator, model_validator
from enum import Enum
from uuid import uuid4


# ============================================================================
# Enums (Type-Safe)
# ============================================================================

class NodeType(str, Enum):
    """ 
    Type-safe node types.
    
    Using Enum prevents typos and provides autocomplete.
    """
    START = "start"
    END = "end"
    APPROVAL = "approval"
    VALIDATION = "validation"
    NOTIFICATION = "notification"
    COMPUTATION = "computation"
    INTEGRATION = "integration"
    DECISION = "decision"
    PARALLEL = "parallel"
    SEQUENTIAL = "sequential"
    JOIN = "join"
    SPLIT = "split"


class EdgeType(str, Enum):
    """Type-safe edge types"""
    DEFAULT = "default"
    CONDITIONAL = "conditional"
    STRAIGHT = "straight"
    STEP = "step"
    SMOOTHSTEP = "smoothstep"


# ============================================================================
# Position Model
# ============================================================================

class Position(BaseModel):
    """
    Node position on canvas.
    
    Type-safe X, Y coordinates.
    """
    x: float = Field(..., description="X coordinate")
    y: float = Field(..., description="Y coordinate")
    
    class Config:
        extra = 'forbid'  # No extra fields allowed


# ============================================================================
# Node Data Models (Type-Safe by Node Type)
# ============================================================================

class BaseNodeData(BaseModel):
    """Base class for all node data"""
    label: str = Field(..., min_length=1, max_length=200, description="Node label")
    description: Optional[str] = Field(None, max_length=1000, description="Node description")
    
    class Config:
        extra = 'allow'  # Allow extra fields for flexibility


class ApproverRole(BaseModel):
    """Business role for approval"""
    id: str = Field(..., description="Business role ID")
    name: str = Field(..., description="Business role name")
    code: str = Field(..., description="Business role code")

    class Config:
        extra = 'allow'


class ApproverUser(BaseModel):
    """User for approval"""
    id: str = Field(..., description="User ID")
    email: str = Field(..., description="User email")
    name: Optional[str] = Field(None, description="User name")

    class Config:
        extra = 'allow'


class ApprovalNodeData(BaseNodeData):
    """
    Type-safe approval node data

    Frontend Schema (2025-10-26):
    - approvalType: "any" | "all" | "majority" - approval strategy
    - approverSelection: "roles" | "users" - how approvers are assigned
    - approverRoles: array of business role objects (when approverSelection='roles')
    - approverUsers: array of user objects (when approverSelection='users')
    """
    nodeType: str = Field(..., description="Node type identifier (must be 'approval')")
    approvalType: Literal["any", "all", "majority"] = Field(
        "any",
        description="Approval strategy: 'any' (OR), 'all' (AND/unanimous), 'majority' (>50%)",
        alias="approval_type"
    )
    approverSelection: Literal["roles", "users"] = Field(
        "roles",
        description="How to assign approvers: 'roles' (business roles) or 'users' (specific users)",
        alias="approver_selection"
    )
    approverRoles: List[ApproverRole] = Field(
        default_factory=list,
        description="Business roles that can approve (used when approverSelection='roles')",
        alias="approver_roles"
    )
    approverUsers: List[ApproverUser] = Field(
        default_factory=list,
        description="Specific users that can approve (used when approverSelection='users')",
        alias="approver_users"
    )
    timeout_hours: Optional[int] = Field(48, ge=1, le=720, description="Approval timeout in hours")

    class Config:
        populate_by_name = True  # Allow both camelCase and snake_case field names
        extra = 'allow'

    @validator('nodeType')
    def validate_node_type(cls, v):
        """Ensure nodeType is 'approval'"""
        if v != 'approval':
            raise ValueError("nodeType must be 'approval' for ApprovalNodeData")
        return v

    @validator('approverRoles')
    def validate_approver_roles(cls, v, values):
        """Validate approverRoles when approverSelection is 'roles'"""
        approver_selection = values.get('approverSelection') or values.get('approver_selection')
        if approver_selection == 'roles' and len(v) == 0:
            raise ValueError("At least one business role must be selected when approverSelection is 'roles'")
        return v

    @validator('approverUsers')
    def validate_approver_users(cls, v, values):
        """Validate approverUsers when approverSelection is 'users'"""
        approver_selection = values.get('approverSelection') or values.get('approver_selection')
        if approver_selection == 'users' and len(v) == 0:
            raise ValueError("At least one user must be selected when approverSelection is 'users'")
        return v


class ValidationNodeData(BaseNodeData):
    """Type-safe validation node data"""
    validation_type: str = Field(..., description="Type of validation")
    rules: List[Dict[str, Any]] = Field(default_factory=list, description="Validation rules")
    error_handling: Literal["stop", "continue", "retry"] = Field("stop", description="Error handling strategy")


class NotificationNodeData(BaseNodeData):
    """Type-safe notification node data"""
    recipients: List[str] = Field(..., min_length=1, description="Notification recipients")
    template: Optional[str] = Field(None, description="Email/notification template")
    channels: List[Literal["email", "sms", "slack", "webhook"]] = Field(
        default_factory=lambda: ["email"],
        description="Notification channels"
    )


class ComputationNodeData(BaseNodeData):
    """Type-safe computation node data"""
    computation_type: str = Field(..., description="Type of computation")
    inputs: Dict[str, Any] = Field(default_factory=dict, description="Computation inputs")
    outputs: List[str] = Field(default_factory=list, description="Expected output variables")


class DecisionNodeData(BaseNodeData):
    """Type-safe decision/conditional node data"""
    conditions: List[Dict[str, Any]] = Field(..., min_length=1, description="Decision conditions")
    default_branch: Optional[str] = Field(None, description="Default branch if no condition matches")


# ============================================================================
# React Flow Node (Type-Safe)
# ============================================================================

class ReactFlowNode(BaseModel):
    """
    Type-safe React Flow node.
    
    Validates:
    - Node ID uniqueness (via validator)
    - Node type (via Enum)
    - Position coordinates
    - Node-specific data
    """
    id: str = Field(..., min_length=1, description="Unique node ID")
    type: NodeType = Field(..., description="Node type")
    position: Position = Field(..., description="Node position on canvas")
    data: Dict[str, Any] = Field(..., description="Node configuration data")
    
    # Optional fields
    selected: Optional[bool] = Field(False, description="Is node selected")
    dragging: Optional[bool] = Field(False, description="Is node being dragged")
    width: Optional[int] = Field(None, ge=50, le=2000, description="Node width")
    height: Optional[int] = Field(None, ge=30, le=2000, description="Node height")
    
    class Config:
        extra = 'allow'  # Allow React Flow-specific fields
    
    @validator('data')
    def validate_node_data(cls, v, values):
        """
        Validate node data based on node type.
        
        This ensures each node type has required configuration.
        """
        node_type = values.get('type')
        
        if not node_type:
            return v
        
        # Validate required fields by node type
        if node_type == NodeType.APPROVAL:
            # Check for new approval schema (2025-10-26)
            if 'nodeType' not in v or v.get('nodeType') != 'approval':
                raise ValueError(f"Approval node requires 'nodeType' field with value 'approval'")
            if 'approvalType' not in v and 'approval_type' not in v:
                raise ValueError(f"Approval node requires 'approvalType' field")
            if 'approverSelection' not in v and 'approver_selection' not in v:
                raise ValueError(f"Approval node requires 'approverSelection' field")

            # Validate approver lists based on selection type
            approver_selection = v.get('approverSelection') or v.get('approver_selection')
            if approver_selection == 'roles':
                approver_roles = v.get('approverRoles') or v.get('approver_roles', [])
                if not approver_roles or len(approver_roles) == 0:
                    raise ValueError(f"Approval node with approverSelection='roles' requires at least one business role")
            elif approver_selection == 'users':
                approver_users = v.get('approverUsers') or v.get('approver_users', [])
                if not approver_users or len(approver_users) == 0:
                    raise ValueError(f"Approval node with approverSelection='users' requires at least one user")
        
        elif node_type == NodeType.VALIDATION:
            if 'validation_type' not in v:
                raise ValueError(f"Validation node requires 'validation_type' field")
        
        elif node_type == NodeType.NOTIFICATION:
            if 'recipients' not in v:
                raise ValueError(f"Notification node requires 'recipients' field")
        
        elif node_type == NodeType.COMPUTATION:
            if 'computation_type' not in v:
                raise ValueError(f"Computation node requires 'computation_type' field")
        
        elif node_type == NodeType.DECISION:
            if 'conditions' not in v:
                raise ValueError(f"Decision node requires 'conditions' field")
        
        return v


# ============================================================================
# React Flow Edge (Type-Safe)
# ============================================================================

class ReactFlowEdge(BaseModel):
    """
    Type-safe React Flow edge (connection).
    
    Validates:
    - Source and target node IDs
    - Edge type
    - Conditional logic (if applicable)
    """
    id: str = Field(..., min_length=1, description="Unique edge ID")
    source: str = Field(..., min_length=1, description="Source node ID")
    target: str = Field(..., min_length=1, description="Target node ID")
    type: Optional[EdgeType] = Field(EdgeType.DEFAULT, description="Edge type")
    
    # Optional fields
    label: Optional[str] = Field(None, max_length=100, description="Edge label")
    animated: Optional[bool] = Field(False, description="Is edge animated")
    data: Optional[Dict[str, Any]] = Field(None, description="Edge data (for conditionals)")
    
    # Source/target handles (for multi-input/output nodes)
    sourceHandle: Optional[str] = Field(None, description="Source handle ID")
    targetHandle: Optional[str] = Field(None, description="Target handle ID")
    
    class Config:
        extra = 'allow'  # Allow React Flow-specific fields
    
    @validator('target')
    def validate_not_self_loop(cls, v, values):
        """Prevent self-loops"""
        if v == values.get('source'):
            raise ValueError("Self-loops not allowed (source == target)")
        return v


# ============================================================================
# React Flow Workflow (Complete Type-Safe Model)
# ============================================================================

class ReactFlowWorkflow(BaseModel):
    """
    Type-safe complete React Flow workflow.
    
    This is the top-level model that validates the entire workflow JSON.
    
    Validates:
    - All nodes are valid
    - All edges connect existing nodes
    - Has exactly one start node
    - Has at least one end node
    - No orphaned nodes
    - No cycles (optional, can be validated separately)
    """
    nodes: List[ReactFlowNode] = Field(..., min_length=2, description="Workflow nodes")
    edges: List[ReactFlowEdge] = Field(..., min_length=1, description="Workflow edges")
    
    # Optional metadata
    viewport: Optional[Dict[str, Any]] = Field(None, description="Canvas viewport state")
    
    class Config:
        extra = 'forbid'  # Strict: no extra fields
    
    @model_validator(mode='after')
    def validate_workflow(self):
        """
        Validate entire workflow structure.
        
        Checks:
        1. Unique node IDs
        2. Edges connect existing nodes
        3. Has start node
        4. Has end node
        5. No orphaned nodes
        """
        nodes = self.nodes
        edges = self.edges
        
        if not nodes:
            raise ValueError("Workflow must have at least 2 nodes")
        
        # 1. Check unique node IDs
        node_ids = [node.id for node in nodes]
        if len(node_ids) != len(set(node_ids)):
            duplicates = [id for id in node_ids if node_ids.count(id) > 1]
            raise ValueError(f"Duplicate node IDs found: {set(duplicates)}")
        
        # 2. Check edges connect existing nodes
        node_id_set = set(node_ids)
        for edge in edges:
            if edge.source not in node_id_set:
                raise ValueError(f"Edge {edge.id} references non-existent source node: {edge.source}")
            if edge.target not in node_id_set:
                raise ValueError(f"Edge {edge.id} references non-existent target node: {edge.target}")
        
        # 3. Check for start node
        start_nodes = [node for node in nodes if node.type == NodeType.START]
        if len(start_nodes) == 0:
            raise ValueError("Workflow must have exactly one START node")
        if len(start_nodes) > 1:
            raise ValueError(f"Workflow can only have one START node, found {len(start_nodes)}")
        
        # 4. Check for end node
        end_nodes = [node for node in nodes if node.type == NodeType.END]
        if len(end_nodes) == 0:
            raise ValueError("Workflow must have at least one END node")
        
        # 5. Check for orphaned nodes (nodes not connected to anything)
        connected_nodes = set()
        for edge in edges:
            connected_nodes.add(edge.source)
            connected_nodes.add(edge.target)
        
        # Start and end nodes don't need to be connected in specific ways
        # but all other nodes should be connected
        orphaned = []
        for node in nodes:
            if node.type not in [NodeType.START, NodeType.END] and node.id not in connected_nodes:
                orphaned.append(node.id)
        
        if orphaned:
            raise ValueError(f"Orphaned nodes found (not connected): {orphaned}")
        
        return self
    
    def get_node_by_id(self, node_id: str) -> Optional[ReactFlowNode]:
        """Get node by ID"""
        for node in self.nodes:
            if node.id == node_id:
                return node
        return None
    
    def get_outgoing_edges(self, node_id: str) -> List[ReactFlowEdge]:
        """Get all edges going out from a node"""
        return [edge for edge in self.edges if edge.source == node_id]
    
    def get_incoming_edges(self, node_id: str) -> List[ReactFlowEdge]:
        """Get all edges coming into a node"""
        return [edge for edge in self.edges if edge.target == node_id]


# ============================================================================
# Validation Result (Type-Safe)
# ============================================================================

class ValidationError(BaseModel):
    """Type-safe validation error"""
    field: str = Field(..., description="Field path")
    message: str = Field(..., description="Error message")
    error_type: str = Field(..., description="Error type")


class ValidationResult(BaseModel):
    """Type-safe validation result"""
    valid: bool = Field(..., description="Is workflow valid")
    errors: List[ValidationError] = Field(default_factory=list, description="Validation errors")
    warnings: List[str] = Field(default_factory=list, description="Validation warnings")
    
    class Config:
        frozen = True  # Immutable

