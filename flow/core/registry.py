"""
Agent registry for managing and discovering step agents.

This module provides a centralized registry for all step agents,
allowing dynamic discovery and instantiation based on step type.
"""
from typing import Dict, Type, Optional, Any
import logging

logger = logging.getLogger(__name__)


class AgentRegistry:
    """
    Central registry for step agents.
    
    Agents register themselves using decorators or explicit registration.
    The registry provides a factory method to get agents by type.
    """
    
    def __init__(self):
        self._agents: Dict[str, Type] = {}
        self._instances: Dict[str, Any] = {}  # Cache for singleton agents
    
    def register(self, agent_type: str, agent_class: Type, singleton: bool = True):
        """
        Register an agent class with the registry.
        
        Args:
            agent_type: The type identifier for the agent
            agent_class: The agent class to register
            singleton: Whether to use a single instance (default: True)
        """
        if agent_type in self._agents:
            logger.warning(f"Overwriting existing agent registration for '{agent_type}'")
        
        self._agents[agent_type] = agent_class
        logger.info(f"Registered agent '{agent_type}' -> {agent_class.__name__}")
    
    def get(self, agent_type: str) -> Optional[Any]:
        """
        Get an agent instance by type.
        
        Args:
            agent_type: The type of agent to retrieve
            
        Returns:
            An instance of the requested agent, or None if not found
        """
        if agent_type not in self._agents:
            logger.error(f"No agent registered for type '{agent_type}'")
            return None
        
        # Return cached instance if it exists
        if agent_type in self._instances:
            return self._instances[agent_type]
        
        # Create new instance
        agent_class = self._agents[agent_type]
        try:
            instance = agent_class()
            self._instances[agent_type] = instance
            logger.debug(f"Created new instance of {agent_class.__name__} for type '{agent_type}'")
            return instance
        except Exception as e:
            logger.error(f"Failed to instantiate agent for type '{agent_type}': {e}")
            return None
    
    def list_agents(self) -> Dict[str, str]:
        """
        List all registered agents.
        
        Returns:
            Dictionary mapping agent types to class names
        """
        return {
            agent_type: agent_class.__name__
            for agent_type, agent_class in self._agents.items()
        }
    
    def clear(self):
        """Clear all registrations and instances."""
        self._agents.clear()
        self._instances.clear()
        logger.info("Cleared agent registry")


# Global registry instance
agent_registry = AgentRegistry()


def register_agent(agent_type: str, singleton: bool = True):
    """
    Decorator to register an agent class.
    
    Usage:
        @register_agent("validation")
        class ValidationAgent(BaseStepAgent):
            ...
    
    Args:
        agent_type: The type identifier for the agent
        singleton: Whether to use a single instance
        
    Returns:
        Decorator function
    """
    def decorator(cls):
        agent_registry.register(agent_type, cls, singleton)
        return cls
    return decorator


# Re-export for convenience
__all__ = ["agent_registry", "register_agent", "AgentRegistry"]