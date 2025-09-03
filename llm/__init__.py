"""
SynteraIQ LLM Framework

Comprehensive LLM abstraction layer with intelligent routing, prompt management,
memory system, and FinOps-specific features.
"""

from typing import Optional

from .base import (
    BaseLLMProvider,
    LLMRequest,
    LLMResponse,
    LLMMessage,
    ModelCapability,
    ModelSize,
    LLMError,
    RateLimitError,
    InvalidRequestError,
    ProviderError,
)

from .client import (
    LLMClient,
    EnhancedLLMClient,
    LLMExecutorRequest,
    TaskType,
)

# Import context-aware client for Redis integration
from .enhanced_client import (
    ContextAwareLLMClient,
    create_context_aware_client,
)

from .router import (
    IntelligentRouter,
    RoutingCriteria,
    TaskType as RouterTaskType,
    ProviderCapability,
)

from .prompts.templates import PromptTemplate
from .prompts.chains import PromptChain
from .prompts.optimization import ABTestManager

from .memory.conversation_memory import (
    ConversationMemory,
    Message,
    MessageRole,
)
from .memory.vector_memory import VectorMemory
from .memory.context_manager import ContextManager

from .config import get_config_preset

from .metrics.cost_tracker import (
    CostTracker,
    UsageRecord,
    MetricType,
)
from .metrics.performance import (
    PerformanceMonitor,
    LatencyTracker,
)
from .metrics.budget import (
    BudgetManager,
    BudgetAlert,
    BudgetStatus,
)

from .parser.base import (
    OutputParser,
    OutputFormat,
    ParseResult,
)

from .config import (
    ModelConfig,
    get_llm_config,
)

# Provider imports
from .providers.claude import ClaudeProvider
from .providers.openai import OpenAIProvider


# Convenience function for quick setup
def create_llm_client(
    provider: str = "claude",
    api_key: str = None,
    enable_routing: bool = True,
    enable_cache: bool = True,
    budget_limit: float = None,
    preset: str = "production"
) -> EnhancedLLMClient:
    """
    Create an enhanced LLM client with sensible defaults
    
    Args:
        provider: Primary provider ("claude" or "openai")
        api_key: API key for provider (uses env var if not provided)
        enable_routing: Enable intelligent routing
        enable_cache: Enable response caching
        budget_limit: Optional budget limit in USD
        preset: Config preset (production/development/quality)
        
    Returns:
        Configured EnhancedLLMClient instance
    """
    import os
    
    # Get base config from preset
    config = get_config_preset(preset)
    config["cache_enabled"] = enable_cache
    
    # Setup primary provider
    if provider == "claude":
        config["claude_api_key"] = api_key or os.getenv("CLAUDE_API_KEY")
    elif provider == "openai":
        config["openai_api_key"] = api_key or os.getenv("OPENAI_API_KEY")
    else:
        raise ValueError(f"Unknown provider: {provider}")
    
    # Enable routing with both providers if keys available
    if enable_routing:
        claude_key = os.getenv("CLAUDE_API_KEY")
        openai_key = os.getenv("OPENAI_API_KEY")
        
        if claude_key:
            config["claude_api_key"] = config.get("claude_api_key") or claude_key
        if openai_key:
            config["openai_api_key"] = config.get("openai_api_key") or openai_key
    
    client = EnhancedLLMClient(config)
    
    # Set budget limit if provided
    if budget_limit:
        client.set_budget_limit("default", budget_limit)
    
    return client


async def create_context_aware_llm_client(
    provider: str = "openai",
    api_key: Optional[str] = None,
    enable_routing: bool = True,
    enable_cache: bool = True,
    budget_limit: Optional[float] = None,
    preset: str = "production",
    enable_redis_context: bool = True,
    max_context_pairs: int = 5
) -> "ContextAwareLLMClient":
    """
    Create a context-aware LLM client with Redis caching
    
    Args:
        provider: Primary LLM provider (claude/openai)
        api_key: API key for provider (uses env var if not provided)
        enable_routing: Enable intelligent routing
        enable_cache: Enable response caching
        budget_limit: Optional budget limit in USD
        preset: Config preset (production/development/quality)
        enable_redis_context: Enable Redis-based context caching
        max_context_pairs: Maximum context pairs to maintain
        
    Returns:
        Configured ContextAwareLLMClient instance
    """
    # Create the context-aware client
    client = await create_context_aware_client()
    
    # Configure context behavior
    client.configure_context(
        max_pairs=max_context_pairs,
        enable_response_caching=enable_cache,
        enable_context_caching=enable_redis_context
    )
    
    return client


__all__ = [
    # Client
    "LLMClient",
    "EnhancedLLMClient",
    "LLMExecutorRequest",
    "TaskType",
    "create_llm_client",
    
    # Context-aware client with Redis caching
    "ContextAwareLLMClient",
    "create_context_aware_client",
    "create_context_aware_llm_client",
    
    # Base classes
    "BaseLLMProvider",
    "LLMRequest",
    "LLMResponse",
    "LLMMessage",
    
    # Enums
    "ModelCapability",
    "ModelSize",
    
    # Router
    "IntelligentRouter",
    "RoutingCriteria",
    "RouterTaskType",
    "ProviderCapability",
    
    # Prompts
    "PromptTemplate",
    "PromptChain",
    "ABTestManager",
    
    # Memory
    "ConversationMemory",
    "Message",
    "MessageRole",
    "VectorMemory",
    "ContextManager",
    
    # Metrics
    "CostTracker",
    "UsageRecord",
    "MetricType",
    "PerformanceMonitor",
    "LatencyTracker",
    "BudgetManager",
    "BudgetAlert",
    "BudgetStatus",
    
    # Parser
    "OutputParser",
    "OutputFormat",
    "ParseResult",
    
    # Config
    "LLMConfig",
    "ModelConfig",
    "get_llm_config",
    "get_config_preset",
    "get_model_for_task",
    
    # Providers
    "ClaudeProvider",
    "OpenAIProvider",
    
    # Errors
    "LLMError",
    "RateLimitError",
    "InvalidRequestError",
    "ProviderError",
]