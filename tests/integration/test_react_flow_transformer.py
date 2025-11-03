"""
Tests for React Flow Transformer

Tests the transformation of React Flow JSON into executable workflow definitions.
"""

import json
from pathlib import Path
from typing import Dict, Any, Optional
from uuid import UUID

from flow.builder.transformer.orchestrator import TransformationOrchestrator
from flow.core.models import ExecutionType, StepType, WorkflowDefinition


# Helper function to match old API
def transform_react_flow(
    json_data: Dict[str, Any],
    workflow_name: Optional[str] = None,
    workflow_id: Optional[UUID] = None
) -> WorkflowDefinition:
    """Transform React Flow JSON to workflow definition (backward compatibility)."""
    # Extract workflow name and description from wrapper if present
    if "react_flow" in json_data:
        workflow_name = workflow_name or json_data.get("name")
        # Unwrap the react_flow structure
        react_flow_data = json_data["react_flow"]
    else:
        react_flow_data = json_data

    orchestrator = TransformationOrchestrator()
    result = orchestrator.transform(react_flow_data, workflow_id=workflow_id, workflow_name=workflow_name)

    if not result.success:
        error_messages = [str(error) for error in result.errors]
        raise ValueError(f"React Flow transformation failed: {'; '.join(error_messages)}")

    return result.workflow


# Test data directory
TEST_DATA_DIR = Path(__file__).parent / "test_data"


class TestReactFlowTransformerSimple:
    """Test transformer with simple sequential workflow."""
    
    def test_transform_simple_workflow(self):
        """Test transforming simple 3-step sequential workflow."""
        # Load mock data
        with open(TEST_DATA_DIR / "mock_react_flow_simple.json") as f:
            data = json.load(f)
        
        # Transform
        workflow_def = transform_react_flow(data)
        
        # Validate workflow definition
        assert workflow_def.name == "Simple Approval Workflow"
        assert workflow_def.description == "Basic 3-step approval workflow for POC"
        assert workflow_def.version == "1.0.0"
        
        # Check metadata
        assert workflow_def.metadata["source"] == "react_flow"
        assert workflow_def.metadata["node_count"] == 3
        assert workflow_def.metadata["edge_count"] == 2
    
    def test_step_groups_sequential(self):
        """Test that simple workflow creates sequential step groups."""
        with open(TEST_DATA_DIR / "mock_react_flow_simple.json") as f:
            data = json.load(f)
        
        workflow_def = transform_react_flow(data)
        
        # Should have 3 step groups (one per level)
        assert len(workflow_def.step_groups) == 3
        
        # All should be sequential (1 step per group)
        for group in workflow_def.step_groups:
            assert group.execution_type == ExecutionType.SEQUENTIAL
            assert len(group.steps) == 1
    
    def test_step_order(self):
        """Test that steps are in correct execution order."""
        with open(TEST_DATA_DIR / "mock_react_flow_simple.json") as f:
            data = json.load(f)
        
        workflow_def = transform_react_flow(data)
        
        # Get all steps in order
        all_steps = []
        for group in workflow_def.step_groups:
            all_steps.extend(group.steps)
        
        # Should be: node-1 (validation) → node-2 (approval) → node-3 (notification)
        assert len(all_steps) == 3
        assert all_steps[0].id == "node-1"
        assert all_steps[1].id == "node-2"
        assert all_steps[2].id == "node-3"
    
    def test_step_types(self):
        """Test that step types are correctly mapped."""
        with open(TEST_DATA_DIR / "mock_react_flow_simple.json") as f:
            data = json.load(f)
        
        workflow_def = transform_react_flow(data)
        
        all_steps = []
        for group in workflow_def.step_groups:
            all_steps.extend(group.steps)
        
        # Validation step
        assert all_steps[0].type == StepType.VALIDATION
        assert all_steps[0].agent_type == "validation_agent"
        
        # Approval step
        assert all_steps[1].type == StepType.APPROVAL
        assert all_steps[1].agent_type == "approval_agent"
        
        # Notification step
        assert all_steps[2].type == StepType.NOTIFICATION
        assert all_steps[2].agent_type == "notification_agent"
    
    def test_step_inputs(self):
        """Test that step inputs are correctly transferred."""
        with open(TEST_DATA_DIR / "mock_react_flow_simple.json") as f:
            data = json.load(f)
        
        workflow_def = transform_react_flow(data)
        
        all_steps = []
        for group in workflow_def.step_groups:
            all_steps.extend(group.steps)
        
        # Validation step should have required_fields input
        validation_step = all_steps[0]
        assert "required_fields" in validation_step.inputs
        assert validation_step.inputs["required_fields"] == ["title", "amount", "department"]
        
        # Approval step should have role and timeout
        approval_step = all_steps[1]
        assert approval_step.inputs["role"] == "manager"
        assert approval_step.inputs["timeout_hours"] == 48
        
        # Notification step should have recipient (with variable binding)
        notification_step = all_steps[2]
        assert "{{workflow.submitter_email}}" in notification_step.inputs["recipient"]


