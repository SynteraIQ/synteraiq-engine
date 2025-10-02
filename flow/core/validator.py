"""
Workflow definition validator with rich error reporting.

Provides comprehensive validation and normalization of workflow schema JSON
to dataclass instances with detailed error reporting including field paths.
"""

from typing import Dict, Any, List, Optional, Set, Union, Tuple
from dataclasses import dataclass, field
from collections import defaultdict
import re

from flow.core.models import (
    WorkflowDefinition,
    StepGroup,
    Step,
    StepRule,
    RuleCondition,
    ExecutionType,
    StepType,
    RuleOperator,
    RuleAction
)
from flow.core.registry import get_registry


class ValidationError(Exception):
    """
    Validation error with detailed field path information.
    
    Attributes:
        errors: List of error messages with field paths
        warnings: List of warning messages (non-fatal)
    """
    
    def __init__(self, errors: List[str], warnings: Optional[List[str]] = None):
        self.errors = errors
        self.warnings = warnings or []
        super().__init__(self._format_message())
    
    def _format_message(self) -> str:
        """Format error message with field paths."""
        lines = ["Workflow validation failed:"]
        
        if self.errors:
            lines.append("\nErrors:")
            for error in self.errors:
                lines.append(f"  • {error}")
        
        if self.warnings:
            lines.append("\nWarnings:")
            for warning in self.warnings:
                lines.append(f"  • {warning}")
        
        return "\n".join(lines)


@dataclass
class ValidationContext:
    """Context for validation with error collection."""
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    field_path: List[str] = field(default_factory=list)
    registered_agents: Set[str] = field(default_factory=set)
    step_ids: Set[str] = field(default_factory=set)
    group_ids: Set[str] = field(default_factory=set)
    
    def push_path(self, segment: str):
        """Push a new segment to the field path."""
        self.field_path.append(segment)
    
    def pop_path(self):
        """Pop the last segment from the field path."""
        if self.field_path:
            self.field_path.pop()
    
    def add_error(self, message: str):
        """Add an error with the current field path."""
        path = ".".join(self.field_path) if self.field_path else "root"
        self.errors.append(f"[{path}] {message}")
    
    def add_warning(self, message: str):
        """Add a warning with the current field path."""
        path = ".".join(self.field_path) if self.field_path else "root"
        self.warnings.append(f"[{path}] {message}")


