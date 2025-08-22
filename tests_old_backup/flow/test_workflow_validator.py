"""
Unit tests for workflow definition validator.

Tests comprehensive validation and normalization with rich error reporting.
"""

import pytest
from typing import Dict, Any

from flow.core.validator import (
    WorkflowValidator,
    ValidationError,
    validate_and_normalize
)
from flow.core.models import (
    WorkflowDefinition,
    ExecutionType,
    StepType
)
from flow.core.registry import get_registry


@pytest.fixture
def sample_valid_schema() -> Dict[str, Any]:
    """Create a valid workflow schema for testing."""
    return {
        "name": "CapEx Approval Workflow",
        "description": "Multi-level approval workflow for capital expenditures",
        "version": "1.0.0",
        "steps": [
            {
                "id": "validate",
                "name": "Validate Proposal",
                "type": "validation",
                "agent_type": "validation",
                "inputs": {"required_fields": ["amount", "department"]},
                "timeout_seconds": 300
            }
        ],
        "step_groups": [
            {
                "id": "approval_group",
                "name": "Approval Chain",
                "execution_type": "sequential",
                "steps": [
                    {
                        "id": "manager_approval",
                        "name": "Manager Approval",
                        "type": "approval",
                        "agent_type": "approval",
                        "inputs": {"level": "L1"},
                        "rules": [
                            {
                                "conditions": [
                                    {
                                        "field": "amount",
                                        "operator": "less_than",
                                        "value": 10000
                                    }
                                ],
                                "action": "skip",
                                "description": "Skip if amount < 10000"
                            }
                        ]
                    },
                    {
                        "id": "director_approval",
                        "name": "Director Approval",
                        "type": "approval",
                        "agent_type": "approval",
                        "inputs": {"level": "L2"}
                    }
                ]
            }
        ],
        "metadata": {
            "category": "finance",
            "compliance": ["SOX", "ISO27001"]
        },
        "tags": ["capex", "approval", "finance"]
    }


@pytest.fixture
def validator():
    """Create a validator instance."""
    return WorkflowValidator()


@pytest.fixture(autouse=True)
def register_test_agents():
    """Register test agents for validation."""
    registry = get_registry()
    
    # Register common agent types
    class ValidationAgent:
        async def execute(self, inputs):
            return {"valid": True}
    
    class ApprovalAgent:
        async def execute(self, inputs):
            return {"approved": True}
    
    registry.register("validation", ValidationAgent)
    registry.register("approval", ApprovalAgent)
    
    yield
    
    # Cleanup
    registry._agents.clear()


