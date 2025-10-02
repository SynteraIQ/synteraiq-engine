"""
Enhanced Agent Registry with async support, multi-tenancy, and introspection.

This module provides an advanced registry system for workflow agents with:
- Async instantiation support
- Multi-tenant agent overrides
- Agent capability discovery
- Health checks and validation
- Scoped registries for isolation
"""
from typing import Dict, Type, Optional, Any, Set, Protocol, runtime_checkable, List
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
from enum import Enum
import asyncio
import inspect
import logging
from contextvars import ContextVar

logger = logging.getLogger(__name__)

# Context variable for tenant-specific overrides
current_tenant: ContextVar[Optional[str]] = ContextVar('current_tenant', default=None)


class AgentCapability(Enum):
    """Standard agent capabilities."""
    ASYNC = "async"
    RETRYABLE = "retryable"
    CACHEABLE = "cacheable"
    STATEFUL = "stateful"
    LONG_RUNNING = "long_running"
    REQUIRES_AUTH = "requires_auth"
    SUPPORTS_STREAMING = "supports_streaming"


@dataclass
class AgentMetadata:
    """Metadata about an agent."""
    name: str
    version: str = "1.0.0"
    description: str = ""
    author: str = ""
    capabilities: Set[AgentCapability] = field(default_factory=set)
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    config_schema: Optional[Dict[str, Any]] = None
    tags: Set[str] = field(default_factory=set)
    singleton: bool = True
    async_init: bool = False
    health_check_interval: int = 60  # seconds


@runtime_checkable
class IntrospectableAgent(Protocol):
    """Protocol for agents that support introspection."""
    
    def describe(self) -> AgentMetadata:
        """Return agent metadata."""
        ...
    
    async def health_check(self) -> bool:
        """Check if agent is healthy."""
        ...


class BaseAgent(ABC):
    """Enhanced base agent with introspection support."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self._initialized = False
        
    @classmethod
    def describe(cls) -> AgentMetadata:
        """Return agent metadata."""
        return AgentMetadata(
            name=cls.__name__,
            description=cls.__doc__ or "",
            capabilities=cls._get_capabilities(),
            singleton=getattr(cls, '_singleton', True),
            async_init=inspect.iscoroutinefunction(cls.__init__)
        )
    
    @classmethod
    def _get_capabilities(cls) -> Set[AgentCapability]:
        """Auto-detect agent capabilities."""
        capabilities = set()
        
        # Check for async execute method
        if hasattr(cls, 'execute') and inspect.iscoroutinefunction(cls.execute):
            capabilities.add(AgentCapability.ASYNC)
        
        # Check for retry support
        if hasattr(cls, 'retry_policy'):
            capabilities.add(AgentCapability.RETRYABLE)
            
        # Check for state management
        if hasattr(cls, 'save_state') and hasattr(cls, 'load_state'):
            capabilities.add(AgentCapability.STATEFUL)
            
        return capabilities
    
    async def health_check(self) -> bool:
        """Default health check."""
        return self._initialized
    
    async def initialize(self) -> None:
        """Async initialization hook."""
        self._initialized = True
    
    @abstractmethod
    async def execute(self, config: Any, context: Any) -> Any:
        """Execute the agent's task."""
        pass


