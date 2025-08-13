"""
LLM Service - Core service for language model operations
"""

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
from .client import LLMClient, TaskType
from .config import get_llm_config, get_config_preset, get_model_for_task
from .providers import ClaudeProvider, OpenAIProvider

# Convenience function to create client
def create_llm_client(
    provider: str = None,
    preset: str = "production"
) -> LLMClient:
    """
    Create LLM client with configuration
    
    Args:
        provider: Provider name (claude/openai) or None for env default
        preset: Config preset (production/development/quality)
        
    Returns:
        Configured LLMClient instance
    """
    if provider:
        config = get_llm_config(provider=provider)
    else:
        config = get_config_preset(preset)
    
    return LLMClient(config)


__all__ = [
    # Client
    "LLMClient",
    "TaskType",
    "create_llm_client",
    
    # Base classes
    "BaseLLMProvider",
    "LLMRequest",
    "LLMResponse",
    "LLMMessage",
    
    # Enums
    "ModelCapability",
    "ModelSize",
    
    # Providers
    "ClaudeProvider",
    "OpenAIProvider",
    
    # Configuration
    "get_llm_config",
    "get_config_preset",
    "get_model_for_task",
    
    # Errors
    "LLMError",
    "RateLimitError",
    "InvalidRequestError",
    "ProviderError",
]