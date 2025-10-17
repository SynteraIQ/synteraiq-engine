"""
Agent Registry

Centralized registry for workflow step agents.
Provides registration and retrieval of agent implementations.
"""

from typing import Dict, Type, List, Optional
from .base import BaseStepAgent
import logging

logger = logging.getLogger(__name__)


class AgentRegistry:
    """
    Centralized registry for workflow agents.
    
    Agents register themselves using the @register decorator.
    The registry provides singleton instances of agents.
    """
    
    # Class-level storage
    _agents: Dict[str, Type[BaseStepAgent]] = {}
    _instances: Dict[str, BaseStepAgent] = {}
    
    @classmethod
    def register(cls, agent_type: str):
        """
        Decorator to register an agent class.
        
        Usage:
            @AgentRegistry.register("validation")
            class ValidationAgent(BaseStepAgent):
                pass
        
        Args:
            agent_type: Unique identifier for the agent type
        """
        def decorator(agent_class: Type[BaseStepAgent]):
            if agent_type in cls._agents:
                logger.warning(f"Agent type '{agent_type}' already registered, overwriting")
            
            cls._agents[agent_type] = agent_class
            logger.info(f"Registered agent: {agent_type} -> {agent_class.__name__}")
            return agent_class
        
        return decorator
    
    @classmethod
    def get(cls, agent_type: str) -> BaseStepAgent:
        """
        Get an agent instance by type.
        
        Returns singleton instance (one instance per agent type).
        
        Args:
            agent_type: The agent type to retrieve
            
        Returns:
            Agent instance
            
        Raises:
            ValueError: If agent type is not registered
        """
        # Check if already instantiated
        if agent_type in cls._instances:
            return cls._instances[agent_type]
        
        # Get agent class
        agent_class = cls._agents.get(agent_type)
        if not agent_class:
            available = ', '.join(cls._agents.keys())
            raise ValueError(
                f"Unknown agent type: '{agent_type}'. "
                f"Available agents: {available or 'none registered'}"
            )
        
        # Instantiate and cache
        try:
            instance = agent_class()
            cls._instances[agent_type] = instance
            logger.debug(f"Instantiated agent: {agent_type}")
            return instance
        except Exception as e:
            logger.error(f"Failed to instantiate agent '{agent_type}': {e}")
            raise
    
    @classmethod
    def get_or_none(cls, agent_type: str) -> Optional[BaseStepAgent]:
        """
        Get an agent instance by type, or None if not registered.
        
        Args:
            agent_type: The agent type to retrieve
            
        Returns:
            Agent instance or None
        """
        try:
            return cls.get(agent_type)
        except ValueError:
            return None
    
    @classmethod
    def is_registered(cls, agent_type: str) -> bool:
        """
        Check if an agent type is registered.
        
        Args:
            agent_type: The agent type to check
            
        Returns:
            True if registered, False otherwise
        """
        return agent_type in cls._agents
    
    @classmethod
    def list_agents(cls) -> List[str]:
        """
        List all registered agent types.
        
        Returns:
            List of agent type strings
        """
        return list(cls._agents.keys())
    
    @classmethod
    def clear(cls):
        """
        Clear all registrations (mainly for testing).
        
        Removes all registered agents and instances.
        """
        cls._agents.clear()
        cls._instances.clear()
        logger.info("Agent registry cleared")
    
    @classmethod
    def get_agent_info(cls) -> Dict[str, Dict[str, str]]:
        """
        Get information about all registered agents.
        
        Returns:
            Dict mapping agent_type to agent info
        """
        info = {}
        for agent_type, agent_class in cls._agents.items():
            info[agent_type] = {
                "class": agent_class.__name__,
                "module": agent_class.__module__,
                "instantiated": agent_type in cls._instances
            }
        return info


# Global registry instance (for convenience)
global_registry = AgentRegistry()


# Helper function
def get_agent(agent_type: str) -> BaseStepAgent:
    """
    Convenience function to get an agent from the global registry.
    
    Args:
        agent_type: The agent type to retrieve
        
    Returns:
        Agent instance
    """
    return global_registry.get(agent_type)

