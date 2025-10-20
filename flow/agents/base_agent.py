"""
Base Agent Interface

All workflow agents implement this interface for consistent behavior.

Agent Types:
- Core agents: Built-in, available to all workspaces
- Domain agents: Domain-specific (finance, HR, etc.)
- Custom agents: Workspace-specific, loaded dynamically
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import logging
import jsonschema

from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """
    Base interface for all workflow agents.
    
    All agents must implement:
    - agent_id: Unique identifier
    - name: Human-readable name
    - description: What the agent does
    - input_schema: JSON Schema for inputs
    - output_schema: JSON Schema for outputs
    - execute(): Main execution logic
    
    Optional:
    - domain: Domain this agent belongs to (None for core agents)
    - version: Agent version
    - config_schema: Configuration schema
    """
    
    @property
    @abstractmethod
    def agent_id(self) -> str:
        """
        Unique agent identifier.
        
        Examples:
        - "approval_agent"
        - "budget_check_agent"
        - "email_notification_agent"
        """
        pass
    
    @property
    @abstractmethod
    def name(self) -> str:
        """
        Human-readable agent name.
        
        Examples:
        - "Approval Agent"
        - "Budget Check"
        - "Email Notification"
        """
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """
        Description of what the agent does.
        
        This is displayed in the UI when users are building workflows.
        """
        pass
    
    @property
    @abstractmethod
    def input_schema(self) -> Dict[str, Any]:
        """
        JSON Schema defining valid inputs for this agent.
        
        Example:
        {
            "type": "object",
            "required": ["approvers"],
            "properties": {
                "approvers": {
                    "type": "array",
                    "items": {"type": "string", "format": "uuid"},
                    "minItems": 1
                },
                "timeout_hours": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 168,
                    "default": 48
                }
            }
        }
        """
        pass
    
    @property
    @abstractmethod
    def output_schema(self) -> Dict[str, Any]:
        """
        JSON Schema defining outputs from this agent.
        
        Example:
        {
            "type": "object",
            "required": ["decision", "decided_by"],
            "properties": {
                "decision": {
                    "type": "string",
                    "enum": ["approved", "rejected"]
                },
                "decided_by": {
                    "type": "string",
                    "format": "uuid"
                },
                "comment": {
                    "type": "string"
                }
            }
        }
        """
        pass
    
    @property
    def domain(self) -> Optional[str]:
        """
        Domain this agent belongs to.
        
        Returns:
            Domain name (e.g., "finance", "hr", "procurement")
            None for core agents
        """
        return None
    
    @property
    def version(self) -> str:
        """Agent version (semantic versioning)"""
        return "1.0.0"
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        """
        JSON Schema for agent configuration.
        
        This allows agents to have workspace-specific configuration.
        
        Example:
        {
            "type": "object",
            "properties": {
                "api_endpoint": {"type": "string", "format": "uri"},
                "api_key": {"type": "string"},
                "timeout_seconds": {"type": "integer", "default": 30}
            }
        }
        """
        return {"type": "object", "properties": {}}
    
    @abstractmethod
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute agent logic.
        
        This is the main method that implements the agent's behavior.
        
        Args:
            input: Type-safe execution input containing:
                - step_id: Current step identifier
                - step_type: Type of step
                - agent_type: This agent's type
                - inputs: Agent-specific inputs (validated against input_schema)
                - context: Workflow execution context
                - entity_type: Type of entity being processed
                - entity_id: Entity identifier
                - workspace_id: Workspace identifier
                - account_id: Account identifier
        
        Returns:
            AgentExecutionResult with:
                - success: True if execution succeeded
                - outputs: Agent-specific outputs (validated against output_schema)
                - error: Error message if failed
                - metadata: Additional metadata
        
        Raises:
            Exception: If execution fails critically
            
        Example Implementation:
            async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
                try:
                    # 1. Extract inputs
                    amount = input.inputs.get("amount")
                    department_id = input.inputs.get("department_id")
                    
                    # 2. Perform business logic
                    budget_available = await self._check_budget(
                        department_id=department_id,
                        amount=amount
                    )
                    
                    # 3. Return result
                    return AgentExecutionResult(
                        success=True,
                        outputs={
                            "budget_available": budget_available,
                            "checked_at": datetime.now().isoformat()
                        },
                        error=None,
                        metadata={"department_id": department_id}
                    )
                    
                except Exception as e:
                    return AgentExecutionResult(
                        success=False,
                        outputs={},
                        error=str(e),
                        metadata={}
                    )
        """
        pass
    
    async def validate_inputs(self, inputs: Dict[str, Any]) -> None:
        """
        Validate inputs against schema.
        
        Args:
            inputs: Inputs to validate
            
        Raises:
            jsonschema.ValidationError: If validation fails
        """
        try:
            jsonschema.validate(inputs, self.input_schema)
            logger.debug(
                f"Agent inputs validated successfully",
                extra={"agent_id": self.agent_id}
            )
        except jsonschema.ValidationError as e:
            logger.error(
                f"Agent input validation failed",
                extra={
                    "agent_id": self.agent_id,
                    "error": str(e),
                    "inputs": inputs
                }
            )
            raise
    
    async def validate_outputs(self, outputs: Dict[str, Any]) -> None:
        """
        Validate outputs against schema.
        
        Args:
            outputs: Outputs to validate
            
        Raises:
            jsonschema.ValidationError: If validation fails
        """
        try:
            jsonschema.validate(outputs, self.output_schema)
            logger.debug(
                f"Agent outputs validated successfully",
                extra={"agent_id": self.agent_id}
            )
        except jsonschema.ValidationError as e:
            logger.error(
                f"Agent output validation failed",
                extra={
                    "agent_id": self.agent_id,
                    "error": str(e),
                    "outputs": outputs
                }
            )
            raise
    
    async def before_execute(self, input: AgentExecutionInput) -> None:
        """
        Hook called before execute().
        
        Override this to add pre-execution logic:
        - Setup
        - Resource allocation
        - Pre-checks
        
        Args:
            input: Execution input
        """
        pass
    
    async def after_execute(
        self,
        input: AgentExecutionInput,
        result: AgentExecutionResult
    ) -> None:
        """
        Hook called after execute().
        
        Override this to add post-execution logic:
        - Cleanup
        - Logging
        - Metrics
        
        Args:
            input: Execution input
            result: Execution result
        """
        pass
    
    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} id={self.agent_id} name={self.name}>"


class AgentNotFoundError(Exception):
    """Raised when an agent cannot be found in the registry"""
    pass


class AgentExecutionError(Exception):
    """Raised when agent execution fails"""
    pass

