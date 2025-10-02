"""
Serialization utilities for workflow data structures.

Provides conversion between Python objects and dictionaries for:
- StepResult
- WorkflowDefinition
- WorkflowRun
- And other workflow-related data structures

Supports both dataclass and Pydantic models.
"""

from typing import Dict, Any, Optional, List, Union, Type, TypeVar
from dataclasses import dataclass, asdict, is_dataclass, fields
from datetime import datetime, timezone, date, time, timedelta
from decimal import Decimal
from enum import Enum
from uuid import UUID
import json
import logging

# Try to import Pydantic (optional dependency)
try:
    from pydantic import BaseModel
    PYDANTIC_AVAILABLE = True
except ImportError:
    BaseModel = None
    PYDANTIC_AVAILABLE = False

logger = logging.getLogger(__name__)

# Type variable for generic functions
T = TypeVar('T')


# Common workflow data structures

@dataclass
class StepResult:
    """Result from a workflow step execution."""
    step_id: str
    step_name: str
    status: str  # completed, failed, skipped, pending
    outputs: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    duration_ms: Optional[float] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    retry_count: int = 0
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class WorkflowDefinition:
    """Definition of a workflow."""
    id: str
    name: str
    version: str
    description: Optional[str] = None
    steps: List[Dict[str, Any]] = None
    groups: List[Dict[str, Any]] = None
    config: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class WorkflowRun:
    """Runtime instance of a workflow."""
    id: str
    workflow_id: str
    workflow_name: str
    status: str  # running, completed, failed, cancelled
    context: Dict[str, Any]
    outputs: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[float] = None
    step_results: List[StepResult] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class StepDefinition:
    """Definition of a workflow step."""
    id: str
    name: str
    type: str  # task, approval, notification, etc.
    uses: Optional[str] = None  # Agent type
    inputs: Optional[Dict[str, Any]] = None
    outputs: Optional[Dict[str, Any]] = None
    depends_on: Optional[List[str]] = None
    rules: Optional[List[Dict[str, Any]]] = None
    retry: Optional[Dict[str, Any]] = None
    timeout_ms: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None


# Serialization functions

def to_dict(obj: Any, exclude_none: bool = True, convert_datetime: bool = True) -> Dict[str, Any]:
    """
    Convert any object to a dictionary.
    
    Handles:
    - Dataclasses
    - Pydantic models
    - Regular objects with __dict__
    - Nested structures
    - Special types (datetime, UUID, Decimal, Enum)
    
    Args:
        obj: Object to convert
        exclude_none: Whether to exclude None values
        convert_datetime: Whether to convert datetime to ISO string
        
    Returns:
        Dictionary representation
    """
    if obj is None:
        return None
    
    # Handle basic types
    if isinstance(obj, (str, int, float, bool)):
        return obj
    
    # Handle special types
    if isinstance(obj, datetime):
        return obj.isoformat() if convert_datetime else obj
    
    if isinstance(obj, (date, time)):
        return obj.isoformat() if convert_datetime else str(obj)
    
    if isinstance(obj, timedelta):
        return obj.total_seconds()
    
    if isinstance(obj, UUID):
        return str(obj)
    
    if isinstance(obj, Decimal):
        return float(obj)
    
    if isinstance(obj, Enum):
        return obj.value
    
    # Handle collections
    if isinstance(obj, dict):
        result = {}
        for key, value in obj.items():
            converted_value = to_dict(value, exclude_none, convert_datetime)
            if not exclude_none or converted_value is not None:
                result[key] = converted_value
        return result
    
    if isinstance(obj, (list, tuple, set)):
        return [to_dict(item, exclude_none, convert_datetime) for item in obj]
    
    # Handle Pydantic models
    if PYDANTIC_AVAILABLE and isinstance(obj, BaseModel):
        return obj.model_dump(exclude_none=exclude_none)
    
    # Handle dataclasses
    if is_dataclass(obj) and not isinstance(obj, type):
        result = {}
        for field in fields(obj):
            value = getattr(obj, field.name)
            converted_value = to_dict(value, exclude_none, convert_datetime)
            if not exclude_none or converted_value is not None:
                result[field.name] = converted_value
        return result
    
    # Handle objects with __dict__
    if hasattr(obj, '__dict__'):
        result = {}
        for key, value in obj.__dict__.items():
            if not key.startswith('_'):  # Skip private attributes
                converted_value = to_dict(value, exclude_none, convert_datetime)
                if not exclude_none or converted_value is not None:
                    result[key] = converted_value
        return result
    
    # Fallback to string representation
    return str(obj)


