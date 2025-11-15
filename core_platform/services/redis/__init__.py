"""
Redis Services Package

Scalable, high-performance Redis integration with modular architecture.

This package provides:
- Base Redis client with connection pooling
- Configuration management
- Health monitoring and error handling
- Performance optimization
- Extensible architecture for specialized services

Architecture:
    BaseRedisClient: Core Redis operations with retry logic and monitoring
    RedisConfig: Centralized configuration management
    RedisHealthService: Comprehensive health monitoring
    
Example Usage:
    from core_platform.services.redis import BaseRedisClient, RedisHealthService
    
    # Initialize client
    client = BaseRedisClient()
    await client.initialize()
    
    # Use client
    await client.set("key", {"data": "value"})
    data = await client.get("key")
    
    # Health monitoring
    health_service = RedisHealthService(client)
    health = await health_service.check_health()
"""

from .config import RedisConfig, RedisKeyConfig, get_redis_config, get_key_config
from .base_redis_client import BaseRedisClient, RedisStats
from .client_manager import (
    get_shared_redis_client,
    shutdown_shared_redis_client,
    get_cached_shared_client,
)
from .redis_health_service import RedisHealthService, HealthStatus
from .chat_cache import ChatCache, chat_cache
from .llm_context_service import LLMContextService, ContextMessage, ConversationContext

__all__ = [
    # Configuration
    "RedisConfig",
    "RedisKeyConfig", 
    "get_redis_config",
    "get_key_config",
    
    # Core client
    "BaseRedisClient",
    "RedisStats",
    "get_shared_redis_client",
    "shutdown_shared_redis_client",
    "get_cached_shared_client",
    
    # Health monitoring
    "RedisHealthService",
    "HealthStatus",
    
    # LLM services
    "LLMContextService",
    "ContextMessage",
    "ConversationContext"
]

__version__ = "1.0.0"
__author__ = "SynteraIQ Team"
