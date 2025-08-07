"""
Agent runtime interfaces and base classes for the workflow engine.

This module defines the core abstractions for building agent-native workflows,
including context management, agent types, and execution interfaces.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, TypeVar, Generic
from uuid import UUID
from enum import Enum
from datetime import datetime, timezone
from pydantic import BaseModel, Field
import logging

logger = logging.getLogger(__name__)


class AgentContext(BaseModel):
    """
    Context passed to every agent when a step or flow is executed.
    
    Contains proposal ID, workflow run info, user context, and any relevant runtime metadata.
    This context flows through the entire workflow execution and can be enriched by agents.
    """
    workflow_run_id: UUID
    step_id: Optional[str] = None
    inputs: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    target_entity_type: Optional[str] = "CapExProposal"
    target_entity_id: Optional[str] = None
    
    # Runtime metadata
    user_id: Optional[UUID] = None
    account_id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None
    
    # Security context
    security_context: Optional[Dict[str, Any]] = Field(default_factory=dict)
    
    # Execution tracking
    execution_history: List[Dict[str, Any]] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    
    def add_execution_record(self, agent_name: str, result: Any, duration_ms: float):
        """Add an execution record to the history."""
        self.execution_history.append({
            "agent": agent_name,
            "result": result,
            "duration_ms": duration_ms,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
    
    def add_error(self, error: str):
        """Add an error to the context."""
        self.errors.append(error)
    
    def get_input(self, key: str, default: Any = None) -> Any:
        """Get an input value with optional default."""
        return self.inputs.get(key, default)
    
    def set_output(self, key: str, value: Any):
        """Set an output value in the context."""
        self.context[key] = value
    
    def merge_context(self, additional_context: Dict[str, Any]):
        """Merge additional context data."""
        self.context.update(additional_context)


class AgentType(str, Enum):
    """Types of agents in the workflow system."""
    STEP = "step"           # Executes a single step
    FLOW = "flow"           # Orchestrates multiple steps
    DECISION = "decision"   # Makes routing decisions
    TRANSFORM = "transform" # Transforms data
    VALIDATE = "validate"   # Validates data/conditions
    NOTIFY = "notify"       # Sends notifications
    AUTOFILL = "autofill"   # Auto-fills forms/data


class AgentResult(BaseModel):
    """Result returned by an agent execution."""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    next_step: Optional[str] = None  # For routing decisions
    metadata: Dict[str, Any] = Field(default_factory=dict)


T = TypeVar('T', bound=AgentContext)


class BaseAgent(ABC, Generic[T]):
    """
    Abstract base class for all agents in the workflow system.
    
    Agents are the atomic units of work in the workflow engine.
    They receive context, perform operations, and return results.
    """
    
    def __init__(self, name: str, agent_type: AgentType = AgentType.STEP):
        self.name = name
        self.agent_type = agent_type
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    @abstractmethod
    async def execute(self, context: T) -> AgentResult:
        """
        Execute the agent's logic.
        
        Args:
            context: The agent context containing all necessary information
            
        Returns:
            AgentResult with execution outcome
        """
        pass
    
    async def pre_execute(self, context: T) -> T:
        """
        Hook called before execution. Can be overridden for setup.
        
        Args:
            context: The agent context
            
        Returns:
            Modified context
        """
        self.logger.info(f"Starting execution of agent: {self.name}")
        return context
    
    async def post_execute(self, context: T, result: AgentResult) -> AgentResult:
        """
        Hook called after execution. Can be overridden for cleanup.
        
        Args:
            context: The agent context
            result: The execution result
            
        Returns:
            Modified result
        """
        self.logger.info(f"Completed execution of agent: {self.name}, success: {result.success}")
        return result
    
    async def run(self, context: T) -> AgentResult:
        """
        Run the agent with pre/post hooks.
        
        Args:
            context: The agent context
            
        Returns:
            AgentResult with execution outcome
        """
        import time
        start_time = time.time()
        
        try:
            # Pre-execution hook
            context = await self.pre_execute(context)
            
            # Main execution
            result = await self.execute(context)
            
            # Post-execution hook
            result = await self.post_execute(context, result)
            
            # Record execution
            duration_ms = (time.time() - start_time) * 1000
            context.add_execution_record(self.name, result.data, duration_ms)
            
            return result
            
        except Exception as e:
            self.logger.error(f"Error in agent {self.name}: {str(e)}")
            context.add_error(f"Agent {self.name} failed: {str(e)}")
            return AgentResult(
                success=False,
                error=str(e)
            )


class StepAgent(BaseAgent[AgentContext]):
    """
    Agent that executes a single workflow step.
    
    Step agents perform atomic operations like data validation,
    approval checks, or external service calls.
    """
    
    def __init__(self, name: str, step_id: str):
        super().__init__(name, AgentType.STEP)
        self.step_id = step_id
    
    async def execute(self, context: AgentContext) -> AgentResult:
        """Execute the step logic."""
        # Update context with step ID
        context.step_id = self.step_id
        
        # Perform step-specific logic
        result = await self.perform_step(context)
        
        return result
    
    @abstractmethod
    async def perform_step(self, context: AgentContext) -> AgentResult:
        """
        Perform the actual step logic. Must be implemented by subclasses.
        
        Args:
            context: The agent context
            
        Returns:
            AgentResult with step outcome
        """
        pass


class FlowAgent(BaseAgent[AgentContext]):
    """
    Agent that orchestrates multiple steps or sub-flows.
    
    Flow agents coordinate the execution of multiple step agents,
    handling routing, parallelization, and aggregation of results.
    """
    
    def __init__(self, name: str, steps: Optional[List[BaseAgent]] = None):
        super().__init__(name, AgentType.FLOW)
        self.steps = steps or []
    
    def add_step(self, agent: BaseAgent):
        """Add a step to the flow."""
        self.steps.append(agent)
    
    async def execute(self, context: AgentContext) -> AgentResult:
        """Execute the flow by running all steps."""
        results = []
        
        for step in self.steps:
            self.logger.info(f"Executing step: {step.name}")
            result = await step.run(context)
            results.append(result)
            
            # Stop on failure unless configured otherwise
            if not result.success:
                return AgentResult(
                    success=False,
                    error=f"Step {step.name} failed: {result.error}",
                    data={"failed_step": step.name, "results": results}
                )
            
            # Handle routing if next_step is specified
            if result.next_step:
                # This could be extended to support dynamic routing
                self.logger.info(f"Routing to next step: {result.next_step}")
        
        return AgentResult(
            success=True,
            data={"results": results}
        )


class DecisionAgent(BaseAgent[AgentContext]):
    """
    Agent that makes routing decisions based on context.
    
    Decision agents evaluate conditions and determine the next
    step or path in the workflow.
    """
    
    def __init__(self, name: str, conditions: Optional[Dict[str, Any]] = None):
        super().__init__(name, AgentType.DECISION)
        self.conditions = conditions or {}
    
    async def execute(self, context: AgentContext) -> AgentResult:
        """Evaluate conditions and make routing decision."""
        decision = await self.evaluate(context)
        
        return AgentResult(
            success=True,
            next_step=decision,
            data={"decision": decision, "conditions_evaluated": self.conditions}
        )
    
    @abstractmethod
    async def evaluate(self, context: AgentContext) -> str:
        """
        Evaluate conditions and return the next step.
        
        Args:
            context: The agent context
            
        Returns:
            The ID of the next step to execute
        """
        pass


class TransformAgent(BaseAgent[AgentContext]):
    """
    Agent that transforms data within the context.
    
    Transform agents modify, enrich, or restructure data
    as it flows through the workflow.
    """
    
    def __init__(self, name: str, transform_config: Optional[Dict[str, Any]] = None):
        super().__init__(name, AgentType.TRANSFORM)
        self.transform_config = transform_config or {}
    
    async def execute(self, context: AgentContext) -> AgentResult:
        """Apply transformation to context data."""
        transformed_data = await self.transform(context)
        
        # Update context with transformed data
        context.merge_context(transformed_data)
        
        return AgentResult(
            success=True,
            data=transformed_data
        )
    
    @abstractmethod
    async def transform(self, context: AgentContext) -> Dict[str, Any]:
        """
        Transform the data in the context.
        
        Args:
            context: The agent context
            
        Returns:
            Transformed data dictionary
        """
        pass


class ValidationAgent(BaseAgent[AgentContext]):
    """
    Agent that validates data or conditions.
    
    Validation agents ensure data integrity and business rules
    are satisfied before proceeding.
    """
    
    def __init__(self, name: str, validation_rules: Optional[List[Dict[str, Any]]] = None):
        super().__init__(name, AgentType.VALIDATE)
        self.validation_rules = validation_rules or []
    
    async def execute(self, context: AgentContext) -> AgentResult:
        """Validate context against rules."""
        validation_results = await self.validate(context)
        
        all_valid = all(r.get("valid", False) for r in validation_results)
        
        return AgentResult(
            success=all_valid,
            data={"validation_results": validation_results},
            error=None if all_valid else "Validation failed"
        )
    
    @abstractmethod
    async def validate(self, context: AgentContext) -> List[Dict[str, Any]]:
        """
        Validate the context against rules.
        
        Args:
            context: The agent context
            
        Returns:
            List of validation results
        """
        pass


