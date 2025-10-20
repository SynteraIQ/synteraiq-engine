"""
Data transformation tools.

Tools for manipulating, transforming, and processing data within workflows.
"""
import json
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from flow.tools.base import BaseTool, ToolCategory
from flow.tools.registry import register_tool

logger = logging.getLogger(__name__)


@register_tool("json_transform")
class JsonTransformTool(BaseTool):
    """
    Transform JSON data using JSONPath-like expressions.
    
    Extract, reshape, and transform JSON data structures.
    """
    
    name = "json_transform"
    description = "Transform and extract data from JSON"
    category = ToolCategory.TRANSFORMATION
    
    class Input(BaseModel):
        data: Dict[str, Any] = Field(..., description="Input JSON data")
        mapping: Dict[str, str] = Field(..., description="Mapping of output keys to input paths")
        
        class Config:
            json_schema_extra = {
                "examples": [
                    {
                        "data": {"user": {"name": "John", "age": 30}},
                        "mapping": {"username": "user.name", "user_age": "user.age"}
                    }
                ]
            }
    
    class Output(BaseModel):
        transformed_data: Dict[str, Any] = Field(..., description="Transformed JSON data")
        
    async def execute(self, inputs: Input) -> Output:
        """Transform JSON data."""
        result = {}
        
        for output_key, input_path in inputs.mapping.items():
            try:
                # Simple dot-notation path traversal
                value = inputs.data
                for part in input_path.split('.'):
                    value = value[part]
                result[output_key] = value
            except (KeyError, TypeError) as e:
                self.logger.warning(f"Could not extract path '{input_path}': {e}")
                result[output_key] = None
        
        return self.Output(transformed_data=result)


@register_tool("data_filter")
class DataFilterTool(BaseTool):
    """
    Filter and select items from a list based on conditions.
    """
    
    name = "data_filter"
    description = "Filter lists and arrays based on conditions"
    category = ToolCategory.TRANSFORMATION
    
    class Input(BaseModel):
        items: List[Dict[str, Any]] = Field(..., description="List of items to filter")
        filter_key: str = Field(..., description="Key to filter on")
        filter_value: Any = Field(..., description="Value to match")
        operator: str = Field(default="equals", description="Comparison operator (equals, contains, gt, lt)")
        
    class Output(BaseModel):
        filtered_items: List[Dict[str, Any]] = Field(..., description="Filtered items")
        count: int = Field(..., description="Number of items after filtering")
        
    async def execute(self, inputs: Input) -> Output:
        """Filter data."""
        filtered = []
        
        for item in inputs.items:
            if inputs.filter_key not in item:
                continue
            
            item_value = item[inputs.filter_key]
            
            match inputs.operator:
                case "equals":
                    if item_value == inputs.filter_value:
                        filtered.append(item)
                case "contains":
                    if inputs.filter_value in str(item_value):
                        filtered.append(item)
                case "gt":
                    if item_value > inputs.filter_value:
                        filtered.append(item)
                case "lt":
                    if item_value < inputs.filter_value:
                        filtered.append(item)
        
        return self.Output(
            filtered_items=filtered,
            count=len(filtered)
        )


@register_tool("string_template")
class StringTemplateTool(BaseTool):
    """
    Render string templates with variable substitution.
    """
    
    name = "string_template"
    description = "Render string templates with variables"
    category = ToolCategory.TRANSFORMATION
    
    class Input(BaseModel):
        template: str = Field(..., description="Template string with {variable} placeholders")
        variables: Dict[str, Any] = Field(..., description="Variables to substitute")
        
        class Config:
            json_schema_extra = {
                "examples": [
                    {
                        "template": "Hello {name}, you have {count} messages",
                        "variables": {"name": "John", "count": 5}
                    }
                ]
            }
    
    class Output(BaseModel):
        rendered: str = Field(..., description="Rendered string")
        
    async def execute(self, inputs: Input) -> Output:
        """Render template."""
        try:
            rendered = inputs.template.format(**inputs.variables)
            return self.Output(rendered=rendered)
        except KeyError as e:
            raise ValueError(f"Missing template variable: {e}")