class WorkflowValidator:
    """Validator for workflow definitions with rich error reporting."""
    
    # Valid execution types
    VALID_EXECUTION_TYPES = {"parallel", "sequential"}
    
    # Valid rule operators
    VALID_OPERATORS = {
        "equals", "not_equals", "greater_than", "less_than",
        "greater_than_or_equal", "less_than_or_equal",
        "contains", "not_contains", "in", "not_in",
        "is_null", "is_not_null"
    }
    
    # Required fields for DoP rules
    DOP_REQUIRED_FIELDS = {"threshold", "level", "approver_role"}
    
    # Valid step types
    VALID_STEP_TYPES = {
        "approval", "validation", "notification", "computation",
        "decision", "data_fetch", "integration", "human_task", "ai_task"
    }
    
    def __init__(self):
        """Initialize validator with agent registry."""
        self.registry = get_registry()
    
    def validate_and_normalize(self, schema_json: Dict[str, Any]) -> WorkflowDefinition:
        """
        Validate and normalize workflow schema to dataclass.
        
        Args:
            schema_json: Raw workflow schema dictionary
            
        Returns:
            WorkflowDefinition dataclass instance
            
        Raises:
            ValidationError: If validation fails with detailed errors
        """
        context = ValidationContext()
        
        # Get registered agents
        context.registered_agents = set(self.registry.list_agents())
        
        # Normalize the schema first
        normalized_schema = self._normalize_schema(schema_json, context)
        
        # Validate required fields
        self._validate_required_fields(normalized_schema, context)
        
        # Validate and convert to dataclass
        workflow = self._validate_workflow(normalized_schema, context)
        
        # Check for errors
        if context.errors:
            raise ValidationError(context.errors, context.warnings)
        
        return workflow
    
    def _normalize_schema(self, schema: Dict[str, Any], context: ValidationContext) -> Dict[str, Any]:
        """Normalize the schema with sorted IDs and consistent structure."""
        normalized = schema.copy()
        
        # Ensure required top-level fields
        normalized.setdefault("name", "")
        normalized.setdefault("description", "")
        normalized.setdefault("version", "1.0.0")
        normalized.setdefault("steps", [])
        normalized.setdefault("step_groups", [])
        normalized.setdefault("triggers", [])
        normalized.setdefault("inputs_schema", {})
        normalized.setdefault("outputs_schema", {})
        normalized.setdefault("metadata", {})
        normalized.setdefault("tags", [])
        
        # Sort step IDs within groups
        for i, group in enumerate(normalized.get("step_groups", [])):
            context.push_path(f"step_groups[{i}]")
            
            if "steps" in group and isinstance(group["steps"], list):
                # Sort steps by ID
                group["steps"] = sorted(
                    group["steps"],
                    key=lambda s: s.get("id", "")
                )
            
            context.pop_path()
        
        # Sort direct steps by ID
        if normalized.get("steps"):
            normalized["steps"] = sorted(
                normalized["steps"],
                key=lambda s: s.get("id", "")
            )
        
        # Sort tags
        if normalized.get("tags"):
            normalized["tags"] = sorted(set(normalized["tags"]))
        
        return normalized
    
    def _validate_required_fields(self, schema: Dict[str, Any], context: ValidationContext):
        """Validate required top-level fields."""
        if not schema.get("name"):
            context.add_error("Workflow name is required")
        
        if not schema.get("description"):
            context.add_warning("Workflow description is recommended")
        
        # Validate version format
        version = schema.get("version", "")
        if version and not re.match(r'^\d+\.\d+\.\d+(-[a-zA-Z0-9]+)?$', version):
            context.push_path("version")
            context.add_error(f"Invalid version format '{version}'. Expected semantic version (e.g., 1.0.0)")
            context.pop_path()
        
        # Check for at least one step or group
        if not schema.get("steps") and not schema.get("step_groups"):
            context.add_error("Workflow must have at least one step or step group")
    
    def _validate_workflow(self, schema: Dict[str, Any], context: ValidationContext) -> WorkflowDefinition:
        """Validate and convert to WorkflowDefinition dataclass."""
        # Validate direct steps
        steps = []
        for i, step_data in enumerate(schema.get("steps", [])):
            context.push_path(f"steps[{i}]")
            step = self._validate_step(step_data, context)
            if step:
                steps.append(step)
            context.pop_path()
        
        # Validate step groups
        step_groups = []
        for i, group_data in enumerate(schema.get("step_groups", [])):
            context.push_path(f"step_groups[{i}]")
            group = self._validate_step_group(group_data, context)
            if group:
                step_groups.append(group)
            context.pop_path()
        
        # Check for duplicate IDs across all steps
        self._check_duplicate_ids(context)
        
        # Create WorkflowDefinition
        try:
            workflow = WorkflowDefinition(
                name=schema["name"],
                description=schema.get("description", ""),
                version=schema.get("version", "1.0.0"),
                steps=steps,
                step_groups=step_groups,
                triggers=schema.get("triggers", []),
                inputs_schema=schema.get("inputs_schema", {}),
                outputs_schema=schema.get("outputs_schema", {}),
                metadata=schema.get("metadata", {}),
                tags=schema.get("tags", [])
            )
            
            # Run dataclass validation
            validation_errors = workflow.validate()
            for error in validation_errors:
                context.add_error(error)
            
            return workflow
            
        except Exception as e:
            context.add_error(f"Failed to create workflow definition: {str(e)}")
            return None
    
    def _validate_step_group(self, group_data: Dict[str, Any], context: ValidationContext) -> Optional[StepGroup]:
        """Validate a step group."""
        # Validate required fields
        if not group_data.get("id"):
            context.add_error("Step group ID is required")
            return None
        
        if not group_data.get("name"):
            context.add_error("Step group name is required")
        
        group_id = group_data["id"]
        
        # Check for duplicate group ID
        if group_id in context.group_ids:
            context.add_error(f"Duplicate step group ID '{group_id}'")
        context.group_ids.add(group_id)
        
        # Validate execution type
        execution_type = group_data.get("execution_type", "sequential")
        if execution_type not in self.VALID_EXECUTION_TYPES:
            context.push_path("execution_type")
            context.add_error(
                f"Invalid execution type '{execution_type}'. "
                f"Must be one of: {', '.join(self.VALID_EXECUTION_TYPES)}"
            )
            context.pop_path()
        
        # Validate max_parallel for parallel execution
        if execution_type == "parallel":
            max_parallel = group_data.get("max_parallel")
            if max_parallel is not None and (not isinstance(max_parallel, int) or max_parallel < 1):
                context.push_path("max_parallel")
                context.add_error("max_parallel must be a positive integer for parallel execution")
                context.pop_path()
        
        # Validate steps in group
        steps = []
        for i, step_data in enumerate(group_data.get("steps", [])):
            context.push_path(f"steps[{i}]")
            step = self._validate_step(step_data, context)
            if step:
                steps.append(step)
            context.pop_path()
        
        if not steps:
            context.add_warning(f"Step group '{group_id}' has no valid steps")
        
        try:
            return StepGroup(
                id=group_id,
                name=group_data.get("name", group_id),
                description=group_data.get("description"),
                execution_type=ExecutionType(execution_type),
                steps=steps,
                stop_on_failure=group_data.get("stop_on_failure", True),
                max_parallel=group_data.get("max_parallel"),
                metadata=group_data.get("metadata", {})
            )
        except Exception as e:
            context.add_error(f"Failed to create step group: {str(e)}")
            return None
    
    def _validate_step(self, step_data: Dict[str, Any], context: ValidationContext) -> Optional[Step]:
        """Validate a single step."""
        # Validate required fields
        if not step_data.get("id"):
            context.add_error("Step ID is required")
            return None
        
        if not step_data.get("name"):
            context.add_error("Step name is required")
        
        step_id = step_data["id"]
        
        # Check for duplicate step ID
        if step_id in context.step_ids:
            context.add_error(f"Duplicate step ID '{step_id}'")
        context.step_ids.add(step_id)
        
        # Validate step type
        step_type = step_data.get("type", "ai_task")
        if step_type not in self.VALID_STEP_TYPES:
            context.push_path("type")
            context.add_error(
                f"Invalid step type '{step_type}'. "
                f"Must be one of: {', '.join(self.VALID_STEP_TYPES)}"
            )
            context.pop_path()
        
        # Validate agent type
        agent_type = step_data.get("agent_type", step_data.get("uses", ""))
        if not agent_type:
            context.add_error("Step agent_type is required")
        elif agent_type not in context.registered_agents:
            context.push_path("agent_type")
            context.add_warning(
                f"Agent type '{agent_type}' is not registered. "
                f"Available agents: {', '.join(sorted(context.registered_agents))}"
            )
            context.pop_path()
        
        # Validate timeout
        timeout = step_data.get("timeout_seconds")
        if timeout is not None and (not isinstance(timeout, (int, float)) or timeout <= 0):
            context.push_path("timeout_seconds")
            context.add_error("timeout_seconds must be a positive number")
            context.pop_path()
        
        # Validate retries
        retries = step_data.get("retries", 0)
        if not isinstance(retries, int) or retries < 0:
            context.push_path("retries")
            context.add_error("retries must be a non-negative integer")
            context.pop_path()
        
        # Validate rules
        rules = []
        for i, rule_data in enumerate(step_data.get("rules", [])):
            context.push_path(f"rules[{i}]")
            rule = self._validate_rule(rule_data, context)
            if rule:
                rules.append(rule)
            context.pop_path()
        
        try:
            return Step(
                id=step_id,
                name=step_data.get("name", step_id),
                type=StepType(step_type),
                agent_type=agent_type,
                inputs=step_data.get("inputs", {}),
                outputs_schema=step_data.get("outputs_schema", {}),
                timeout_seconds=timeout,
                retries=retries,
                retry_delay_seconds=step_data.get("retry_delay_seconds", 60),
                rules=rules,
                metadata=step_data.get("metadata", {})
            )
        except Exception as e:
            context.add_error(f"Failed to create step: {str(e)}")
            return None
    
    def _validate_rule(self, rule_data: Dict[str, Any], context: ValidationContext) -> Optional[StepRule]:
        """Validate a step rule."""
        # Validate rule type
        rule_type = rule_data.get("type", "conditional")
        
        # Validate conditions
        conditions = []
        for i, condition_data in enumerate(rule_data.get("conditions", [])):
            context.push_path(f"conditions[{i}]")
            condition = self._validate_condition(condition_data, context)
            if condition:
                conditions.append(condition)
            context.pop_path()
        
        # Validate action
        action = rule_data.get("action", "execute")
        if action not in ["execute", "skip", "pause", "fail"]:
            context.push_path("action")
            context.add_error(f"Invalid rule action '{action}'")
            context.pop_path()
        
        # Validate DoP rules - store metadata separately
        metadata = rule_data.get("metadata", {})
        if rule_type == "dop" or "dop" in metadata.get("type", ""):
            self._validate_dop_rule(rule_data, context)
        
        try:
            # StepRule requires 'name' field, use description or generate one
            rule_name = rule_data.get("name") or rule_data.get("description", f"rule_{action}")
            
            return StepRule(
                name=rule_name,
                conditions=conditions,
                action=RuleAction(action),
                description=rule_data.get("description"),
                reason=rule_data.get("reason")
                # Note: metadata is not stored in StepRule, but validated above
            )
        except Exception as e:
            context.add_error(f"Failed to create rule: {str(e)}")
            return None
    
    def _validate_condition(self, condition_data: Dict[str, Any], context: ValidationContext) -> Optional[RuleCondition]:
        """Validate a rule condition."""
        # Validate required fields
        if not condition_data.get("field"):
            context.add_error("Condition field is required")
            return None
        
        # Validate operator
        operator = condition_data.get("operator", "equals")
        if operator not in self.VALID_OPERATORS:
            context.push_path("operator")
            context.add_error(
                f"Invalid operator '{operator}'. "
                f"Must be one of: {', '.join(self.VALID_OPERATORS)}"
            )
            context.pop_path()
        
        # Validate value for non-null operators
        if operator not in ["is_null", "is_not_null"] and "value" not in condition_data:
            context.add_error(f"Condition value is required for operator '{operator}'")
        
        try:
            return RuleCondition(
                field=condition_data["field"],
                operator=RuleOperator(operator),
                value=condition_data.get("value")
            )
        except Exception as e:
            context.add_error(f"Failed to create condition: {str(e)}")
            return None
    
    def _validate_dop_rule(self, rule_data: Dict[str, Any], context: ValidationContext):
        """Validate Delegation of Power (DoP) rule fields."""
        metadata = rule_data.get("metadata", {})
        
        # Check for required DoP fields
        for field in self.DOP_REQUIRED_FIELDS:
            if field not in metadata:
                context.push_path(f"metadata.{field}")
                context.add_error(f"DoP rule requires field '{field}'")
                context.pop_path()
        
        # Validate threshold
        threshold = metadata.get("threshold")
        if threshold is not None and not isinstance(threshold, (int, float)):
            context.push_path("metadata.threshold")
            context.add_error("DoP threshold must be a number")
            context.pop_path()
        
        # Validate level
        level = metadata.get("level")
        if level and not re.match(r'^L[1-5]$|^Board$|^CFO$|^C-Suite$', str(level)):
            context.push_path("metadata.level")
            context.add_error(f"Invalid DoP level '{level}'. Expected L1-L5, Board, CFO, or C-Suite")
            context.pop_path()
        
        # Validate department if present
        if "department" in metadata:
            department = metadata["department"]
            if not isinstance(department, str) or not department:
                context.push_path("metadata.department")
                context.add_error("Department must be a non-empty string")
                context.pop_path()
        
        # Validate category if present
        if "category" in metadata:
            category = metadata["category"]
            if not isinstance(category, str) or not category:
                context.push_path("metadata.category")
                context.add_error("Category must be a non-empty string")
                context.pop_path()
    
    def _check_duplicate_ids(self, context: ValidationContext):
        """Check for any remaining duplicate ID issues."""
        # This is called after all steps have been validated
        # Additional cross-checks can be added here
        pass


# Convenience function
def validate_and_normalize(schema_json: Dict[str, Any]) -> WorkflowDefinition:
    """
    Validate and normalize workflow schema to dataclass.
    
    Args:
        schema_json: Raw workflow schema dictionary
        
    Returns:
        WorkflowDefinition dataclass instance
        
    Raises:
        ValidationError: If validation fails with detailed errors
    """
    validator = WorkflowValidator()
    return validator.validate_and_normalize(schema_json)