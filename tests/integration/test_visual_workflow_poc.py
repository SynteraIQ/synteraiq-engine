"""
Visual Workflow POC Tests

Tests for the visual workflow builder POC implementation.
Tests React Flow JSON parsing and validation.
"""

import json
import pytest
from pathlib import Path


# Test data directory
TEST_DATA_DIR = Path(__file__).parent / "test_data"


class TestMockDataStructure:
    """Test that mock React Flow data has correct structure."""
    
    def test_load_simple_workflow(self):
        """Test loading simple sequential workflow."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_simple.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        # Validate top-level structure
        assert "name" in data
        assert "description" in data
        assert "react_flow" in data
        
        # Validate React Flow structure
        react_flow = data["react_flow"]
        assert "nodes" in react_flow
        assert "edges" in react_flow
        assert "viewport" in react_flow
        
        # Validate nodes
        nodes = react_flow["nodes"]
        assert len(nodes) == 3
        
        for node in nodes:
            assert "id" in node
            assert "type" in node
            assert "position" in node
            assert "data" in node
            
            # Validate node data
            node_data = node["data"]
            assert "label" in node_data
            assert "agent_type" in node_data
            assert "config" in node_data
        
        # Validate edges
        edges = react_flow["edges"]
        assert len(edges) == 2
        
        for edge in edges:
            assert "id" in edge
            assert "source" in edge
            assert "target" in edge
    
    def test_load_parallel_workflow(self):
        """Test loading workflow with parallel branches."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_parallel.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        react_flow = data["react_flow"]
        nodes = react_flow["nodes"]
        edges = react_flow["edges"]
        
        # Should have 4 nodes: 1 validation + 2 parallel approvals + 1 notification
        assert len(nodes) == 4
        
        # Should have 4 edges showing parallel structure
        # node-1 → node-2
        # node-1 → node-3 (parallel)
        # node-2 → node-4
        # node-3 → node-4
        assert len(edges) == 4
        
        # Find edges from node-1
        from_node_1 = [e for e in edges if e["source"] == "node-1"]
        assert len(from_node_1) == 2  # Parallel branches
    
    def test_node_types(self):
        """Test that all expected node types are present."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_simple.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        nodes = data["react_flow"]["nodes"]
        node_types = [node["type"] for node in nodes]
        
        assert "validation" in node_types
        assert "approval" in node_types
        assert "notification" in node_types
    
    def test_agent_type_mapping(self):
        """Test that nodes have correct agent_type mappings."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_simple.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        nodes = data["react_flow"]["nodes"]
        
        # Validation node
        validation_node = [n for n in nodes if n["type"] == "validation"][0]
        assert validation_node["data"]["agent_type"] == "validation_agent"
        
        # Approval node
        approval_node = [n for n in nodes if n["type"] == "approval"][0]
        assert approval_node["data"]["agent_type"] == "approval_agent"
        
        # Notification node
        notification_node = [n for n in nodes if n["type"] == "notification"][0]
        assert notification_node["data"]["agent_type"] == "notification_agent"
    
    def test_variable_binding_syntax(self):
        """Test that variable binding syntax is present."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_simple.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        # Find notification node
        nodes = data["react_flow"]["nodes"]
        notification_node = [n for n in nodes if n["type"] == "notification"][0]
        
        # Check for variable binding
        recipient = notification_node["data"]["config"]["recipient"]
        assert "{{" in recipient and "}}" in recipient
        assert "workflow.submitter_email" in recipient


class TestWorkflowTopology:
    """Test workflow graph structure and topology."""
    
    def test_sequential_topology(self):
        """Test that simple workflow has sequential topology."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_simple.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        edges = data["react_flow"]["edges"]
        
        # Build adjacency list
        graph = {}
        for edge in edges:
            source = edge["source"]
            target = edge["target"]
            if source not in graph:
                graph[source] = []
            graph[source].append(target)
        
        # Verify sequential chain: node-1 → node-2 → node-3
        assert "node-2" in graph["node-1"]
        assert "node-3" in graph["node-2"]
        
        # node-1 should have only one outgoing edge (sequential)
        assert len(graph["node-1"]) == 1
    
    def test_parallel_topology(self):
        """Test that parallel workflow has branching topology."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_parallel.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        edges = data["react_flow"]["edges"]
        
        # Build adjacency list
        graph = {}
        for edge in edges:
            source = edge["source"]
            target = edge["target"]
            if source not in graph:
                graph[source] = []
            graph[source].append(target)
        
        # node-1 should have TWO outgoing edges (parallel)
        assert len(graph["node-1"]) == 2
        assert "node-2" in graph["node-1"]
        assert "node-3" in graph["node-1"]
        
        # Both branches should converge to node-4
        assert "node-4" in graph["node-2"]
        assert "node-4" in graph["node-3"]
    
    def test_no_circular_dependencies(self):
        """Test that workflows have no circular dependencies."""
        mock_file = TEST_DATA_DIR / "mock_react_flow_simple.json"
        
        with open(mock_file, 'r') as f:
            data = json.load(f)
        
        edges = data["react_flow"]["edges"]
        nodes = data["react_flow"]["nodes"]
        node_ids = [n["id"] for n in nodes]
        
        # Build adjacency list
        graph = {node_id: [] for node_id in node_ids}
        for edge in edges:
            graph[edge["source"]].append(edge["target"])
        
        # Simple cycle detection using DFS
        def has_cycle(node, visited, rec_stack):
            visited.add(node)
            rec_stack.add(node)
            
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    if has_cycle(neighbor, visited, rec_stack):
                        return True
                elif neighbor in rec_stack:
                    return True
            
            rec_stack.remove(node)
            return False
        
        visited = set()
        rec_stack = set()
        
        for node_id in node_ids:
            if node_id not in visited:
                assert not has_cycle(node_id, visited, rec_stack), \
                    "Workflow contains circular dependency"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

