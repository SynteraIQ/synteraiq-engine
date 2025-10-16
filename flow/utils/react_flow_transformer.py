"""
React Flow Transformer

Transforms React Flow JSON (frontend format) into executable workflow definitions.

Key Responsibilities:
1. Parse React Flow nodes and edges
2. Build execution graph (topological sort)
3. Detect sequential vs parallel execution patterns
4. Map node types to agent types
5. Create StepGroups with proper execution modes
"""

from typing import Dict, List, Any, Set, Optional, Tuple
from dataclasses import dataclass
from collections import defaultdict, deque

from flow.core.models import (
    WorkflowDefinition,
    StepGroup,
    Step,
    StepType,
    ExecutionType
)


@dataclass
class ReactFlowNode:
    """Parsed React Flow node."""
    id: str
    type: str
    label: str
    agent_type: str
    config: Dict[str, Any]
    position: Dict[str, float]


@dataclass
class ReactFlowEdge:
    """Parsed React Flow edge."""
    id: str
    source: str
    target: str


class ReactFlowTransformer:
    """
    Transform React Flow JSON into executable workflow definition.
    
    Transformation process:
    1. Parse nodes and edges
    2. Build dependency graph
    3. Perform topological sort
    4. Detect parallel execution opportunities
    5. Group steps into StepGroups
    6. Map node types to agent types
    """
    
    # Node type to agent type mapping
    NODE_TYPE_MAPPING = {
        "validation": "validation_agent",
        "approval": "approval_agent",
        "notification": "notification_agent",
        "email": "email_agent",
        "webhook": "webhook_agent",
        "transform": "transform_agent",
        "condition": "condition_agent",
        "delay": "delay_agent",
        "ai_task": "llm_agent",
        "database": "database_agent",
    }
    
    # Node type to StepType mapping
    NODE_TYPE_TO_STEP_TYPE = {
        "validation": StepType.VALIDATION,
        "approval": StepType.APPROVAL,
        "notification": StepType.NOTIFICATION,
        "email": StepType.NOTIFICATION,
        "webhook": StepType.INTEGRATION,
        "transform": StepType.COMPUTATION,
        "condition": StepType.DECISION,
        "delay": StepType.COMPUTATION,
        "ai_task": StepType.AI_TASK,
        "database": StepType.DATA_FETCH,
    }
    
    def __init__(self):
        self.nodes: Dict[str, ReactFlowNode] = {}
        self.edges: List[ReactFlowEdge] = []
        self.adjacency_list: Dict[str, List[str]] = defaultdict(list)
        self.reverse_adjacency: Dict[str, List[str]] = defaultdict(list)
    
    def transform(self, react_flow_data: Dict[str, Any]) -> WorkflowDefinition:
        """
        Transform React Flow JSON to WorkflowDefinition.
        
        Args:
            react_flow_data: Complete React Flow JSON with nodes and edges
            
        Returns:
            WorkflowDefinition ready for execution
            
        Raises:
            ValueError: If workflow structure is invalid
        """
        # Extract React Flow structure
        rf_json = react_flow_data.get("react_flow", react_flow_data)
        nodes_data = rf_json.get("nodes", [])
        edges_data = rf_json.get("edges", [])
        
        # Parse nodes and edges
        self._parse_nodes(nodes_data)
        self._parse_edges(edges_data)
        
        # Build graph
        self._build_graph()
        
        # Validate graph (no cycles, connected)
        self._validate_graph()
        
        # Perform topological sort to get execution order
        sorted_node_ids = self._topological_sort()
        
        # Detect parallel execution opportunities
        execution_levels = self._detect_execution_levels(sorted_node_ids)
        
        # Build step groups
        step_groups = self._build_step_groups(execution_levels)
        
        # Create workflow definition
        workflow_def = WorkflowDefinition(
            name=react_flow_data.get("name", "Visual Workflow"),
            description=react_flow_data.get("description", ""),
            version="1.0.0",
            step_groups=step_groups,
            triggers=[],
            inputs_schema={},
            outputs_schema={},
            metadata={
                "source": "react_flow",
                "node_count": len(self.nodes),
                "edge_count": len(self.edges)
            }
        )
        
        return workflow_def
    
    def _parse_nodes(self, nodes_data: List[Dict[str, Any]]):
        """Parse React Flow nodes into internal format."""
        for node_data in nodes_data:
            node_id = node_data["id"]
            node_type = node_data["type"]
            data = node_data.get("data", {})
            
            # Get agent type (from data or mapping)
            agent_type = data.get("agent_type")
            if not agent_type:
                agent_type = self.NODE_TYPE_MAPPING.get(node_type, f"{node_type}_agent")
            
            self.nodes[node_id] = ReactFlowNode(
                id=node_id,
                type=node_type,
                label=data.get("label", node_type),
                agent_type=agent_type,
                config=data.get("config", {}),
                position=node_data.get("position", {"x": 0, "y": 0})
            )
    
    def _parse_edges(self, edges_data: List[Dict[str, Any]]):
        """Parse React Flow edges into internal format."""
        for edge_data in edges_data:
            edge = ReactFlowEdge(
                id=edge_data["id"],
                source=edge_data["source"],
                target=edge_data["target"]
            )
            self.edges.append(edge)
    
    def _build_graph(self):
        """Build adjacency lists for graph traversal."""
        for edge in self.edges:
            self.adjacency_list[edge.source].append(edge.target)
            self.reverse_adjacency[edge.target].append(edge.source)
    
    def _validate_graph(self):
        """Validate workflow graph structure."""
        # Check for cycles using DFS
        if self._has_cycle():
            raise ValueError("Workflow contains circular dependencies")
        
        # Check all nodes are reachable
        start_nodes = self._find_start_nodes()
        if not start_nodes:
            raise ValueError("Workflow has no starting nodes (all nodes have predecessors)")
        
        # Verify all nodes exist in edges
        for edge in self.edges:
            if edge.source not in self.nodes:
                raise ValueError(f"Edge references non-existent source node: {edge.source}")
            if edge.target not in self.nodes:
                raise ValueError(f"Edge references non-existent target node: {edge.target}")
    
    def _has_cycle(self) -> bool:
        """Check if graph has cycles using DFS."""
        visited = set()
        rec_stack = set()
        
        def dfs(node_id: str) -> bool:
            visited.add(node_id)
            rec_stack.add(node_id)
            
            for neighbor in self.adjacency_list.get(node_id, []):
                if neighbor not in visited:
                    if dfs(neighbor):
                        return True
                elif neighbor in rec_stack:
                    return True
            
            rec_stack.remove(node_id)
            return False
        
        for node_id in self.nodes:
            if node_id not in visited:
                if dfs(node_id):
                    return True
        
        return False
    
    def _find_start_nodes(self) -> List[str]:
        """Find nodes with no incoming edges (start of workflow)."""
        nodes_with_incoming = set(self.reverse_adjacency.keys())
        all_nodes = set(self.nodes.keys())
        start_nodes = all_nodes - nodes_with_incoming
        return list(start_nodes)
    
    def _topological_sort(self) -> List[str]:
        """
        Perform topological sort using Kahn's algorithm.
        
        Returns:
            List of node IDs in execution order
        """
        # Calculate in-degree for each node
        in_degree = {node_id: 0 for node_id in self.nodes}
        for node_id in self.nodes:
            for neighbor in self.adjacency_list.get(node_id, []):
                in_degree[neighbor] += 1
        
        # Start with nodes that have no dependencies
        queue = deque([node_id for node_id, degree in in_degree.items() if degree == 0])
        sorted_nodes = []
        
        while queue:
            node_id = queue.popleft()
            sorted_nodes.append(node_id)
            
            # Reduce in-degree for neighbors
            for neighbor in self.adjacency_list.get(node_id, []):
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)
        
        if len(sorted_nodes) != len(self.nodes):
            raise ValueError("Topological sort failed - graph has cycles")
        
        return sorted_nodes
    
    def _detect_execution_levels(self, sorted_nodes: List[str]) -> List[List[str]]:
        """
        Group nodes into execution levels based on dependencies.
        Nodes in the same level can execute in parallel.
        
        Args:
            sorted_nodes: Topologically sorted node IDs
            
        Returns:
            List of levels, each level is a list of node IDs that can run in parallel
        """
        # Calculate level for each node (max distance from start)
        levels = {}
        
        for node_id in sorted_nodes:
            # Level is max level of predecessors + 1
            predecessors = self.reverse_adjacency.get(node_id, [])
            if not predecessors:
                levels[node_id] = 0
            else:
                max_pred_level = max(levels[pred] for pred in predecessors)
                levels[node_id] = max_pred_level + 1
        
        # Group nodes by level
        max_level = max(levels.values()) if levels else 0
        execution_levels = [[] for _ in range(max_level + 1)]
        
        for node_id, level in levels.items():
            execution_levels[level].append(node_id)
        
        return execution_levels
    
    def _build_step_groups(self, execution_levels: List[List[str]]) -> List[StepGroup]:
        """
        Build StepGroups from execution levels.
        
        Args:
            execution_levels: List of node ID lists, one per execution level
            
        Returns:
            List of StepGroups ready for execution
        """
        step_groups = []
        
        for level_index, node_ids in enumerate(execution_levels):
            if not node_ids:
                continue
            
            # Determine execution type
            # If level has multiple nodes, they can run in parallel
            execution_type = (
                ExecutionType.PARALLEL if len(node_ids) > 1
                else ExecutionType.SEQUENTIAL
            )
            
            # Create steps for this level
            steps = []
            for node_id in node_ids:
                node = self.nodes[node_id]
                step = self._create_step_from_node(node)
                steps.append(step)
            
            # Create step group
            group = StepGroup(
                id=f"level-{level_index}",
                name=f"Execution Level {level_index}",
                description=f"Step group with {execution_type.value} execution",
                execution_type=execution_type,
                steps=steps,
                stop_on_failure=True,
                max_parallel=None,
                metadata={
                    "level": level_index,
                    "node_count": len(node_ids)
                }
            )
            
            step_groups.append(group)
        
        return step_groups
    
    def _create_step_from_node(self, node: ReactFlowNode) -> Step:
        """
        Create a Step from a React Flow node.
        
        Args:
            node: Parsed React Flow node
            
        Returns:
            Step ready for execution
        """
        # Get step type
        step_type = self.NODE_TYPE_TO_STEP_TYPE.get(
            node.type,
            StepType.COMPUTATION
        )
        
        # Create step
        step = Step(
            id=node.id,
            name=node.label,
            type=step_type,
            agent_type=node.agent_type,
            inputs=node.config,
            outputs_schema={},
            timeout_seconds=node.config.get("timeout_seconds", 300),
            retries=node.config.get("retries", 0),
            retry_delay_seconds=node.config.get("retry_delay_seconds", 60),
            rules=[],
            metadata={
                "node_type": node.type,
                "position": node.position
            }
        )
        
        return step
    
    def get_graph_summary(self) -> Dict[str, Any]:
        """Get summary of the workflow graph."""
        return {
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "start_nodes": self._find_start_nodes(),
            "node_types": list(set(node.type for node in self.nodes.values())),
            "max_depth": self._calculate_max_depth()
        }
    
    def _calculate_max_depth(self) -> int:
        """Calculate maximum depth of the workflow graph."""
        if not self.nodes:
            return 0
        
        sorted_nodes = self._topological_sort()
        execution_levels = self._detect_execution_levels(sorted_nodes)
        return len(execution_levels)


# Convenience function
def transform_react_flow(react_flow_data: Dict[str, Any]) -> WorkflowDefinition:
    """
    Transform React Flow JSON to WorkflowDefinition.
    
    Args:
        react_flow_data: React Flow JSON with nodes and edges
        
    Returns:
        WorkflowDefinition ready for execution
    """
    transformer = ReactFlowTransformer()
    return transformer.transform(react_flow_data)