class TestReactFlowTransformerParallel:
    """Test transformer with parallel workflow."""
    
    def test_transform_parallel_workflow(self):
        """Test transforming workflow with parallel branches."""
        with open(TEST_DATA_DIR / "mock_react_flow_parallel.json") as f:
            data = json.load(f)
        
        workflow_def = transform_react_flow(data)
        
        # Should have workflow definition
        assert workflow_def.name == "Parallel Approval Workflow"
        assert workflow_def.metadata["node_count"] == 4
        assert workflow_def.metadata["edge_count"] == 4
    
    def test_parallel_detection(self):
        """Test that parallel execution is correctly detected."""
        with open(TEST_DATA_DIR / "mock_react_flow_parallel.json") as f:
            data = json.load(f)
        
        workflow_def = transform_react_flow(data)
        
        # Should have 3 levels:
        # Level 0: node-1 (validation) - sequential
        # Level 1: node-2, node-3 (parallel approvals) - parallel
        # Level 2: node-4 (notification) - sequential
        assert len(workflow_def.step_groups) == 3
        
        # Level 0: Single validation step
        assert workflow_def.step_groups[0].execution_type == ExecutionType.SEQUENTIAL
        assert len(workflow_def.step_groups[0].steps) == 1
        
        # Level 1: Two parallel approval steps
        assert workflow_def.step_groups[1].execution_type == ExecutionType.PARALLEL
        assert len(workflow_def.step_groups[1].steps) == 2
        
        # Level 2: Single notification step
        assert workflow_def.step_groups[2].execution_type == ExecutionType.SEQUENTIAL
        assert len(workflow_def.step_groups[2].steps) == 1
    
    def test_parallel_step_ids(self):
        """Test that parallel steps have correct IDs."""
        with open(TEST_DATA_DIR / "mock_react_flow_parallel.json") as f:
            data = json.load(f)
        
        workflow_def = transform_react_flow(data)
        
        # Get parallel group (level 1)
        parallel_group = workflow_def.step_groups[1]
        step_ids = [step.id for step in parallel_group.steps]
        
        # Should have both approval nodes
        assert "node-2" in step_ids
        assert "node-3" in step_ids


class TestReactFlowTransformerValidation:
    """Test transformer validation logic."""
    
    def test_detect_circular_dependency(self):
        """Test that circular dependencies are detected."""
        # Create workflow with circular dependency
        data = {
            "name": "Circular Workflow",
            "react_flow": {
                "nodes": [
                    {
                        "id": "node-1",
                        "type": "validation",
                        "position": {"x": 0, "y": 0},
                        "data": {"label": "Step 1", "agent_type": "validation_agent", "config": {}}
                    },
                    {
                        "id": "node-2",
                        "type": "approval",
                        "position": {"x": 0, "y": 100},
                        "data": {"label": "Step 2", "agent_type": "approval_agent", "config": {}}
                    }
                ],
                "edges": [
                    {"id": "e1-2", "source": "node-1", "target": "node-2"},
                    {"id": "e2-1", "source": "node-2", "target": "node-1"}  # Circular!
                ]
            }
        }
        
        # Should raise ValueError
        try:
            transform_react_flow(data)
            assert False, "Should have raised ValueError for circular dependency"
        except ValueError as e:
            assert "circular" in str(e).lower()
    
    def test_empty_workflow(self):
        """Test handling of empty workflow."""
        data = {
            "name": "Empty Workflow",
            "react_flow": {
                "nodes": [],
                "edges": []
            }
        }
        
        workflow_def = transform_react_flow(data)
        
        # Should create empty workflow
        assert len(workflow_def.step_groups) == 0
    
    def test_single_node_workflow(self):
        """Test workflow with single node."""
        data = {
            "name": "Single Node",
            "react_flow": {
                "nodes": [
                    {
                        "id": "node-1",
                        "type": "notification",
                        "position": {"x": 0, "y": 0},
                        "data": {"label": "Notify", "agent_type": "notification_agent", "config": {}}
                    }
                ],
                "edges": []
            }
        }
        
        workflow_def = transform_react_flow(data)
        
        # Should have 1 step group with 1 step
        assert len(workflow_def.step_groups) == 1
        assert len(workflow_def.step_groups[0].steps) == 1
        assert workflow_def.step_groups[0].steps[0].id == "node-1"


class TestReactFlowTransformerInternals:
    """Test transformer internals using orchestrator."""

    def test_transformation_result(self):
        """Test that transformation returns proper result object."""
        with open(TEST_DATA_DIR / "mock_react_flow_parallel.json") as f:
            data = json.load(f)

        orchestrator = TransformationOrchestrator()
        result = orchestrator.transform(data)

        # Check result properties
        assert result.success is True
        assert result.workflow is not None
        assert result.step_count == 4
        assert result.group_count == 3
        assert result.duration_ms >= 0

    def test_transformation_summary(self):
        """Test transformation summary generation."""
        with open(TEST_DATA_DIR / "mock_react_flow_parallel.json") as f:
            data = json.load(f)

        orchestrator = TransformationOrchestrator()
        summary = orchestrator.transform_and_summarize(data)

        assert summary["success"] is True
        assert summary["step_count"] == 4
        assert summary["group_count"] == 3
        assert "summary" in summary

    def test_validation_in_pipeline(self):
        """Test that validation is performed in transformation pipeline."""
        # Create invalid workflow (circular dependency)
        data = {
            "name": "Test Workflow",
            "react_flow": {
                "nodes": [
                    {"id": "node-1", "type": "validation", "position": {"x": 0, "y": 0},
                     "data": {"label": "Step 1", "agent_type": "validation_agent", "config": {}}},
                    {"id": "node-2", "type": "approval", "position": {"x": 0, "y": 100},
                     "data": {"label": "Step 2", "agent_type": "approval_agent", "config": {}}}
                ],
                "edges": [
                    {"id": "e1-2", "source": "node-1", "target": "node-2"},
                    {"id": "e2-1", "source": "node-2", "target": "node-1"}
                ]
            }
        }

        orchestrator = TransformationOrchestrator()
        result = orchestrator.transform(data)

        # Should fail validation
        assert result.success is False
        assert len(result.errors) > 0


if __name__ == "__main__":
    import sys
    sys.exit(0)

