"""
Agent Registry - Central registration and discovery for all agents

This module provides a centralized registry for all agents in the system,
enabling dynamic discovery, registration, and instantiation of agents.
"""

import logging
from typing import Dict, Type, Optional, List, Any
from agents.core.base_agent import BaseAgent
from agents.agent_types import AgentType

# Set up logger
logger = logging.getLogger(__name__)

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
            logger.warning(f"Agent '{agent_name}' is already registered, overwriting")
        REGISTRY[agent_name] = cls
        logger.debug(f"Registered agent: {agent_name}")
        return cls
    
    # Handle both @register and @register() syntax
    if isinstance(name, type) and issubclass(name, BaseAgent):
        cls = name
        REGISTRY[cls.__name__] = cls
        logger.debug(f"Registered agent: {cls.__name__}")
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
        available = list(REGISTRY.keys())
        raise KeyError(
            f"Agent '{name}' not found in registry. "
            f"Available agents: {available if available else 'none registered'}"
        )
    return REGISTRY[name]


def get_agent(name: str, config: Optional[Dict[str, Any]] = None) -> BaseAgent:
    """
    Create an instance of a registered agent
    
    Args:
        name: The registered name of the agent
        config: Optional configuration for the agent
        
    Returns:
        An initialized agent instance
    """
    agent_class = resolve(name)
    
    # Check if agent class expects config parameter
    import inspect
    sig = inspect.signature(agent_class.__init__)
    params = sig.parameters
    
    # Remove 'self' from parameters
    init_params = {k: v for k, v in params.items() if k != 'self'}
    
    # If agent accepts config parameter, pass it
    if 'config' in init_params:
        return agent_class(config=config)
    else:
        # Try to instantiate without config
        try:
            return agent_class()
        except TypeError:
            # If that fails, try with empty config
            logger.warning(f"Agent {name} may require parameters, attempting with config")
            return agent_class(config=config or {})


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
        # Try to check type without instantiation first
        try:
            # Check if class has agent_type as class attribute
            if hasattr(cls, 'agent_type'):
                if cls.agent_type == agent_type:
                    result.append(name)
            else:
                # Fall back to creating instance
                instance = cls()
                if hasattr(instance, 'agent_type') and instance.agent_type == agent_type:
                    result.append(name)
        except Exception as e:
            # Skip if instantiation fails
            logger.debug(f"Could not check type for agent {name}: {e}")
    return result


def clear_registry():
    """Clear the registry (useful for testing)"""
    REGISTRY.clear()
    logger.info("Agent registry cleared")


def is_registered(name: str) -> bool:
    """
    Check if an agent is registered
    
    Args:
        name: The agent name to check
        
    Returns:
        True if agent is registered, False otherwise
    """
    return name in REGISTRY


def get_agent_info(name: str) -> Dict[str, Any]:
    """
    Get information about a registered agent
    
    Args:
        name: The registered name of the agent
        
    Returns:
        Dictionary with agent information
    """
    agent_class = resolve(name)
    
    # Try to get info without instantiation if possible
    info = {
        "class_name": agent_class.__name__,
        "module": agent_class.__module__,
        "docstring": agent_class.__doc__ or "No documentation available"
    }
    
    # Try to create instance for dynamic info
    try:
        instance = agent_class()
        info.update({
            "name": instance.name,
            "type": str(instance.agent_type) if hasattr(instance, 'agent_type') else "unknown",
            "description": instance.description if hasattr(instance, 'description') else "",
            "capabilities": [
                {
                    "name": cap.name,
                    "description": cap.description,
                    "supports_batch": getattr(cap, 'supports_batch', False)
                }
                for cap in getattr(instance, 'capabilities', [])
            ]
        })
    except Exception as e:
        logger.warning(f"Could not instantiate agent {name} for info: {e}")
        info["error"] = f"Could not instantiate: {str(e)}"
    
    return info


def auto_register():
    """
    Auto-discover and register agents from common locations
    This is called when the registry module is imported
    """
    agents_to_register = [
        # Common agents
        ("agents.common.cost_estimator", "CostEstimatorAgent", "CostEstimator"),
        ("agents.common.roi_estimator", "ROIEstimatorAgent", "ROIEstimator"),
        ("agents.common.autofill_agent", "AutofillAgent", "AutoFill"),
        ("agents.common.description_suggester", "DescriptionSuggesterAgent", "DescriptionSuggester"),
        ("agents.common.justification_suggester", "JustificationSuggesterAgent", "JustificationSuggester"),
        ("agents.common.proposal_number_suggester", "ProposalNumberSuggesterAgent", "ProposalNumberSuggester"),
        
        # Domain agents
        ("agents.proposal.proposal_agent", "ProposalAgent", "Proposal"),
        ("agents.analytics.analytics_agent", "AnalyticsAgent", "Analytics"),
        ("agents.compliance.compliance_agent", "ComplianceAgent", "Compliance"),
        ("agents.approval.approval_agent", "ApprovalAgent", "Approval"),
        
        # Hardened agents (if available)
        ("agents.proposal.proposal_agent_hardened", "HardenedProposalAgent", "HardenedProposal"),
        ("agents.analytics.analytics_agent_hardened", "HardenedAnalyticsAgent", "HardenedAnalytics"),
    ]
    
    registered_count = 0
    for module_path, class_name, register_name in agents_to_register:
        if register_name not in REGISTRY:
            try:
                # Dynamic import
                import importlib
                module = importlib.import_module(module_path)
                agent_class = getattr(module, class_name)
                register(register_name)(agent_class)
                registered_count += 1
            except (ImportError, AttributeError) as e:
                logger.debug(f"Could not auto-register {register_name}: {e}")
    
    if registered_count > 0:
        logger.info(f"Auto-registered {registered_count} agents")


def register_all_agents():
    """
    Legacy function for backward compatibility
    Register all available agents
    
    DEPRECATED: Use the registry directly or new orchestrator module
    """
    logger.warning(
        "register_all_agents() is deprecated. "
        "Use the registry directly or the new orchestrator module at /orchestrator"
    )
    
    # Return list of registered agents for backward compatibility
    return list_agents()


# Singleton pattern for global access
_instance = None

def get_registry():
    """
    Get the global registry instance (singleton pattern)
    
    Returns:
        The module itself acts as the registry
    """
    global _instance
    if _instance is None:
        _instance = {
            'register': register,
            'resolve': resolve,
            'get_agent': get_agent,
            'list_agents': list_agents,
            'list_agents_by_type': list_agents_by_type,
            'clear': clear_registry,
            'is_registered': is_registered,
            'get_info': get_agent_info,
            'REGISTRY': REGISTRY
        }
    return _instance


# Run auto-registration on import
try:
    auto_register()
except Exception as e:
    logger.error(f"Error during auto-registration: {e}")
    # Continue anyway - registry can still be used manually