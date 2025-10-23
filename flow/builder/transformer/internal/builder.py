"""
Workflow Builder (Type-Safe)

Transforms React Flow format to internal workflow format.

Features:
- Type-safe transformation
- Maps nodes to steps
- Builds step groups
- Resolves dependencies
- Handles parallel execution
"""

from typing import Dict, Any, List, Optional, Set
from uuid import UUID, uuid4
from collections import defaultdict

from flow.builder.models import ReactFlowWorkflow, ReactFlowNode, ReactFlowEdge, NodeType
from flow.core.models import (
    WorkflowDefinition,
    StepGroup,
    Step,
    StepType,
    ExecutionType
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowBuilder:
    """
    Type-safe workflow builder.
    
    Transforms React Flow format to internal workflow format.
    
    Transformation Steps:
    1. Map nodes to steps
    2. Detect step groups (parallel/sequential)
    3. Build dependencies
    4. Create workflow definition
    
    Usage:
        builder = WorkflowBuilder()
        workflow_def = builder.build(react_flow_workflow)
    """
    
    def build(
        self,
        react_flow: ReactFlowWorkflow,
        workflow_id: Optional[UUID] = None,
        name: Optional[str] = None
    ) -> WorkflowDefinition:
        """
        Build internal workflow definition from React Flow.
        
        Args:
            react_flow: Validated React Flow workflow
            workflow_id: Optional workflow ID (generates if not provided)
            name: Optional workflow name
            
        Returns:
            WorkflowDefinition ready for execution
            
        Example:
            builder = WorkflowBuilder()
            workflow_def = builder.build(
                react_flow_workflow,
                name="My CapEx Approval Workflow"
            )
        """
        logger.info(f"Building workflow from React Flow: {len(react_flow.nodes)} nodes")
        
        # 1. Map nodes to steps
        steps = self._map_nodes_to_steps(react_flow)
        logger.info(f"Mapped {len(steps)} steps")
        
        # 2. Build step groups
        step_groups = self._build_step_groups(react_flow, steps)
        logger.info(f"Created {len(step_groups)} step groups")
        
        # 3. Extract triggers from start node
        triggers = self._extract_triggers(react_flow)
        logger.info(f"Extracted {len(triggers)} triggers")
        
        # 4. Create workflow definition
        workflow_def = WorkflowDefinition(
            name=name or "Untitled Workflow",
            description="Workflow created from visual builder",
            step_groups=step_groups,
            triggers=triggers,
            metadata=self._build_metadata(react_flow)
        )
        
        logger.info(f"Built workflow definition: {workflow_def.name}")
        return workflow_def
    
    def _map_nodes_to_steps(
        self,
        react_flow: ReactFlowWorkflow
    ) -> Dict[str, Step]:
        """
        Map React Flow nodes to internal Step models.
        
        Args:
            react_flow: React Flow workflow
            
        Returns:
            Dictionary mapping node IDs to Steps
        """
        steps = {}
        
        for node in react_flow.nodes:
            # Skip start/end nodes (they're not actual steps)
            if node.type in [NodeType.START, NodeType.END]:
                continue
            
            step = self._node_to_step(node)
            steps[node.id] = step
        
        return steps
    
    def _node_to_step(self, node: ReactFlowNode) -> Step:
        """
        Convert a single React Flow node to a Step.
        
        Args:
            node: React Flow node
            
        Returns:
            Internal Step model
        """
        # Map node type to step type
        step_type = self._map_node_type_to_step_type(node.type)
        
        # Extract configuration from node data
        config = self._extract_step_config(node)
        
        return Step(
            id=node.id,
            name=node.data.get('label', 'Unnamed Step'),
            type=step_type,
            agent_type=self._get_agent_type(node),
            inputs=config.get('inputs', {}),
            outputs_schema=config.get('outputs_schema', {}),
            rules=config.get('rules', []),
            timeout_seconds=config.get('timeout_seconds'),
            retries=config.get('retries', 0),
            retry_delay_seconds=config.get('retry_delay_seconds', 60),
            metadata={
                'position': node.position.dict(),
                'original_type': node.type.value
            }
        )
    
    def _map_node_type_to_step_type(self, node_type: NodeType) -> StepType:
        """Map React Flow node type to internal step type"""
        mapping = {
            NodeType.APPROVAL: StepType.APPROVAL,
            NodeType.VALIDATION: StepType.VALIDATION,
            NodeType.NOTIFICATION: StepType.NOTIFICATION,
            NodeType.COMPUTATION: StepType.COMPUTATION,
            NodeType.INTEGRATION: StepType.INTEGRATION,
            NodeType.DECISION: StepType.DECISION,
        }
        return mapping.get(node_type, StepType.COMPUTATION)
    
    def _get_agent_type(self, node: ReactFlowNode) -> str:
        """
        Determine agent type for a node.
        
        Args:
            node: React Flow node
            
        Returns:
            Agent type string
        """
        # Check if node data specifies agent
        if 'agent_type' in node.data:
            return node.data['agent_type']
        
        # Default agents based on node type
        defaults = {
            NodeType.APPROVAL: 'approval_agent',
            NodeType.VALIDATION: 'validation_agent',
            NodeType.NOTIFICATION: 'notification_agent',
            NodeType.COMPUTATION: 'computation_agent',
            NodeType.INTEGRATION: 'integration_agent',
            NodeType.DECISION: 'decision_agent',
        }
        
        return defaults.get(node.type, 'generic_agent')
    
    def _extract_step_config(self, node: ReactFlowNode) -> Dict[str, Any]:
        """
        Extract step configuration from node data.
        
        Args:
            node: React Flow node
            
        Returns:
            Configuration dictionary
        """
        config = {}
        data = node.data
        
        # Inputs
        config['inputs'] = {}
        
        if node.type == NodeType.APPROVAL:
            config['inputs'] = {
                'approvers': data.get('approvers', []),
                'approval_type': data.get('approval_type', 'all'),
                'threshold': data.get('threshold'),
                'timeout_hours': data.get('timeout_hours', 48)
            }
        
        elif node.type == NodeType.VALIDATION:
            config['inputs'] = {
                'validation_type': data.get('validation_type'),
                'rules': data.get('rules', []),
                'error_handling': data.get('error_handling', 'stop')
            }
        
        elif node.type == NodeType.NOTIFICATION:
            config['inputs'] = {
                'recipients': data.get('recipients', []),
                'template': data.get('template'),
                'channels': data.get('channels', ['email'])
            }
        
        elif node.type == NodeType.COMPUTATION:
            config['inputs'] = {
                'computation_type': data.get('computation_type'),
                'parameters': data.get('inputs', {}),
                'expected_outputs': data.get('outputs', [])
            }
        
        elif node.type == NodeType.DECISION:
            config['inputs'] = {
                'conditions': data.get('conditions', []),
                'default_branch': data.get('default_branch')
            }
        
        # Timeout
        if 'timeout_hours' in data:
            config['timeout_seconds'] = data['timeout_hours'] * 3600
        
        # Retry config
        if 'retry' in data:
            config['retry_config'] = data['retry']
        
        return config
    
    def _build_step_groups(
        self,
        react_flow: ReactFlowWorkflow,
        steps: Dict[str, Step]
    ) -> List[StepGroup]:
        """
        Build step groups from workflow structure.
        
        Analyzes the workflow graph to identify:
        - Sequential execution chains
        - Parallel execution branches
        - Gateway patterns
        
        Args:
            react_flow: React Flow workflow
            steps: Mapped steps
            
        Returns:
            List of step groups
        """
        # Find start node
        start_node = next(
            (n for n in react_flow.nodes if n.type == NodeType.START),
            None
        )
        
        if not start_node:
            return []
        
        # Detect execution pattern
        groups: List[StepGroup] = []
        visited: Set[str] = set()
        
        # Start traversal from start node
        current_nodes = [edge.target for edge in react_flow.get_outgoing_edges(start_node.id)]
        
        group_id = 0
        current_sequential_chain: List[Step] = []
        
        def flush_sequential_chain():
            nonlocal group_id, current_sequential_chain
            if current_sequential_chain:
                groups.append(
                    StepGroup(
                        id=f"group-{group_id}",
                        name=f"Group {group_id + 1}",
                        steps=current_sequential_chain,
                        execution_type=ExecutionType.SEQUENTIAL,
                        stop_on_failure=True
                    )
                )
                group_id += 1
                current_sequential_chain = []
        
        while current_nodes:
            parallel_steps: List[Step] = []
            next_nodes: List[str] = []
            
            for node_id in list(current_nodes):
                if node_id in visited:
                    continue
                
                # Skip non-step nodes (e.g., end)
                if node_id not in steps:
                    visited.add(node_id)
                    for edge in react_flow.get_outgoing_edges(node_id):
                        if edge.target not in visited:
                            current_nodes.append(edge.target)
                    continue
                
                step = steps[node_id]
                incoming_edges = react_flow.get_incoming_edges(node_id)
                dependencies_met = all(
                    edge.source in visited or edge.source == start_node.id
                    for edge in incoming_edges
                )
                if not dependencies_met:
                    continue
                
                parallel_steps.append(step)
                visited.add(node_id)
                for edge in react_flow.get_outgoing_edges(node_id):
                    if edge.target not in visited:
                        next_nodes.append(edge.target)
            
            # If more than one step is ready, that's a parallel group
            if len(parallel_steps) > 1:
                # Flush any accumulated sequential steps first
                flush_sequential_chain()
                groups.append(
                    StepGroup(
                        id=f"group-{group_id}",
                        name=f"Group {group_id + 1}",
                        steps=parallel_steps,
                        execution_type=ExecutionType.PARALLEL,
                        stop_on_failure=True
                    )
                )
                group_id += 1
                current_nodes = list(set(next_nodes))
                continue
            
            # If exactly one step is ready, accumulate into current sequential chain
            if len(parallel_steps) == 1:
                current_sequential_chain.append(parallel_steps[0])
                # If there is exactly one next node, continue chaining; otherwise flush and branch
                unique_next = list(set(next_nodes))
                if len(unique_next) == 1:
                    current_nodes = unique_next
                    continue
                else:
                    # End of chain or branch/finish
                    flush_sequential_chain()
                    current_nodes = unique_next
                    continue
            
            # No executable steps
            break
        
        # Flush any remaining chain
        flush_sequential_chain()
        
        return groups
    
    def _extract_triggers(self, react_flow: ReactFlowWorkflow) -> List[Dict[str, Any]]:
        """
        Extract triggers from start node.
        
        Args:
            react_flow: React Flow workflow
            
        Returns:
            List of trigger configurations
        """
        triggers = []
        
        # Find start node
        start_node = next(
            (n for n in react_flow.nodes if n.type == NodeType.START),
            None
        )
        
        if not start_node:
            return triggers
        
        # Extract trigger information from start node data
        data = start_node.data
        metadata = data.get('metadata', {})
        
        # Check for trigger_event in metadata.input
        input_data = metadata.get('input', {})
        trigger_event = input_data.get('trigger_event')
        
        if trigger_event:
            triggers.append({
                'type': 'event',
                'event': trigger_event,
                'description': data.get('label', 'Workflow trigger')
            })
        
        return triggers
    
    def _build_metadata(self, react_flow: ReactFlowWorkflow) -> Dict[str, Any]:
        """
        Build workflow metadata from React Flow.
        
        Args:
            react_flow: React Flow workflow
            
        Returns:
            Metadata dictionary
        """
        return {
            'node_count': len(react_flow.nodes),
            'edge_count': len(react_flow.edges),
            'step_count': len([n for n in react_flow.nodes if n.type not in [NodeType.START, NodeType.END]]),
            'has_parallel_execution': any(
                len(react_flow.get_outgoing_edges(n.id)) > 1
                for n in react_flow.nodes
            ),
            'has_conditional_logic': any(
                n.type == NodeType.DECISION
                for n in react_flow.nodes
            ),
            'viewport': react_flow.viewport
        }


class TransformationResult:
    """
    Result of transformation operation.
    
    Type-safe result containing the transformed workflow or errors.
    """
    
    def __init__(
        self,
        success: bool,
        workflow: Optional[WorkflowDefinition] = None,
        errors: Optional[List[str]] = None
    ):
        self.success = success
        self.workflow = workflow
        self.errors = errors or []
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses"""
        return {
            "success": self.success,
            "errors": self.errors,
            "workflow": self.workflow.to_dict() if self.workflow else None
        }

