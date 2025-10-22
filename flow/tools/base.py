"""
Base classes and protocols for workflow tools.

This module defines the abstract base classes and interfaces that all
workflow tools must implement. Tools are reusable components that can be
called from workflows to perform specific tasks like API calls, database
queries, data transformations, etc.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Type, Optional, Set, TypeVar, Generic
from dataclasses import dataclass, field
from enum import Enum
from pydantic import BaseModel
import logging

logger = logging.getLogger(__name__)

InputT = TypeVar('InputT', bound=BaseModel)
OutputT = TypeVar('OutputT', bound=BaseModel)


class ToolCategory(Enum):
    """Standard tool categories for organization."""
    HTTP = "http"
    DATABASE = "database"
    FILE = "file"
    TRANSFORMATION = "transformation"
    NOTIFICATION = "notification"
    INTEGRATION = "integration"
    AI = "ai"
    CUSTOM = "custom"


@dataclass
class ToolMetadata:
    """
    Metadata about a tool.
    
    This provides additional information for tool discovery,
    documentation, and frontend UI generation.
    """
    name: str
    description: str
    category: ToolCategory = ToolCategory.CUSTOM
    version: str = "1.0.0"
    author: str = ""
    tags: Set[str] = field(default_factory=set)
    requires_auth: bool = False
    is_async: bool = True
    timeout_seconds: int = 300
    retry_enabled: bool = True
    max_retries: int = 3
    # Schema information (auto-populated from tool)
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    # Additional configuration
    config_schema: Optional[Dict[str, Any]] = None
    examples: list = field(default_factory=list)


class BaseTool(ABC, Generic[InputT, OutputT]):
    """
    Abstract base class for all workflow tools.
    
    Each tool implements specific logic for executing a task that can be
    called from Temporal workflows. Tools support:
    - Input/output validation via Pydantic models
    - Async execution for I/O operations
    - Schema introspection for frontend integration
    - Metadata for discovery and documentation
    
    Example:
        class MyTool(BaseTool):
            name = "my_tool"
            description = "Does something useful"
            
            class Input(BaseModel):
                param1: str
                param2: int
            
            class Output(BaseModel):
                result: str
            
            async def execute(self, inputs: Input) -> Output:
                # Implementation
                return Output(result="done")
    """
    
    # Tool identification (must be unique across all tools)
    name: str = ""
    description: str = ""
    category: ToolCategory = ToolCategory.CUSTOM
    
    # Schema classes (define as nested classes)
    Input: Type[BaseModel] = BaseModel
    Output: Type[BaseModel] = BaseModel
    
    # Optional configuration
    Config: Optional[Type[BaseModel]] = None
    
    def __init__(self, config: Optional[BaseModel] = None):
        """
        Initialize the tool.
        
        Args:
            config: Optional configuration for the tool instance
        """
        self.config = config
        self.logger = logging.getLogger(f"{__name__}.{self.name or self.__class__.__name__}")
        self._initialized = False
    
    @abstractmethod
    async def execute(self, inputs: InputT) -> OutputT:
        """
        Execute the tool logic with validated inputs.
        
        This is the main method that implements the tool's functionality.
        Inputs are pre-validated against the Input schema, and the output
        must match the Output schema.
        
        Args:
            inputs: Validated input data matching Input schema
            
        Returns:
            Output data matching Output schema
            
        Raises:
            Exception: Any exception during execution
        """
        pass
    
    async def initialize(self) -> None:
        """
        Optional async initialization hook.
        
        Called once before the tool is first used. Override to set up
        connections, load resources, etc.
        """
        self._initialized = True
    
    async def cleanup(self) -> None:
        """
        Optional async cleanup hook.
        
        Called when the tool is no longer needed. Override to close
        connections, release resources, etc.
        """
        pass
    
    async def validate_inputs(self, inputs: Dict[str, Any]) -> Optional[str]:
        """
        Validate inputs before execution.
        
        Args:
            inputs: Raw input dictionary
            
        Returns:
            Error message if validation fails, None if valid
        """
        try:
            # Pydantic will validate when we construct the model
            self.Input(**inputs)
            return None
        except Exception as e:
            return f"Input validation failed: {str(e)}"
    
    async def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run the tool with validation and error handling.
        
        This is the public interface called by activities. It handles:
        - Input validation via Pydantic
        - Tool initialization (if needed)
        - Execution with logging
        - Output serialization
        - Error handling
        
        Args:
            inputs: Raw input dictionary
            
        Returns:
            Output dictionary
            
        Raises:
            ValueError: If input validation fails
            Exception: Any exception during execution
        """
        try:
            # Ensure tool is initialized
            if not self._initialized:
                await self.initialize()
            
            # Validate and construct input model
            self.logger.debug(f"Validating inputs for tool '{self.name}'")
            try:
                validated_inputs = self.Input(**inputs)
            except Exception as e:
                self.logger.error(f"Input validation failed: {e}")
                raise ValueError(f"Invalid inputs for tool '{self.name}': {str(e)}")
            
            # Execute the tool
            self.logger.info(f"Executing tool '{self.name}'")
            result = await self.execute(validated_inputs)  # type: ignore[arg-type]
            
            # Validate output matches schema
            if not isinstance(result, self.Output):
                self.logger.error(f"Output does not match schema: {type(result)}")
                raise ValueError(f"Tool '{self.name}' returned invalid output type")
            
            # Serialize to dictionary
            output_dict = result.model_dump() if hasattr(result, 'model_dump') else result.dict()
            
            self.logger.info(f"Tool '{self.name}' completed successfully")
            return output_dict
            
        except ValueError:
            # Re-raise validation errors
            raise
        except Exception as e:
            self.logger.error(f"Tool '{self.name}' execution failed: {str(e)}")
            raise
    
    @classmethod
    def get_metadata(cls) -> ToolMetadata:
        """
        Get tool metadata for introspection.
        
        Returns:
            ToolMetadata with tool information and schemas
        """
        # Get schemas as JSON Schema
        input_schema = None
        output_schema = None
        config_schema = None
        
        if cls.Input != BaseModel:
            input_schema = cls.Input.model_json_schema() if hasattr(cls.Input, 'model_json_schema') else cls.Input.schema()
        
        if cls.Output != BaseModel:
            output_schema = cls.Output.model_json_schema() if hasattr(cls.Output, 'model_json_schema') else cls.Output.schema()
        
        if cls.Config:
            config_schema = cls.Config.model_json_schema() if hasattr(cls.Config, 'model_json_schema') else cls.Config.schema()
        
        return ToolMetadata(
            name=cls.name or cls.__name__,
            description=cls.description or cls.__doc__ or "",
            category=cls.category,
            input_schema=input_schema,
            output_schema=output_schema,
            config_schema=config_schema
        )
    
    @classmethod
    def get_input_schema(cls) -> Dict[str, Any]:
        """Get JSON schema for tool inputs."""
        if cls.Input == BaseModel:
            return {}
        return cls.Input.model_json_schema() if hasattr(cls.Input, 'model_json_schema') else cls.Input.schema()
    
    @classmethod
    def get_output_schema(cls) -> Dict[str, Any]:
        """Get JSON schema for tool outputs."""
        if cls.Output == BaseModel:
            return {}
        return cls.Output.model_json_schema() if hasattr(cls.Output, 'model_json_schema') else cls.Output.schema()


class ToolExecutionError(Exception):
    """Exception raised when tool execution fails."""
    
    def __init__(self, tool_name: str, message: str, original_error: Optional[Exception] = None):
        self.tool_name = tool_name
        self.message = message
        self.original_error = original_error
        super().__init__(f"Tool '{tool_name}' failed: {message}")


class ToolNotFoundError(Exception):
    """Exception raised when a tool is not found in the registry."""
    
    def __init__(self, tool_name: str):
        self.tool_name = tool_name
        super().__init__(f"Tool '{tool_name}' not found in registry")


class ToolValidationError(Exception):
    """Exception raised when tool input validation fails."""
    
    def __init__(self, tool_name: str, errors: str):
        self.tool_name = tool_name
        self.errors = errors
        super().__init__(f"Tool '{tool_name}' validation failed: {errors}")


__all__ = [
    "BaseTool",
    "ToolMetadata",
    "ToolCategory",
    "ToolExecutionError",
    "ToolNotFoundError",
    "ToolValidationError",
]

