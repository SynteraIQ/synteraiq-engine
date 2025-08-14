"""
Agent Registry - Central registration and discovery for all agents
"""

from typing import Dict, Type, Optional, List
from agents.core.base_agent import BaseAgent
from agents.core.agent_types import AgentType

# Global registry for all agents
REGISTRY: Dict[str, Type[BaseAgent]] = {}


def register(name: Optional[str] = None):
    """
    Decorator to register an agent class
    
    Usage:
        @register()
        class MyAgent(BaseAgent):
            ...
        
        @register("custom_name")
        class MyAgent(BaseAgent):
            ...
    """
    def decorator(cls: Type[BaseAgent]) -> Type[BaseAgent]:
        agent_name = name or cls.__name__
        if agent_name in REGISTRY:
            raise ValueError(f"Agent '{agent_name}' is already registered")
        REGISTRY[agent_name] = cls
        return cls
    
    # Handle both @register and @register() syntax
    if isinstance(name, type) and issubclass(name, BaseAgent):
        cls = name
        REGISTRY[cls.__name__] = cls
        return cls
    
    return decorator


def resolve(name: str) -> Type[BaseAgent]:
    """
    Resolve an agent class by name
    
    Args:
        name: The registered name of the agent
        
    Returns:
        The agent class
        
    Raises:
        KeyError: If agent is not registered
    """
    if name not in REGISTRY:
        raise KeyError(f"Agent '{name}' not found in registry. Available: {list(REGISTRY.keys())}")
    return REGISTRY[name]


def get_agent(name: str) -> BaseAgent:
    """
    Create an instance of a registered agent
    
    Args:
        name: The registered name of the agent
        
    Returns:
        An initialized agent instance
    """
    agent_class = resolve(name)
    return agent_class()


def list_agents() -> List[str]:
    """
    List all registered agent names
    
    Returns:
        List of registered agent names
    """
    return list(REGISTRY.keys())


def list_agents_by_type(agent_type: AgentType) -> List[str]:
    """
    List agents of a specific type
    
    Args:
        agent_type: The type of agents to list
        
    Returns:
        List of agent names matching the type
    """
    result = []
    for name, cls in REGISTRY.items():
        # Create temporary instance to check type
        try:
            instance = cls()
            if instance.agent_type == agent_type:
                result.append(name)
        except:
            # Skip if instantiation fails
            pass
    return result


def clear_registry():
    """Clear the registry (useful for testing)"""
    REGISTRY.clear()


def is_registered(name: str) -> bool:
    """Check if an agent is registered"""
    return name in REGISTRY


def get_agent_info(name: str) -> Dict:
    """
    Get information about a registered agent
    
    Args:
        name: The registered name of the agent
        
    Returns:
        Dictionary with agent information
    """
    agent_class = resolve(name)
    instance = agent_class()
    
    return {
        "name": instance.name,
        "type": str(instance.agent_type),
        "description": instance.description,
        "capabilities": [
            {
                "name": cap.name,
                "description": cap.description
            }
            for cap in instance.capabilities
        ]
    }


# Auto-discovery: Register agents when imported
def auto_register():
    """
    Auto-discover and register agents from common locations
    This is called when the registry module is imported
    """
    try:
        # Try to import and register common agents
        from agents.common.cost_estimator import CostEstimatorAgent
        from agents.common.autofill_agent import AutofillAgent
        
        if "CostEstimator" not in REGISTRY:
            register("CostEstimator")(CostEstimatorAgent)
        if "AutoFill" not in REGISTRY:
            register("AutoFill")(AutofillAgent)
    except ImportError:
        # Agents not available, skip auto-registration
        pass


# Backward compatibility with orchestrator pattern
def register_all_agents():
    """
    Legacy function for backward compatibility
    Register all available agents with the orchestrator
    
    DEPRECATED: Use new /orchestrator module instead
    """
    # Legacy orchestrator has been removed
    # Use new orchestrator.executors.AgentExecutor instead
    logger.warning("register_all_agents is deprecated. Use new /orchestrator module")
    return
    
    # Original code kept for reference:
    # for name in list_agents():
        agent = get_agent(name)
        orchestrator.register_agent(agent)
    
    return orchestrator


# Run auto-registration on import
auto_register()