def from_dict(data: Dict[str, Any], target_class: Type[T]) -> T:
    """
    Convert a dictionary to an instance of the target class.
    
    Handles:
    - Dataclasses
    - Pydantic models
    - Classes with **kwargs constructor
    
    Args:
        data: Dictionary to convert
        target_class: Target class type
        
    Returns:
        Instance of target_class
    """
    if data is None:
        return None
    
    # Handle Pydantic models
    if PYDANTIC_AVAILABLE and issubclass(target_class, BaseModel):
        return target_class.model_validate(data)
    
    # Handle dataclasses
    if is_dataclass(target_class):
        # Get field types
        field_types = {f.name: f.type for f in fields(target_class)}
        
        # Convert nested dataclasses
        kwargs = {}
        for key, value in data.items():
            if key in field_types:
                field_type = field_types[key]
                
                # Check if field is a dataclass
                if is_dataclass(field_type):
                    kwargs[key] = from_dict(value, field_type)
                # Check if field is a list of dataclasses
                elif hasattr(field_type, '__origin__') and field_type.__origin__ == list:
                    if hasattr(field_type, '__args__'):
                        item_type = field_type.__args__[0]
                        if is_dataclass(item_type):
                            kwargs[key] = [from_dict(item, item_type) for item in value]
                        else:
                            kwargs[key] = value
                    else:
                        kwargs[key] = value
                else:
                    kwargs[key] = value
        
        return target_class(**kwargs)
    
    # Try to instantiate with **kwargs
    try:
        return target_class(**data)
    except Exception as e:
        logger.warning(f"Failed to instantiate {target_class.__name__}: {str(e)}")
        raise


# Specific converters for workflow types

def step_result_to_dict(step_result: Union[StepResult, Dict]) -> Dict[str, Any]:
    """
    Convert StepResult to dictionary.
    
    Args:
        step_result: StepResult instance or dict
        
    Returns:
        Dictionary representation
    """
    if isinstance(step_result, dict):
        return step_result
    
    return to_dict(step_result, exclude_none=True, convert_datetime=True)


def dict_to_step_result(data: Dict[str, Any]) -> StepResult:
    """
    Convert dictionary to StepResult.
    
    Args:
        data: Dictionary with step result data
        
    Returns:
        StepResult instance
    """
    # Convert datetime strings back to datetime objects
    if 'started_at' in data and isinstance(data['started_at'], str):
        data['started_at'] = datetime.fromisoformat(data['started_at'])
    
    if 'completed_at' in data and isinstance(data['completed_at'], str):
        data['completed_at'] = datetime.fromisoformat(data['completed_at'])
    
    return from_dict(data, StepResult)


def workflow_definition_to_dict(workflow_def: Union[WorkflowDefinition, Dict]) -> Dict[str, Any]:
    """
    Convert WorkflowDefinition to dictionary.
    
    Args:
        workflow_def: WorkflowDefinition instance or dict
        
    Returns:
        Dictionary representation
    """
    if isinstance(workflow_def, dict):
        return workflow_def
    
    return to_dict(workflow_def, exclude_none=True, convert_datetime=True)


def dict_to_workflow_definition(data: Dict[str, Any]) -> WorkflowDefinition:
    """
    Convert dictionary to WorkflowDefinition.
    
    Args:
        data: Dictionary with workflow definition
        
    Returns:
        WorkflowDefinition instance
    """
    # Convert datetime strings
    for field in ['created_at', 'updated_at']:
        if field in data and isinstance(data[field], str):
            data[field] = datetime.fromisoformat(data[field])
    
    # Ensure lists are initialized
    if 'steps' not in data:
        data['steps'] = []
    if 'groups' not in data:
        data['groups'] = []
    
    return from_dict(data, WorkflowDefinition)


def workflow_run_to_dict(workflow_run: Union[WorkflowRun, Dict]) -> Dict[str, Any]:
    """
    Convert WorkflowRun to dictionary.
    
    Args:
        workflow_run: WorkflowRun instance or dict
        
    Returns:
        Dictionary representation
    """
    if isinstance(workflow_run, dict):
        return workflow_run
    
    result = to_dict(workflow_run, exclude_none=True, convert_datetime=True)
    
    # Convert step results
    if 'step_results' in result and result['step_results']:
        result['step_results'] = [
            step_result_to_dict(sr) for sr in result['step_results']
        ]
    
    return result