class EnhancedAgentRegistry:
    """
    Enhanced registry with async support and multi-tenancy.
    """
    
    def __init__(self, name: str = "default", parent: Optional["EnhancedAgentRegistry"] = None):
        """
        Initialize registry.
        
        Args:
            name: Registry name for identification
            parent: Parent registry for hierarchical lookup
        """
        self.name = name
        self.parent = parent
        self._agents: Dict[str, Type] = {}
        self._metadata: Dict[str, AgentMetadata] = {}
        self._instances: Dict[str, Any] = {}
        self._tenant_overrides: Dict[str, Dict[str, Type]] = {}
        self._initialization_lock = asyncio.Lock()
        
    def register(
        self,
        agent_type: str,
        agent_class: Type,
        metadata: Optional[AgentMetadata] = None,
        tenant_id: Optional[str] = None
    ) -> None:
        """
        Register an agent with optional metadata and tenant override.
        
        Args:
            agent_type: Type identifier for the agent
            agent_class: Agent class to register
            metadata: Optional metadata (auto-detected if not provided)
            tenant_id: Optional tenant for tenant-specific override
        """
        # Extract metadata if not provided
        if metadata is None and hasattr(agent_class, 'describe'):
            metadata = agent_class.describe()
        elif metadata is None:
            metadata = AgentMetadata(name=agent_class.__name__)
        
        if tenant_id:
            # Register as tenant override
            if tenant_id not in self._tenant_overrides:
                self._tenant_overrides[tenant_id] = {}
            self._tenant_overrides[tenant_id][agent_type] = agent_class
            logger.info(f"Registered tenant override for '{agent_type}' (tenant: {tenant_id})")
        else:
            # Register globally
            if agent_type in self._agents:
                logger.warning(f"Overwriting existing registration for '{agent_type}'")
            self._agents[agent_type] = agent_class
            self._metadata[agent_type] = metadata
            logger.info(f"Registered agent '{agent_type}' -> {agent_class.__name__}")
    
    async def get(
        self,
        agent_type: str,
        config: Optional[Dict[str, Any]] = None,
        force_new: bool = False
    ) -> Optional[Any]:
        """
        Get an agent instance with async initialization support.
        
        Args:
            agent_type: Type of agent to retrieve
            config: Configuration for agent initialization
            force_new: Force creation of new instance (ignore singleton)
            
        Returns:
            Agent instance or None if not found
        """
        # Check for tenant-specific override
        tenant_id = current_tenant.get()
        agent_class = None
        
        if tenant_id and tenant_id in self._tenant_overrides:
            agent_class = self._tenant_overrides[tenant_id].get(agent_type)
        
        if not agent_class:
            agent_class = self._agents.get(agent_type)
        
        if not agent_class:
            # Try parent registry
            if self.parent:
                return await self.parent.get(agent_type, config, force_new)
            logger.error(f"No agent registered for type '{agent_type}'")
            return None
        
        # Get metadata
        metadata = self._metadata.get(agent_type, AgentMetadata(name=agent_type))
        
        # Check singleton behavior
        cache_key = f"{tenant_id or 'global'}:{agent_type}"
        if not force_new and metadata.singleton and cache_key in self._instances:
            return self._instances[cache_key]
        
        # Create new instance with initialization lock
        async with self._initialization_lock:
            # Double-check after acquiring lock
            if not force_new and metadata.singleton and cache_key in self._instances:
                return self._instances[cache_key]
            
            try:
                # Create instance
                if metadata.async_init:
                    # Async initialization
                    instance = agent_class(config)
                    if hasattr(instance, 'initialize'):
                        await instance.initialize()
                else:
                    # Sync initialization
                    instance = agent_class(config) if config else agent_class()
                
                # Cache if singleton
                if metadata.singleton:
                    self._instances[cache_key] = instance
                
                logger.debug(f"Created instance of {agent_class.__name__} for '{agent_type}'")
                return instance
                
            except Exception as e:
                logger.error(f"Failed to instantiate agent '{agent_type}': {e}")
                return None
    
    def get_metadata(self, agent_type: str) -> Optional[AgentMetadata]:
        """Get metadata for an agent type."""
        return self._metadata.get(agent_type)
    
    def list_agents(self, tenant_id: Optional[str] = None) -> Dict[str, AgentMetadata]:
        """
        List all available agents with metadata.
        
        Args:
            tenant_id: Optional tenant to include overrides
            
        Returns:
            Dictionary of agent types to metadata
        """
        agents = dict(self._metadata)
        
        # Include tenant overrides
        if tenant_id and tenant_id in self._tenant_overrides:
            for agent_type in self._tenant_overrides[tenant_id]:
                if agent_type not in agents:
                    agents[agent_type] = AgentMetadata(name=agent_type)
        
        # Include parent agents
        if self.parent:
            parent_agents = self.parent.list_agents(tenant_id)
            for agent_type, metadata in parent_agents.items():
                if agent_type not in agents:
                    agents[agent_type] = metadata
        
        return agents
    
    def search_by_capability(self, capability: AgentCapability) -> List[str]:
        """Find all agents with a specific capability."""
        matching = []
        for agent_type, metadata in self._metadata.items():
            if capability in metadata.capabilities:
                matching.append(agent_type)
        return matching
    
    def search_by_tag(self, tag: str) -> List[str]:
        """Find all agents with a specific tag."""
        matching = []
        for agent_type, metadata in self._metadata.items():
            if tag in metadata.tags:
                matching.append(agent_type)
        return matching
    
    async def health_check_all(self) -> Dict[str, bool]:
        """Run health checks on all singleton instances."""
        results = {}
        for cache_key, instance in self._instances.items():
            if hasattr(instance, 'health_check'):
                try:
                    results[cache_key] = await instance.health_check()
                except Exception as e:
                    logger.error(f"Health check failed for {cache_key}: {e}")
                    results[cache_key] = False
        return results
    
    def create_scoped_registry(self, name: str) -> "EnhancedAgentRegistry":
        """Create a child registry with this as parent."""
        return EnhancedAgentRegistry(name=name, parent=self)
    
    def clear(self, tenant_id: Optional[str] = None):
        """
        Clear registrations and instances.
        
        Args:
            tenant_id: Clear only tenant-specific data if provided
        """
        if tenant_id:
            # Clear tenant overrides only
            if tenant_id in self._tenant_overrides:
                del self._tenant_overrides[tenant_id]
            # Clear tenant instances
            keys_to_remove = [k for k in self._instances if k.startswith(f"{tenant_id}:")]
            for key in keys_to_remove:
                del self._instances[key]
            logger.info(f"Cleared tenant registry for {tenant_id}")
        else:
            # Clear everything
            self._agents.clear()
            self._metadata.clear()
            self._instances.clear()
            self._tenant_overrides.clear()
            logger.info(f"Cleared registry '{self.name}'")


