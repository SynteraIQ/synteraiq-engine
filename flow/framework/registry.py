"""
Agent registry for managing and discovering workflow agents.

This module provides a centralized registry for registering and retrieving
agents by type, enabling dynamic agent loading during workflow execution.

This works directly with the Workflow entity from core_platform.entities.core.workflow
for the single source of truth.
"""
from typing import Dict, Type, Optional, Any, List
from enum import Enum
import logging

from flow.framework.agent import (
    BaseAgent, StepAgent, FlowAgent, DecisionAgent,
    TransformAgent, ValidationAgent, AgentType
)

logger = logging.getLogger(__name__)


class AgentRegistry:
    """
    Central registry for workflow agents.
    
    Provides registration, discovery, and instantiation of agents by type.
    Supports both built-in agent types and custom agent implementations.
    """
    
    def __init__(self):
        self._agents: Dict[str, Type[BaseAgent]] = {}
        self._instances: Dict[str, BaseAgent] = {}  # Cache for singleton agents
        self._metadata: Dict[str, Dict[str, Any]] = {}
        
        # Register built-in agent types
        self._register_builtin_agents()
    
    def _register_builtin_agents(self):
        """Register default built-in agent types."""
        # These would be actual implementations in production
        # For now, we'll register placeholder classes
        pass
    
    def register(
        self,
        agent_type: str,
        agent_class: Type[BaseAgent],
        metadata: Optional[Dict[str, Any]] = None,
        singleton: bool = False
    ):
        """
        Register an agent class with the registry.
        
        Args:
            agent_type: Unique identifier for the agent type
            agent_class: The agent class to register
            metadata: Optional metadata about the agent
            singleton: If True, only one instance will be created and reused
        """
        if agent_type in self._agents:
            logger.warning(f"Overwriting existing agent registration: {agent_type}")
        
        self._agents[agent_type] = agent_class
        self._metadata[agent_type] = metadata or {}
        self._metadata[agent_type]["singleton"] = singleton
        
        logger.info(f"Registered agent: {agent_type} -> {agent_class.__name__}")
    
    def get(self, agent_type: str, **kwargs) -> Optional[BaseAgent]:
        """
        Get an agent instance by type.
        
        Args:
            agent_type: The type of agent to retrieve
            **kwargs: Arguments to pass to the agent constructor
            
        Returns:
            An instance of the requested agent, or None if not found
        """
        if agent_type not in self._agents:
            logger.error(f"Agent type not found: {agent_type}")
            return None
        
        # Check if this is a singleton and we have a cached instance
        if self._metadata.get(agent_type, {}).get("singleton", False):
            if agent_type in self._instances:
                return self._instances[agent_type]
        
        # Create new instance
        agent_class = self._agents[agent_type]
        try:
            agent = agent_class(**kwargs)
            
            # Cache if singleton
            if self._metadata.get(agent_type, {}).get("singleton", False):
                self._instances[agent_type] = agent
            
            return agent
            
        except Exception as e:
            logger.error(f"Failed to create agent {agent_type}: {str(e)}")
            return None
    
    def list_agents(self) -> List[str]:
        """List all registered agent types."""
        return list(self._agents.keys())
    
    def get_metadata(self, agent_type: str) -> Dict[str, Any]:
        """Get metadata for an agent type."""
        return self._metadata.get(agent_type, {})
    
    def unregister(self, agent_type: str):
        """Remove an agent from the registry."""
        if agent_type in self._agents:
            del self._agents[agent_type]
            if agent_type in self._instances:
                del self._instances[agent_type]
            if agent_type in self._metadata:
                del self._metadata[agent_type]
            logger.info(f"Unregistered agent: {agent_type}")


# Global registry instance
_global_registry = AgentRegistry()


def get_registry() -> AgentRegistry:
    """Get the global agent registry instance."""
    return _global_registry


def register_agent(
    agent_type: str,
    agent_class: Type[BaseAgent],
    metadata: Optional[Dict[str, Any]] = None,
    singleton: bool = False
):
    """
    Convenience function to register an agent with the global registry.
    
    Args:
        agent_type: Unique identifier for the agent type
        agent_class: The agent class to register
        metadata: Optional metadata about the agent
        singleton: If True, only one instance will be created and reused
    """
    _global_registry.register(agent_type, agent_class, metadata, singleton)


# Example agent implementations for testing
class ApprovalAgent(StepAgent):
    """Agent for handling approval steps."""
    
    def __init__(self, name: str = "ApprovalAgent"):
        super().__init__(name, step_id="approval")
    
    async def perform_step(self, context) -> Any:
        """Perform approval logic."""
        from flow.framework.agent import AgentResult
        
        # Mock approval logic
        return AgentResult(
            success=True,
            data={"approved": True, "approver": "system"},
            metadata={"timestamp": "2024-01-01T00:00:00Z"}
        )


class NotificationAgent(StepAgent):
    """Agent for sending notifications."""
    
    def __init__(self, name: str = "NotificationAgent"):
        super().__init__(name, step_id="notification")
    
    async def perform_step(self, context) -> Any:
        """Send notification."""
        from flow.framework.agent import AgentResult
        
        # Mock notification logic
        return AgentResult(
            success=True,
            data={"sent": True, "recipients": ["user@example.com"]},
            metadata={"channel": "email"}
        )


class ValidationAgent(StepAgent):
    """Agent for validating data."""
    
    def __init__(self, name: str = "ValidationAgent"):
        super().__init__(name, step_id="validation")
    
    async def perform_step(self, context) -> Any:
        """Validate data."""
        from flow.framework.agent import AgentResult
        
        # Mock validation logic
        return AgentResult(
            success=True,
            data={"valid": True, "errors": []},
            metadata={"rules_checked": 5}
        )


class AutofillAgent(StepAgent):
    """Agent for auto-filling forms."""
    
    def __init__(self, name: str = "AutofillAgent"):
        super().__init__(name, step_id="autofill")
    
    async def perform_step(self, context) -> Any:
        """Auto-fill form data."""
        from flow.framework.agent import AgentResult
        
        # Mock autofill logic
        return AgentResult(
            success=True,
            data={"filled_fields": ["name", "email", "department"]},
            metadata={"source": "user_profile"}
        )


# Register default agents
register_agent("approval", ApprovalAgent)
register_agent("notification", NotificationAgent)
register_agent("validation", ValidationAgent)
register_agent("autofill", AutofillAgent)