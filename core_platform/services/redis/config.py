"""
Redis Configuration Management

Centralized configuration for all Redis services with environment-based settings.
"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
import os

from core_platform.config import settings


class RedisConfig(BaseModel):
    """
    Redis configuration with validation and defaults
    
    This configuration is used by all Redis services to ensure
    consistent connection parameters and behavior.
    """
    
    # Connection settings
    url: str = Field(default_factory=lambda: settings.REDIS_URL)
    host: str = Field(default_factory=lambda: settings.REDIS_HOST)
    port: int = Field(default_factory=lambda: settings.REDIS_PORT)
    db: int = Field(default_factory=lambda: settings.REDIS_DB)
    password: Optional[str] = Field(default_factory=lambda: settings.REDIS_PASSWORD)
    
    # Connection pool settings
    max_connections: int = Field(default_factory=lambda: settings.REDIS_MAX_CONNECTIONS)
    socket_timeout: int = Field(default_factory=lambda: settings.REDIS_SOCKET_TIMEOUT)
    socket_connect_timeout: int = Field(default_factory=lambda: settings.REDIS_SOCKET_CONNECT_TIMEOUT)
    
    # Cache behavior settings
    default_ttl: int = Field(default_factory=lambda: settings.CACHE_DEFAULT_TTL)
    enabled: bool = Field(default_factory=lambda: settings.CACHE_ENABLED)
    
    # Performance settings
    retry_on_error: bool = True
    retry_attempts: int = 3
    retry_delay: float = 0.1
    health_check_interval: int = 30
    
    # Serialization settings
    compress_threshold: int = 1024  # Compress data larger than 1KB
    encoding: str = "utf-8"
    
    class Config:
        """Pydantic configuration"""
        env_prefix = "REDIS_"
        case_sensitive = False


class RedisKeyConfig(BaseModel):
    """
    Redis key naming and TTL configuration
    
    Provides standardized key patterns and TTL values
    for different types of cached data.
    """
    
    # Key prefixes for different service types
    session_prefix: str = "session"
    rbac_prefix: str = "rbac"
    llm_prefix: str = "llm"
    task_prefix: str = "task"
    api_prefix: str = "api"
    health_prefix: str = "health"
    
    # TTL configurations by service type
    session_ttl: int = Field(default_factory=lambda: settings.CACHE_SESSION_TTL)
    rbac_ttl: int = Field(default_factory=lambda: settings.CACHE_RBAC_TTL)
    llm_ttl: int = Field(default_factory=lambda: settings.CACHE_LLM_TTL)
    task_ttl: int = Field(default_factory=lambda: settings.CACHE_DEFAULT_TTL)
    api_ttl: int = Field(default_factory=lambda: settings.CACHE_DEFAULT_TTL)
    health_ttl: int = 60  # Short TTL for health checks
    
    # Key separator
    separator: str = ":"
    
    def get_key(self, service_type: str, *parts: str) -> str:
        """
        Generate standardized Redis key
        
        Args:
            service_type: Type of service (session, rbac, llm, etc.)
            *parts: Key components
            
        Returns:
            Formatted Redis key
        """
        prefix = getattr(self, f"{service_type}_prefix", service_type)
        all_parts = [prefix] + list(parts)
        return self.separator.join(str(part) for part in all_parts if part)
    
    def get_ttl(self, service_type: str) -> int:
        """
        Get TTL for service type
        
        Args:
            service_type: Type of service
            
        Returns:
            TTL in seconds
        """
        return getattr(self, f"{service_type}_ttl", self.session_ttl)


# Global configuration instances
redis_config = RedisConfig()
redis_key_config = RedisKeyConfig()


def get_redis_config() -> RedisConfig:
    """Get Redis configuration instance"""
    return redis_config


def get_key_config() -> RedisKeyConfig:
    """Get Redis key configuration instance"""
    return redis_key_config


def update_redis_config(**kwargs) -> None:
    """
    Update Redis configuration at runtime
    
    Args:
        **kwargs: Configuration parameters to update
    """
    global redis_config
    config_dict = redis_config.dict()
    config_dict.update(kwargs)
    redis_config = RedisConfig(**config_dict)