def dict_to_workflow_run(data: Dict[str, Any]) -> WorkflowRun:
    """
    Convert dictionary to WorkflowRun.
    
    Args:
        data: Dictionary with workflow run data
        
    Returns:
        WorkflowRun instance
    """
    # Convert datetime strings
    for field in ['started_at', 'completed_at']:
        if field in data and isinstance(data[field], str):
            data[field] = datetime.fromisoformat(data[field])
    
    # Convert step results
    if 'step_results' in data and data['step_results']:
        data['step_results'] = [
            dict_to_step_result(sr) if isinstance(sr, dict) else sr
            for sr in data['step_results']
        ]
    
    return from_dict(data, WorkflowRun)


# JSON serialization helpers

class WorkflowJSONEncoder(json.JSONEncoder):
    """
    Custom JSON encoder for workflow objects.
    
    Handles:
    - Dataclasses
    - datetime objects
    - UUID objects
    - Decimal objects
    - Enum values
    """
    
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        
        if isinstance(obj, (date, time)):
            return obj.isoformat()
        
        if isinstance(obj, timedelta):
            return obj.total_seconds()
        
        if isinstance(obj, UUID):
            return str(obj)
        
        if isinstance(obj, Decimal):
            return float(obj)
        
        if isinstance(obj, Enum):
            return obj.value
        
        if is_dataclass(obj) and not isinstance(obj, type):
            return asdict(obj)
        
        if PYDANTIC_AVAILABLE and isinstance(obj, BaseModel):
            return obj.model_dump()
        
        return super().default(obj)


def serialize_to_json(obj: Any, indent: int = 2) -> str:
    """
    Serialize any workflow object to JSON string.
    
    Args:
        obj: Object to serialize
        indent: JSON indentation (None for compact)
        
    Returns:
        JSON string
    """
    return json.dumps(obj, cls=WorkflowJSONEncoder, indent=indent)


def deserialize_from_json(json_str: str, target_class: Optional[Type[T]] = None) -> Union[T, Dict]:
    """
    Deserialize JSON string to object.
    
    Args:
        json_str: JSON string
        target_class: Optional target class to convert to
        
    Returns:
        Deserialized object or dictionary
    """
    data = json.loads(json_str)
    
    if target_class:
        return from_dict(data, target_class)
    
    return data


# Batch serialization utilities

def serialize_batch(objects: List[Any], exclude_none: bool = True) -> List[Dict[str, Any]]:
    """
    Serialize a batch of objects to dictionaries.
    
    Args:
        objects: List of objects to serialize
        exclude_none: Whether to exclude None values
        
    Returns:
        List of dictionaries
    """
    return [to_dict(obj, exclude_none=exclude_none) for obj in objects]


def deserialize_batch(data_list: List[Dict], target_class: Type[T]) -> List[T]:
    """
    Deserialize a batch of dictionaries to objects.
    
    Args:
        data_list: List of dictionaries
        target_class: Target class for each object
        
    Returns:
        List of objects
    """
    return [from_dict(data, target_class) for data in data_list]


# Validation utilities

def validate_step_result(data: Dict[str, Any]) -> bool:
    """
    Validate that a dictionary has required StepResult fields.
    
    Args:
        data: Dictionary to validate
        
    Returns:
        True if valid
    """
    required_fields = ['step_id', 'step_name', 'status']
    return all(field in data for field in required_fields)


def validate_workflow_definition(data: Dict[str, Any]) -> bool:
    """
    Validate that a dictionary has required WorkflowDefinition fields.
    
    Args:
        data: Dictionary to validate
        
    Returns:
        True if valid
    """
    required_fields = ['id', 'name', 'version']
    return all(field in data for field in required_fields)


def validate_workflow_run(data: Dict[str, Any]) -> bool:
    """
    Validate that a dictionary has required WorkflowRun fields.
    
    Args:
        data: Dictionary to validate
        
    Returns:
        True if valid
    """
    required_fields = ['id', 'workflow_id', 'workflow_name', 'status', 'context']
    return all(field in data for field in required_fields)


# Export public API
__all__ = [
    # Data structures
    "StepResult",
    "WorkflowDefinition",
    "WorkflowRun",
    "StepDefinition",
    
    # Generic converters
    "to_dict",
    "from_dict",
    
    # Specific converters
    "step_result_to_dict",
    "dict_to_step_result",
    "workflow_definition_to_dict",
    "dict_to_workflow_definition",
    "workflow_run_to_dict",
    "dict_to_workflow_run",
    
    # JSON utilities
    "WorkflowJSONEncoder",
    "serialize_to_json",
    "deserialize_from_json",
    
    # Batch operations
    "serialize_batch",
    "deserialize_batch",
    
    # Validation
    "validate_step_result",
    "validate_workflow_definition",
    "validate_workflow_run"
]