class TestWorkflowValidator:
    """Test suite for workflow validator."""
    
    def test_valid_workflow(self, validator, sample_valid_schema):
        """Test validation of a valid workflow."""
        workflow = validator.validate_and_normalize(sample_valid_schema)
        
        assert isinstance(workflow, WorkflowDefinition)
        assert workflow.name == "CapEx Approval Workflow"
        assert len(workflow.steps) == 1
        assert len(workflow.step_groups) == 1
        assert len(workflow.step_groups[0].steps) == 2
    
    def test_normalization_sorts_steps(self, validator):
        """Test that normalization sorts step IDs."""
        schema = {
            "name": "Test Workflow",
            "description": "Test",
            "steps": [
                {"id": "c_step", "name": "C", "type": "validation", "agent_type": "validation"},
                {"id": "a_step", "name": "A", "type": "validation", "agent_type": "validation"},
                {"id": "b_step", "name": "B", "type": "validation", "agent_type": "validation"}
            ]
        }
        
        workflow = validator.validate_and_normalize(schema)
        
        # Steps should be sorted by ID
        step_ids = [step.id for step in workflow.steps]
        assert step_ids == ["a_step", "b_step", "c_step"]
    
    def test_missing_required_fields(self, validator):
        """Test validation fails for missing required fields."""
        schema = {
            "description": "Missing name"
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        assert "Workflow name is required" in error.errors[0]
        assert "Workflow must have at least one step" in str(error.errors)
    
    def test_invalid_execution_type(self, validator):
        """Test validation fails for invalid execution type."""
        schema = {
            "name": "Test",
            "description": "Test",
            "step_groups": [
                {
                    "id": "group1",
                    "name": "Group 1",
                    "execution_type": "invalid_type",
                    "steps": []
                }
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        assert "Invalid execution type 'invalid_type'" in str(error.errors)
        assert "step_groups[0].execution_type" in str(error.errors)
    
    def test_unregistered_agent_warning(self, validator):
        """Test warning for unregistered agent type."""
        schema = {
            "name": "Test",
            "description": "Test",
            "steps": [
                {
                    "id": "step1",
                    "name": "Step 1",
                    "type": "validation",
                    "agent_type": "unregistered_agent"
                }
            ]
        }
        
        workflow = validator.validate_and_normalize(schema)
        
        # Should succeed but with warning
        assert workflow is not None
        assert len(workflow.steps) == 1
    
    def test_duplicate_step_ids(self, validator):
        """Test validation fails for duplicate step IDs."""
        schema = {
            "name": "Test",
            "description": "Test",
            "steps": [
                {"id": "step1", "name": "Step 1", "type": "validation", "agent_type": "validation"},
                {"id": "step1", "name": "Duplicate", "type": "validation", "agent_type": "validation"}
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        assert "Duplicate step ID 'step1'" in str(error.errors)
    
    def test_invalid_step_type(self, validator):
        """Test validation fails for invalid step type."""
        schema = {
            "name": "Test",
            "description": "Test",
            "steps": [
                {
                    "id": "step1",
                    "name": "Step 1",
                    "type": "invalid_type",
                    "agent_type": "validation"
                }
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        assert "Invalid step type 'invalid_type'" in str(error.errors)
    
    def test_invalid_rule_operator(self, validator):
        """Test validation fails for invalid rule operator."""
        schema = {
            "name": "Test",
            "description": "Test",
            "steps": [
                {
                    "id": "step1",
                    "name": "Step 1",
                    "type": "approval",
                    "agent_type": "approval",
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "invalid_op",
                                    "value": 1000
                                }
                            ],
                            "action": "skip"
                        }
                    ]
                }
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        assert "Invalid operator 'invalid_op'" in str(error.errors)
    
    def test_dop_rule_validation(self, validator):
        """Test validation of DoP (Delegation of Power) rules."""
        schema = {
            "name": "Test",
            "description": "Test",
            "steps": [
                {
                    "id": "step1",
                    "name": "Step 1",
                    "type": "approval",
                    "agent_type": "approval",
                    "rules": [
                        {
                            "conditions": [],
                            "action": "execute",
                            "metadata": {
                                "type": "dop",
                                "threshold": "invalid",  # Should be number
                                "level": "L6"  # Invalid level
                            }
                        }
                    ]
                }
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        errors_str = str(error.errors)
        assert "DoP rule requires field 'approver_role'" in errors_str
        assert "DoP threshold must be a number" in errors_str
        assert "Invalid DoP level 'L6'" in errors_str
    
    def test_valid_dop_rule(self, validator):
        """Test valid DoP rule passes validation."""
        schema = {
            "name": "Test",
            "description": "Test",
            "steps": [
                {
                    "id": "step1",
                    "name": "Step 1",
                    "type": "approval",
                    "agent_type": "approval",
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "greater_than",
                                    "value": 100000
                                }
                            ],
                            "action": "execute",
                            "metadata": {
                                "type": "dop",
                                "threshold": 100000,
                                "level": "L3",
                                "approver_role": "CFO",
                                "department": "Finance",
                                "category": "CapEx"
                            }
                        }
                    ]
                }
            ]
        }
        
        workflow = validator.validate_and_normalize(schema)
        
        assert workflow is not None
        assert len(workflow.steps) == 1
        assert len(workflow.steps[0].rules) == 1
        assert workflow.steps[0].rules[0].metadata["level"] == "L3"
    
    def test_parallel_execution_validation(self, validator):
        """Test validation of parallel execution settings."""
        schema = {
            "name": "Test",
            "description": "Test",
            "step_groups": [
                {
                    "id": "parallel_group",
                    "name": "Parallel Group",
                    "execution_type": "parallel",
                    "max_parallel": -1,  # Invalid
                    "steps": [
                        {"id": "p1", "name": "P1", "type": "validation", "agent_type": "validation"},
                        {"id": "p2", "name": "P2", "type": "validation", "agent_type": "validation"}
                    ]
                }
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        assert "max_parallel must be a positive integer" in str(error.errors)
    
    def test_invalid_version_format(self, validator):
        """Test validation of version format."""
        schema = {
            "name": "Test",
            "description": "Test",
            "version": "invalid-version",
            "steps": [
                {"id": "step1", "name": "Step 1", "type": "validation", "agent_type": "validation"}
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        assert "Invalid version format" in str(error.errors)
    
    def test_field_path_in_errors(self, validator):
        """Test that errors include proper field paths."""
        schema = {
            "name": "Test",
            "description": "Test",
            "step_groups": [
                {
                    "id": "group1",
                    "name": "Group 1",
                    "steps": [
                        {
                            "id": "step1",
                            "name": "Step 1",
                            "type": "approval",
                            "agent_type": "approval",
                            "rules": [
                                {
                                    "conditions": [
                                        {
                                            "field": "amount",
                                            "operator": "invalid"
                                        }
                                    ],
                                    "action": "execute"
                                }
                            ]
                        }
                    ]
                }
            ]
        }
        
        with pytest.raises(ValidationError) as exc_info:
            validator.validate_and_normalize(schema)
        
        error = exc_info.value
        # Check that field path is included
        assert "[step_groups[0].steps[0].rules[0].conditions[0].operator]" in str(error.errors)
    
    def test_tag_normalization(self, validator):
        """Test that tags are normalized (sorted and deduplicated)."""
        schema = {
            "name": "Test",
            "description": "Test",
            "steps": [
                {"id": "step1", "name": "Step 1", "type": "validation", "agent_type": "validation"}
            ],
            "tags": ["zoo", "apple", "banana", "apple"]  # Duplicates and unsorted
        }
        
        workflow = validator.validate_and_normalize(schema)
        
        assert workflow.tags == ["apple", "banana", "zoo"]  # Sorted and deduped


class TestConvenienceFunction:
    """Test the convenience function."""
    
    def test_validate_and_normalize_function(self, sample_valid_schema):
        """Test the top-level convenience function."""
        workflow = validate_and_normalize(sample_valid_schema)
        
        assert isinstance(workflow, WorkflowDefinition)
        assert workflow.name == "CapEx Approval Workflow"


class TestValidationErrorFormatting:
    """Test error message formatting."""
    
    def test_error_formatting(self):
        """Test that ValidationError formats messages properly."""
        errors = [
            "[root] Workflow name is required",
            "[steps[0].agent_type] Agent type 'unknown' is not registered"
        ]
        warnings = [
            "[metadata] Missing recommended field 'category'"
        ]
        
        error = ValidationError(errors, warnings)
        error_msg = str(error)
        
        assert "Workflow validation failed:" in error_msg
        assert "Errors:" in error_msg
        assert "Warnings:" in error_msg
        assert "Workflow name is required" in error_msg
        assert "Agent type 'unknown' is not registered" in error_msg
        assert "Missing recommended field 'category'" in error_msg


if __name__ == "__main__":
    pytest.main([__file__, "-v"])