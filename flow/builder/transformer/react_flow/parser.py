"""
React Flow Parser (Type-Safe)

Parses and validates React Flow JSON to type-safe Pydantic models.

Features:
- Safe JSON parsing
- Pydantic validation
- User-friendly error messages
- Validation result aggregation
"""

from typing import Dict, Any, List, Optional
from pydantic import ValidationError

from flow.builder.models import (
    ReactFlowWorkflow,
    ValidationError as WorkflowValidationError,
    ValidationResult
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ReactFlowParser:
    """
    Type-safe parser for React Flow JSON.
    
    Converts raw JSON to validated Pydantic models.
    
    Usage:
        parser = ReactFlowParser()
        result = parser.parse(json_data)
        
        if result.valid:
            workflow = result.workflow
            # Use validated workflow
        else:
            # Handle validation errors
            for error in result.errors:
                print(f"{error.field}: {error.message}")
    """
    
    def parse(self, json_data: Dict[str, Any]) -> 'ParseResult':
        """
        Parse React Flow JSON to validated workflow model.
        
        Args:
            json_data: Raw JSON data from frontend
            
        Returns:
            ParseResult with validation status and errors
            
        Example:
            json_data = {
                "nodes": [
                    {
                        "id": "start-1",
                        "type": "start",
                        "position": {"x": 100, "y": 100},
                        "data": {"label": "Start"}
                    },
                    ...
                ],
                "edges": [...]
            }
            
            result = parser.parse(json_data)
            if result.valid:
                print(f"Valid workflow with {len(result.workflow.nodes)} nodes")
            else:
                print(f"Validation failed: {result.error_summary}")
        """
        try:
            logger.info(f"Parsing React Flow JSON")
            
            # Preprocess frontend JSON to normalize format
            normalized_data = self._preprocess_frontend_json(json_data)
            
            # Validate with Pydantic
            workflow = ReactFlowWorkflow(**normalized_data)
            
            logger.info(
                f"Successfully parsed workflow: {len(workflow.nodes)} nodes, "
                f"{len(workflow.edges)} edges"
            )
            
            return ParseResult(
                valid=True,
                workflow=workflow,
                errors=[],
                warnings=[]
            )
            
        except ValidationError as e:
            logger.warning(f"React Flow validation failed: {len(e.errors())} errors")
            
            # Format Pydantic errors to user-friendly format
            errors = self._format_validation_errors(e)
            
            return ParseResult(
                valid=False,
                workflow=None,
                errors=errors,
                warnings=[]
            )
        
        except Exception as e:
            logger.error(f"Unexpected error parsing React Flow JSON: {e}", exc_info=True)
            
            return ParseResult(
                valid=False,
                workflow=None,
                errors=[
                    WorkflowValidationError(
                        field="workflow",
                        message=f"Unexpected error: {str(e)}",
                        error_type="unexpected_error"
                    )
                ],
                warnings=[]
            )
    
    def _format_validation_errors(
        self,
        validation_error: ValidationError
    ) -> List[WorkflowValidationError]:
        """
        Format Pydantic validation errors to user-friendly format.
        
        Args:
            validation_error: Pydantic ValidationError
            
        Returns:
            List of formatted validation errors
        """
        formatted_errors = []
        
        for error in validation_error.errors():
            # Build field path (e.g., "nodes[0].data.approvers")
            field_path = self._build_field_path(error['loc'])
            
            # Get user-friendly message
            message = self._format_error_message(error)
            
            formatted_errors.append(
                WorkflowValidationError(
                    field=field_path,
                    message=message,
                    error_type=error['type']
                )
            )
        
        return formatted_errors
    
    def _build_field_path(self, location: tuple) -> str:
        """
        Build readable field path from Pydantic location.
        
        Args:
            location: Pydantic error location tuple
            
        Returns:
            Readable field path
            
        Example:
            ('nodes', 0, 'data', 'approvers') → "nodes[0].data.approvers"
        """
        parts = []
        for part in location:
            if isinstance(part, int):
                # Array index
                if parts:
                    parts[-1] += f"[{part}]"
                else:
                    parts.append(f"[{part}]")
            else:
                # Field name
                parts.append(str(part))
        
        return ".".join(parts)
    
    def _format_error_message(self, error: Any) -> str:
        """
        Format error message to be user-friendly.
        
        Args:
            error: Pydantic error dict
            
        Returns:
            User-friendly error message
        """
        error_type = error['type']
        msg = error['msg']
        
        # Enhance common error messages
        if error_type == 'value_error.missing':
            return f"Required field is missing"
        
        elif error_type == 'type_error.enum':
            return f"Invalid value. {msg}"
        
        elif error_type == 'value_error.list.min_items':
            return f"List must have at least {error.get('ctx', {}).get('limit_value', 1)} items"
        
        elif error_type == 'value_error.str.min_length':
            return f"String must be at least {error.get('ctx', {}).get('limit_value', 1)} characters"
        
        elif error_type == 'value_error.str.max_length':
            return f"String must be at most {error.get('ctx', {}).get('limit_value', 1)} characters"
        
        elif 'duplicate' in msg.lower():
            return "Duplicate value found (must be unique)"
        
        elif 'non-existent' in msg.lower():
            return msg  # Already user-friendly
        
        else:
            return msg
    
    def _preprocess_frontend_json(self, json_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Preprocess frontend React Flow JSON to normalize it to expected format.
        
        Handles:
        - Sequential group nodes (type "sequential") -> flatten children with proper edge rewiring
        - selectedUser format -> approvers array
        - emailNotification -> notification
        - buttonEdge -> default
        
        Args:
            json_data: Raw frontend JSON
            
        Returns:
            Normalized JSON ready for Pydantic validation
        """
        normalized = json_data.copy()
        nodes = normalized.get('nodes', [])
        edges = normalized.get('edges', [])
        
        # Track group nodes and their children
        group_nodes = {}
        child_to_parent = {}
        
        # First pass: identify group nodes and their children
        for node in nodes:
            if node.get('type') in ['sequential', 'parallel']:
                group_nodes[node['id']] = {
                    'type': node['type'],
                    'children': [],
                    'first_child': None,
                    'last_child': None
                }
            elif 'parentId' in node:
                parent_id = node.get('parentId')
                child_to_parent[node['id']] = parent_id
                if parent_id not in group_nodes:
                    group_nodes[parent_id] = {
                        'type': 'sequential',
                        'children': [],
                        'first_child': None,
                        'last_child': None
                    }
                group_nodes[parent_id]['children'].append(node['id'])
        
        # Find first and last child for each group
        for group_id, group_info in group_nodes.items():
            children = group_info['children']
            if not children:
                continue
            
            # Build child edge map
            child_edges = [e for e in edges if e.get('source') in children and e.get('target') in children]
            
            # Find first child (no incoming edge from other children)
            for child_id in children:
                has_incoming = any(e.get('target') == child_id and e.get('source') in children for e in child_edges)
                if not has_incoming:
                    group_info['first_child'] = child_id
                    break
            
            # Find last child (no outgoing edge to other children)
            for child_id in children:
                has_outgoing = any(e.get('source') == child_id and e.get('target') in children for e in child_edges)
                if not has_outgoing:
                    group_info['last_child'] = child_id
                    break
        
        # Process nodes
        normalized_nodes = []
        for node in nodes:
            node = node.copy()
            
            # Skip group container nodes
            if node.get('type') in ['sequential', 'parallel']:
                continue
                
            if node.get('type') == 'role':
                node['type'] = 'approval'
            
            # Normalize node type
            if node.get('type') == 'emailNotification':
                node['type'] = 'notification'
            
            # Handle approval nodes with selectedUser format
            if node.get('type') == 'approval' and node.get('data'):
                data = node['data']
                
                # Convert selectedUser to approvers array
                if 'selectedUser' in data and 'approvers' not in data:
                    selected_user = data['selectedUser']
                    data['approvers'] = [selected_user.get('id') or selected_user.get('email')]
                    # Keep other user info in the data
                    data['approver_name'] = selected_user.get('full_name') or selected_user.get('name')
                    data['approver_email'] = selected_user.get('email')
                
                # Convert selectedRole to approvers array (role-based approval)
                if 'selectedRole' in data and 'approvers' not in data:
                    selected_role = data['selectedRole']
                    role_id = selected_role.get('id')
                    
                    # For role-based approvals, store role info in a special format
                    # The approvers field will contain the role ID with a prefix
                    if role_id:
                        data['approvers'] = [f"role:{role_id}"]
                        # Keep role metadata for reference
                        data['approval_type'] = 'role'
                        data['role_id'] = role_id
                        data['role_name'] = selected_role.get('name')
                        data['role_description'] = selected_role.get('description')
            
            # Handle notification nodes with single recipient
            if node.get('type') == 'notification' and node.get('data'):
                data = node['data']
                if 'recipient' in data and 'recipients' not in data:
                    # Convert single recipient to array
                    data['recipients'] = [data['recipient']]
            
            # Remove parentId from node
            node.pop('parentId', None)
            
            normalized_nodes.append(node)
        
        # Normalize edges - rewire edges that connect to/from groups
        normalized_edges = []
        for edge in edges:
            edge = edge.copy()
            
            source = edge.get('source')
            target = edge.get('target')
            
            # Rewire edges connecting to groups
            if source in group_nodes:
                # Edge from group -> rewire to last child of group
                source = group_nodes[source].get('last_child') or source
                edge['source'] = source
            
            if target in group_nodes:
                # Edge to group -> rewire to first child of group
                target = group_nodes[target].get('first_child') or target
                edge['target'] = target
            
            # Skip edges that still reference group nodes (couldn't rewire)
            if edge['source'] in group_nodes or edge['target'] in group_nodes:
                continue
            
            # Normalize edge type
            if edge.get('type') == 'buttonEdge':
                edge['type'] = 'default'
            
            normalized_edges.append(edge)
        
        normalized['nodes'] = normalized_nodes
        normalized['edges'] = normalized_edges
        
        logger.info(f"Preprocessed frontend JSON: {len(nodes)} -> {len(normalized_nodes)} nodes, "
                   f"{len(edges)} -> {len(normalized_edges)} edges, removed {len(group_nodes)} group nodes")
        
        return normalized
    
    def validate_and_warn(
        self,
        json_data: Dict[str, Any]
    ) -> 'ParseResult':
        """
        Parse and provide warnings for potential issues.
        
        This method adds additional checks beyond Pydantic validation,
        such as:
        - Too many nodes (performance warning)
        - Complex branching (maintenance warning)
        - Naming conventions
        
        Args:
            json_data: Raw JSON data
            
        Returns:
            ParseResult with errors and warnings
        """
        result = self.parse(json_data)
        
        if not result.valid or not result.workflow:
            return result
        
        # Add warnings
        warnings = []
        workflow = result.workflow
        
        # Warning: Too many nodes
        if len(workflow.nodes) > 50:
            warnings.append(
                f"Workflow has {len(workflow.nodes)} nodes. "
                f"Consider breaking into smaller workflows for better maintainability."
            )
        
        # Warning: High fan-out (many edges from one node)
        for node in workflow.nodes:
            outgoing = workflow.get_outgoing_edges(node.id)
            if len(outgoing) > 5:
                warnings.append(
                    f"Node '{node.data.get('label', node.id)}' has {len(outgoing)} "
                    f"outgoing connections. Consider simplifying the branching logic."
                )
        
        # Warning: Deep nesting
        max_depth = self._calculate_max_depth(workflow)
        if max_depth > 10:
            warnings.append(
                f"Workflow has depth of {max_depth} levels. "
                f"Consider flattening for better readability."
            )
        
        # Warning: Unnamed nodes
        unnamed_count = sum(
            1 for node in workflow.nodes
            if not node.data.get('label') or node.data.get('label') == 'Unnamed'
        )
        if unnamed_count > 0:
            warnings.append(
                f"{unnamed_count} nodes are unnamed. "
                f"Consider adding descriptive labels."
            )
        
        return ParseResult(
            valid=True,
            workflow=workflow,
            errors=[],
            warnings=warnings
        )
    
    def _calculate_max_depth(self, workflow: ReactFlowWorkflow) -> int:
        """
        Calculate maximum depth of workflow (longest path from start to end).
        
        Args:
            workflow: Validated workflow
            
        Returns:
            Maximum depth
        """
        from collections import deque
        
        # Find start node
        start_nodes = [n for n in workflow.nodes if n.type.value == 'start']
        if not start_nodes:
            return 0
        
        # BFS to find longest path
        queue = deque([(start_nodes[0].id, 0)])
        max_depth = 0
        visited = set()
        
        while queue:
            node_id, depth = queue.popleft()
            
            if node_id in visited:
                continue
            
            visited.add(node_id)
            max_depth = max(max_depth, depth)
            
            # Add outgoing nodes
            for edge in workflow.get_outgoing_edges(node_id):
                queue.append((edge.target, depth + 1))
        
        return max_depth


# ============================================================================
# Result Models (Type-Safe)
# ============================================================================

class ParseResult:
    """
    Type-safe result of parsing operation.
    
    Attributes:
        valid: Whether parsing succeeded
        workflow: Parsed workflow (if valid)
        errors: List of validation errors
        warnings: List of warnings
    """
    
    def __init__(
        self,
        valid: bool,
        workflow: Optional[ReactFlowWorkflow] = None,
        errors: Optional[List[WorkflowValidationError]] = None,
        warnings: Optional[List[str]] = None
    ):
        self.valid = valid
        self.workflow = workflow
        self.errors = errors or []
        self.warnings = warnings or []
    
    @property
    def error_count(self) -> int:
        """Number of errors"""
        return len(self.errors)
    
    @property
    def warning_count(self) -> int:
        """Number of warnings"""
        return len(self.warnings)
    
    @property
    def error_summary(self) -> str:
        """Summary of all errors"""
        if not self.errors:
            return "No errors"
        
        return "; ".join(f"{e.field}: {e.message}" for e in self.errors[:3])
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses"""
        return {
            "valid": self.valid,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "errors": [
                {
                    "field": e.field,
                    "message": e.message,
                    "type": e.error_type
                }
                for e in self.errors
            ],
            "warnings": self.warnings
        }

