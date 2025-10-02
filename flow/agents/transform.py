"""
Transform agent for data transformation steps.
"""
from typing import Dict, Any, Optional
import json
from datetime import datetime, timezone

from flow.agents.base import BaseStepAgent, StepConfig, StepResult, ExecutionContext, StepStatus
from flow.core.registry import register_agent


@register_agent("transform")
class TransformAgent(BaseStepAgent):
    """
    Agent that handles data transformation steps.
    
    Can perform various transformations: mapping, filtering, aggregation, etc.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute data transformation.
        
        Args:
            config: Step configuration with transformation rules
            context: Execution context
            
        Returns:
            StepResult with transformed data
        """
        # Get transformation configuration
        transform_type = config.inputs.get("type", "passthrough")
        mappings = config.inputs.get("mappings", {})
        filters = config.inputs.get("filters", [])
        aggregations = config.inputs.get("aggregations", [])
        
        self.logger.info(
            f"Executing {transform_type} transformation",
            extra={"step_id": config.id}
        )
        
        # Start with current context data
        data = {
            **context.inputs,
            **context.outputs
        }
        
        # Apply transformations based on type
        if transform_type == "mapping":
            transformed = self._apply_mappings(data, mappings)
        elif transform_type == "filter":
            transformed = self._apply_filters(data, filters)
        elif transform_type == "aggregate":
            transformed = self._apply_aggregations(data, aggregations)
        elif transform_type == "enrich":
            transformed = self._enrich_data(data, config.inputs)
        else:
            # Passthrough - return data as is
            transformed = data.copy()
        
        # Add transformation metadata
        transformed["_transform_metadata"] = {
            "type": transform_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "step_id": config.id
        }
        
        return StepResult.success(config.id, transformed)
    
    def _apply_mappings(self, data: Dict[str, Any], mappings: Dict[str, str]) -> Dict[str, Any]:
        """
        Apply field mappings to transform data structure.
        
        Args:
            data: Input data
            mappings: Field mappings (old_key -> new_key)
            
        Returns:
            Transformed data
        """
        transformed = {}
        
        for old_key, new_key in mappings.items():
            # Support nested paths with dot notation
            value = self._get_nested_value(data, old_key)
            if value is not None:
                self._set_nested_value(transformed, new_key, value)
        
        # Keep unmapped fields if configured
        if mappings.get("_keep_unmapped", True):
            for key, value in data.items():
                if key not in mappings and not key.startswith("_"):
                    transformed[key] = value
        
        return transformed
    
    def _apply_filters(self, data: Dict[str, Any], filters: list) -> Dict[str, Any]:
        """
        Apply filters to data.
        
        Args:
            data: Input data
            filters: List of filter conditions
            
        Returns:
            Filtered data
        """
        filtered = data.copy()
        
        for filter_rule in filters:
            field = filter_rule.get("field")
            operator = filter_rule.get("operator", "equals")
            value = filter_rule.get("value")
            
            field_value = self._get_nested_value(filtered, field)
            
            # Apply filter based on operator
            should_remove = False
            if operator == "equals" and field_value != value:
                should_remove = True
            elif operator == "not_equals" and field_value == value:
                should_remove = True
            elif operator == "greater_than" and not (field_value > value):
                should_remove = True
            elif operator == "less_than" and not (field_value < value):
                should_remove = True
            elif operator == "contains" and value not in str(field_value):
                should_remove = True
            
            if should_remove:
                # Remove or mark field
                if filter_rule.get("action") == "remove":
                    self._remove_nested_value(filtered, field)
                else:
                    # Mark as filtered
                    filtered[f"_{field}_filtered"] = True
        
        return filtered
    
    def _apply_aggregations(self, data: Dict[str, Any], aggregations: list) -> Dict[str, Any]:
        """
        Apply aggregations to data.
        
        Args:
            data: Input data
            aggregations: List of aggregation rules
            
        Returns:
            Aggregated data
        """
        result = data.copy()
        
        for agg in aggregations:
            agg_type = agg.get("type")
            fields = agg.get("fields", [])
            output_field = agg.get("output_field")
            
            if agg_type == "sum":
                total = sum(self._get_nested_value(data, f) or 0 for f in fields)
                result[output_field] = total
            elif agg_type == "count":
                count = sum(1 for f in fields if self._get_nested_value(data, f) is not None)
                result[output_field] = count
            elif agg_type == "average":
                values = [self._get_nested_value(data, f) for f in fields if self._get_nested_value(data, f) is not None]
                if values:
                    result[output_field] = sum(values) / len(values)
            elif agg_type == "concat":
                separator = agg.get("separator", ", ")
                values = [str(self._get_nested_value(data, f) or "") for f in fields]
                result[output_field] = separator.join(values)
        
        return result
    
    def _enrich_data(self, data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich data with additional information.
        
        Args:
            data: Input data
            config: Enrichment configuration
            
        Returns:
            Enriched data
        """
        enriched = data.copy()
        
        # Add static enrichments
        if "static_fields" in config:
            enriched.update(config["static_fields"])
        
        # Add computed fields
        if "computed_fields" in config:
            for field_name, computation in config["computed_fields"].items():
                # Simple expression evaluation (be careful in production!)
                try:
                    if computation["type"] == "expression":
                        # Only allow safe operations
                        result = eval(computation["expression"], {"__builtins__": {}}, data)
                        enriched[field_name] = result
                except Exception as e:
                    self.logger.warning(f"Failed to compute field {field_name}: {e}")
        
        # Add timestamps
        enriched["enriched_at"] = datetime.now(timezone.utc).isoformat()
        
        return enriched
    
    def _get_nested_value(self, data: Dict[str, Any], path: str) -> Any:
        """Get value from nested dictionary using dot notation."""
        keys = path.split(".")
        value = data
        
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
            if value is None:
                return None
        
        return value
    
    def _set_nested_value(self, data: Dict[str, Any], path: str, value: Any):
        """Set value in nested dictionary using dot notation."""
        keys = path.split(".")
        current = data
        
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        
        current[keys[-1]] = value
    
    def _remove_nested_value(self, data: Dict[str, Any], path: str):
        """Remove value from nested dictionary using dot notation."""
        keys = path.split(".")
        current = data
        
        for key in keys[:-1]:
            if isinstance(current, dict):
                current = current.get(key)
            else:
                return
            if current is None:
                return
        
        if isinstance(current, dict) and keys[-1] in current:
            del current[keys[-1]]


@register_agent("validation")
class ValidationAgent(TransformAgent):
    """
    Agent that validates data.
    
    Extends TransformAgent with validation capabilities.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute validation logic.
        
        Args:
            config: Step configuration with validation rules
            context: Execution context
            
        Returns:
            StepResult with validation results
        """
        # Get validation configuration
        required_fields = config.inputs.get("required_fields", [])
        validation_rules = config.inputs.get("rules", [])
        
        errors = []
        warnings = []
        
        # Check required fields
        for field in required_fields:
            value = context.get(field)
            if value is None or value == "":
                errors.append(f"Required field '{field}' is missing or empty")
        
        # Apply validation rules
        for rule in validation_rules:
            field = rule.get("field")
            rule_type = rule.get("type")
            value = context.get(field)
            
            if rule_type == "min_length":
                min_len = rule.get("value", 0)
                if value and len(str(value)) < min_len:
                    errors.append(f"Field '{field}' must be at least {min_len} characters")
            
            elif rule_type == "max_length":
                max_len = rule.get("value", 100)
                if value and len(str(value)) > max_len:
                    errors.append(f"Field '{field}' must be at most {max_len} characters")
            
            elif rule_type == "pattern":
                import re
                pattern = rule.get("value")
                if value and not re.match(pattern, str(value)):
                    errors.append(f"Field '{field}' does not match required pattern")
            
            elif rule_type == "range":
                min_val = rule.get("min")
                max_val = rule.get("max")
                if value is not None:
                    if min_val is not None and value < min_val:
                        errors.append(f"Field '{field}' must be at least {min_val}")
                    if max_val is not None and value > max_val:
                        errors.append(f"Field '{field}' must be at most {max_val}")
        
        # Return result
        if errors:
            return StepResult.error(
                config.id,
                f"Validation failed: {'; '.join(errors)}",
                {
                    "is_valid": False,
                    "errors": errors,
                    "warnings": warnings
                }
            )
        
        return StepResult.success(
            config.id,
            {
                "is_valid": True,
                "errors": [],
                "warnings": warnings,
                "validated_fields": required_fields
            }
        )