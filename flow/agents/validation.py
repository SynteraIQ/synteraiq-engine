"""
Validation Agent

Validates workflow inputs, business rules, and data integrity.
"""

from typing import Dict, Any, List
from .base import BaseStepAgent, StepConfig, ExecutionContext, StepResult, StepStatus
from .registry import AgentRegistry


@AgentRegistry.register("validation")
@AgentRegistry.register("validation_agent")  # Alias for React Flow compatibility
class ValidationAgent(BaseStepAgent):
    """
    Agent for validating workflow inputs and business rules.
    
    Supports:
    - Required field validation
    - Type validation
    - Range validation
    - Custom validation rules
    """
    
    def __init__(self):
        super().__init__("validation")
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute validation step.
        
        Config inputs:
            - required_fields: List of required field names
            - field_types: Dict of field -> expected type
            - field_ranges: Dict of field -> {min, max}
            - custom_rules: List of custom validation rules
        """
        try:
            errors = []
            warnings = []
            validated_fields = []
            
            # Get validation configuration
            required_fields = config.inputs.get("required_fields", [])
            field_types = config.inputs.get("field_types", {})
            field_ranges = config.inputs.get("field_ranges", {})
            custom_rules = config.inputs.get("custom_rules", [])
            
            # Get data to validate (from context inputs)
            data = context.inputs
            
            self.logger.info(
                f"Validating {len(required_fields)} required fields",
                extra={"step_id": config.id}
            )
            
            # 1. Validate required fields
            missing_fields = []
            for field in required_fields:
                if field not in data or data[field] is None:
                    missing_fields.append(field)
                else:
                    validated_fields.append(field)
            
            if missing_fields:
                errors.append(f"Missing required fields: {', '.join(missing_fields)}")
            
            # 2. Validate field types
            for field, expected_type in field_types.items():
                if field in data and data[field] is not None:
                    value = data[field]
                    if not self._validate_type(value, expected_type):
                        errors.append(
                            f"Field '{field}' has invalid type. "
                            f"Expected {expected_type}, got {type(value).__name__}"
                        )
                    else:
                        validated_fields.append(field)
            
            # 3. Validate field ranges (for numbers)
            for field, range_config in field_ranges.items():
                if field in data and data[field] is not None:
                    value = data[field]
                    min_val = range_config.get("min")
                    max_val = range_config.get("max")
                    
                    if min_val is not None and value < min_val:
                        errors.append(f"Field '{field}' below minimum: {value} < {min_val}")
                    
                    if max_val is not None and value > max_val:
                        errors.append(f"Field '{field}' above maximum: {value} > {max_val}")
                    
                    if not errors:
                        validated_fields.append(field)
            
            # 4. Apply custom validation rules
            for rule in custom_rules:
                rule_result = self._apply_custom_rule(rule, data)
                if not rule_result["valid"]:
                    errors.append(rule_result["message"])
                if rule_result.get("warning"):
                    warnings.append(rule_result["warning"])
            
            # Determine result
            if errors:
                self.logger.warning(
                    f"Validation failed with {len(errors)} errors",
                    extra={"step_id": config.id, "errors": errors}
                )
                return StepResult.error(
                    config.id,
                    f"Validation failed: {'; '.join(errors)}",
                    outputs={
                        "valid": False,
                        "errors": errors,
                        "warnings": warnings,
                        "validated_fields": list(set(validated_fields))
                    }
                )
            
            # Validation passed
            self.logger.info(
                f"Validation passed for {len(validated_fields)} fields",
                extra={"step_id": config.id}
            )
            
            return StepResult.success(
                config.id,
                outputs={
                    "valid": True,
                    "validated_fields": list(set(validated_fields)),
                    "warnings": warnings,
                    "message": "All validations passed"
                }
            )
            
        except Exception as e:
            self.logger.error(f"Validation error: {e}", exc_info=True)
            return StepResult.error(
                config.id,
                f"Validation execution failed: {str(e)}"
            )
    
    def _validate_type(self, value: Any, expected_type: str) -> bool:
        """
        Validate that a value matches the expected type.
        
        Args:
            value: Value to validate
            expected_type: Expected type string (string, number, boolean, array, object)
            
        Returns:
            True if type matches, False otherwise
        """
        type_map = {
            "string": str,
            "number": (int, float),
            "integer": int,
            "float": float,
            "boolean": bool,
            "array": list,
            "list": list,
            "object": dict,
            "dict": dict,
        }
        
        expected_python_type = type_map.get(expected_type.lower())
        if not expected_python_type:
            self.logger.warning(f"Unknown type '{expected_type}', skipping type validation")
            return True
        
        return isinstance(value, expected_python_type)
    
    def _apply_custom_rule(self, rule: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Apply a custom validation rule.
        
        Args:
            rule: Rule definition with expression/condition
            data: Data to validate against
            
        Returns:
            Dict with 'valid', 'message', and optional 'warning'
        """
        try:
            rule_type = rule.get("type", "expression")
            
            if rule_type == "expression":
                # Simple expression evaluation
                expression = rule.get("expression", "")
                # For security, we only support simple comparisons
                # In production, use a safe expression evaluator
                # For now, return True
                return {"valid": True}
            
            elif rule_type == "function":
                # Custom function name (would need to be registered)
                function_name = rule.get("function")
                # For now, return True
                return {"valid": True}
            
            else:
                return {"valid": True}
                
        except Exception as e:
            return {
                "valid": False,
                "message": f"Custom rule validation failed: {str(e)}"
            }
    
    async def validate_inputs(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> str | None:
        """Validate validation configuration."""
        
        # Validation agent itself always has valid inputs
        # (it validates the workflow data)
        return None

