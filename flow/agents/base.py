"""
Base classes for step agents.

This module defines the abstract base classes and interfaces that all
step agents must implement.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class StepStatus(Enum):
    """Status of step execution."""
    SUCCESS = "success"
    ERROR = "error"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"
    PENDING = "pending"
    RUNNING = "running"


@dataclass
class StepConfig:
    """Configuration for a step."""
    id: str
    name: str
    type: str
    inputs: Dict[str, Any] = field(default_factory=dict)
    rules: List[Dict[str, Any]] = field(default_factory=list)
    timeout_seconds: int = 300
    retry_count: int = 0
    retry_delay: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StepResult:
    """Result from step execution."""
    step_id: str
    status: StepStatus
    outputs: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    duration_ms: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def success(cls, step_id: str, outputs: Dict[str, Any] = None) -> "StepResult":
        """Create a success result."""
        return cls(
            step_id=step_id,
            status=StepStatus.SUCCESS,
            outputs=outputs or {}
        )
    
    @classmethod
    def error(cls, step_id: str, error: str, outputs: Dict[str, Any] = None) -> "StepResult":
        """Create an error result."""
        return cls(
            step_id=step_id,
            status=StepStatus.ERROR,
            error=error,
            outputs=outputs or {}
        )
    
    @classmethod
    def skipped(cls, step_id: str, reason: str) -> "StepResult":
        """Create a skipped result."""
        return cls(
            step_id=step_id,
            status=StepStatus.SKIPPED,
            outputs={"reason": reason}
        )
    
    @classmethod
    def timeout(cls, step_id: str, timeout_seconds: int) -> "StepResult":
        """Create a timeout result."""
        return cls(
            step_id=step_id,
            status=StepStatus.TIMEOUT,
            error=f"Step timed out after {timeout_seconds} seconds"
        )


@dataclass
class ExecutionContext:
    """
    Context passed through workflow execution.
    
    Contains both input data and accumulated outputs from previous steps.
    """
    workflow_run_id: str
    account_id: str
    user_id: str
    inputs: Dict[str, Any] = field(default_factory=dict)
    outputs: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get value from context (checks inputs, then outputs, then metadata)."""
        if key in self.inputs:
            return self.inputs[key]
        if key in self.outputs:
            return self.outputs[key]
        if key in self.metadata:
            return self.metadata[key]
        return default
    
    def set_output(self, key: str, value: Any):
        """Set an output value."""
        self.outputs[key] = value
    
    def update_outputs(self, outputs: Dict[str, Any]):
        """Update multiple output values."""
        self.outputs.update(outputs)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert context to dictionary."""
        return {
            "workflow_run_id": self.workflow_run_id,
            "account_id": self.account_id,
            "user_id": self.user_id,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "metadata": self.metadata
        }


class BaseStepAgent(ABC):
    """
    Abstract base class for all step agents.
    
    Each agent implements specific logic for executing a type of step
    in a workflow (e.g., validation, approval, notification).
    """
    
    def __init__(self, name: str = None):
        """
        Initialize the agent.
        
        Args:
            name: Optional name for the agent
        """
        self.name = name or self.__class__.__name__
        self.logger = logging.getLogger(f"{__name__}.{self.name}")
    
    @abstractmethod
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute the step logic.
        
        Args:
            config: Step configuration
            context: Execution context with inputs and accumulated outputs
            
        Returns:
            StepResult with status and outputs
        """
        pass
    
    async def validate_inputs(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> Optional[str]:
        """
        Validate inputs before execution.
        
        Args:
            config: Step configuration
            context: Execution context
            
        Returns:
            Error message if validation fails, None if valid
        """
        # Default implementation - override in subclasses
        return None
    
    async def run(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Run the agent with validation and error handling.
        
        Args:
            config: Step configuration
            context: Execution context
            
        Returns:
            StepResult
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate inputs
            validation_error = await self.validate_inputs(config, context)
            if validation_error:
                self.logger.error(f"Validation failed: {validation_error}")
                return StepResult.error(config.id, validation_error)
            
            # Execute the step
            self.logger.info(f"Executing step '{config.id}' ({config.type})")
            result = await self.execute(config, context)
            
            # Calculate duration
            end_time = datetime.now(timezone.utc)
            duration_ms = (end_time - start_time).total_seconds() * 1000
            result.duration_ms = duration_ms
            
            # Log result
            if result.status == StepStatus.SUCCESS:
                self.logger.info(f"Step '{config.id}' completed successfully in {duration_ms:.2f}ms")
            elif result.status == StepStatus.SKIPPED:
                self.logger.info(f"Step '{config.id}' was skipped: {result.outputs.get('reason')}")
            else:
                self.logger.warning(f"Step '{config.id}' failed: {result.error}")
            
            return result
            
        except Exception as e:
            self.logger.error(f"Unexpected error in step '{config.id}': {str(e)}")
            end_time = datetime.now(timezone.utc)
            duration_ms = (end_time - start_time).total_seconds() * 1000
            
            return StepResult(
                step_id=config.id,
                status=StepStatus.ERROR,
                error=str(e),
                duration_ms=duration_ms
            )


class CompositeAgent(BaseStepAgent):
    """
    Agent that composes multiple sub-agents.
    
    Useful for complex steps that require multiple operations.
    """
    
    def __init__(self, name: str = None, agents: List[BaseStepAgent] = None):
        """
        Initialize composite agent.
        
        Args:
            name: Optional name
            agents: List of sub-agents to compose
        """
        super().__init__(name)
        self.agents = agents or []
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute all sub-agents in sequence.
        
        Args:
            config: Step configuration
            context: Execution context
            
        Returns:
            Combined result from all agents
        """
        combined_outputs = {}
        
        for agent in self.agents:
            result = await agent.run(config, context)
            
            if result.status != StepStatus.SUCCESS:
                return result  # Stop on first failure
            
            # Accumulate outputs
            combined_outputs.update(result.outputs)
            context.update_outputs(result.outputs)
        
        return StepResult.success(config.id, combined_outputs)