# Decorators for registration
def register_agent(
    agent_type: str,
    metadata: Optional[AgentMetadata] = None,
    registry: Optional[EnhancedAgentRegistry] = None,
    tenant_id: Optional[str] = None
):
    """
    Decorator to register an agent class.
    
    Usage:
        @register_agent("validation", metadata=AgentMetadata(...))
        class ValidationAgent(BaseAgent):
            ...
    """
    def decorator(cls):
        target_registry = registry or global_registry
        target_registry.register(agent_type, cls, metadata, tenant_id)
        return cls
    return decorator


def with_capabilities(*capabilities: AgentCapability):
    """
    Decorator to declare agent capabilities.
    
    Usage:
        @with_capabilities(AgentCapability.ASYNC, AgentCapability.RETRYABLE)
        class MyAgent(BaseAgent):
            ...
    """
    def decorator(cls):
        if not hasattr(cls, '_capabilities'):
            cls._capabilities = set()
        cls._capabilities.update(capabilities)
        return cls
    return decorator


# Global registry instance
global_registry = EnhancedAgentRegistry(name="global")

# Convenience function to get global registry
def get_registry() -> EnhancedAgentRegistry:
    """Get the global agent registry."""
    return global_registry

# Workflow-scoped registry factory
def create_workflow_registry(workflow_id: str) -> EnhancedAgentRegistry:
    """Create a workflow-specific registry."""
    return global_registry.create_scoped_registry(f"workflow_{workflow_id}")


# Context manager for tenant scope
class TenantScope:
    """Context manager for tenant-specific agent resolution."""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.token = None
    
    def __enter__(self):
        self.token = current_tenant.set(self.tenant_id)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        current_tenant.reset(self.token)


# Example usage patterns
"""
# 1. Basic registration with auto-detection
@register_agent("validation")
class ValidationAgent(BaseAgent):
    async def execute(self, config, context):
        return {"valid": True}

# 2. Registration with explicit metadata
@register_agent(
    "llm_extraction",
    metadata=AgentMetadata(
        name="LLMExtractionAgent",
        description="Extracts structured data using LLM",
        capabilities={AgentCapability.ASYNC, AgentCapability.LONG_RUNNING},
        input_schema={"text": "string"},
        output_schema={"entities": "array"}
    )
)
class LLMExtractionAgent(BaseAgent):
    async def execute(self, config, context):
        # LLM processing
        pass

# 3. Tenant-specific override
@register_agent("approval", tenant_id="enterprise_customer")
class EnterpriseApprovalAgent(BaseAgent):
    # Custom approval logic for enterprise
    pass

# 4. Using scoped registries
workflow_registry = create_workflow_registry("workflow_123")
workflow_registry.register("custom_step", CustomAgent)

# 5. Tenant-scoped execution
async def process_with_tenant(tenant_id: str):
    with TenantScope(tenant_id):
        agent = await global_registry.get("approval")
        # Will use tenant-specific agent if registered
"""

__all__ = [
    "EnhancedAgentRegistry",
    "BaseAgent",
    "AgentMetadata",
    "AgentCapability",
    "IntrospectableAgent",
    "register_agent",
    "with_capabilities",
    "global_registry",
    "get_registry",
    "create_workflow_registry",
    "TenantScope",
    "current_tenant"
]