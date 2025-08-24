"""
Service configuration management.

Provides centralized configuration for all services with
environment-specific overrides and validation.
"""

from __future__ import annotations
from typing import Dict, Any, Optional, Type
from enum import Enum
import os
import json
from pathlib import Path

from pydantic import BaseModel, Field, validator
from pydantic.types import SecretStr

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class Environment(Enum):
    """Application environments."""
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


class ServiceConfigBase(BaseModel):
    """Base configuration for all services."""
    
    # Common settings
    enabled: bool = True
    debug: bool = False
    log_level: str = "INFO"
    
    # Performance settings
    cache_enabled: bool = True
    cache_ttl_seconds: int = 300
    
    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = 60
    rate_limit_max_attempts: int = 100
    
    class Config:
        """Pydantic configuration."""
        use_enum_values = True
        validate_assignment = True


class UserServiceConfig(ServiceConfigBase):
    """User service specific configuration."""
    
    # Authentication settings
    max_login_attempts: int = Field(5, ge=1, le=10)
    lockout_duration_minutes: int = Field(30, ge=5, le=1440)
    
    # Password policy
    password_min_length: int = Field(12, ge=8, le=128)
    password_require_uppercase: bool = True
    password_require_lowercase: bool = True
    password_require_number: bool = True
    password_require_special: bool = True
    password_history_count: int = Field(5, ge=0, le=24)
    
    # Session settings
    session_timeout_minutes: int = Field(30, ge=5, le=1440)
    refresh_token_days: int = Field(30, ge=1, le=365)
    
    # Email settings
    send_welcome_email: bool = True
    verify_email_required: bool = True
    email_verification_timeout_hours: int = Field(24, ge=1, le=168)


class RbacServiceConfig(ServiceConfigBase):
    """RBAC service specific configuration."""
    
    # Permission caching
    permission_cache_ttl_seconds: int = Field(600, ge=60, le=3600)
    
    # Role settings
    allow_custom_roles: bool = True
    max_roles_per_user: int = Field(10, ge=1, le=100)
    
    # Critical permissions that require extra validation
    critical_permissions: list[str] = [
        "system.*",
        "admin.*",
        "*.delete",
        "*.destroy"
    ]
    
    # System roles that cannot be deleted
    system_roles: list[str] = [
        "super_admin",
        "admin",
        "viewer",
        "guest"
    ]


class WorkspaceServiceConfig(ServiceConfigBase):
    """Workspace service specific configuration."""
    
    # Workspace limits
    max_workspaces_per_account: int = Field(100, ge=1, le=1000)
    max_workspace_depth: int = Field(5, ge=1, le=10)
    max_members_per_workspace: int = Field(500, ge=1, le=10000)
    
    # Workspace settings
    auto_create_default_workspace: bool = True
    default_workspace_name: str = "Default Workspace"
    
    # Reserved slugs
    reserved_slugs: list[str] = [
        "admin",
        "api",
        "system",
        "public",
        "private",
        "default"
    ]


class AuditServiceConfig(ServiceConfigBase):
    """Audit service specific configuration."""
    
    # Audit settings
    audit_enabled: bool = True
    audit_sensitive_data: bool = False  # Log sensitive data
    mask_sensitive_fields: bool = True
    
    # Batch settings
    batch_size: int = Field(100, ge=10, le=1000)
    flush_interval_seconds: int = Field(5, ge=1, le=60)
    
    # Retention settings
    retention_days: int = Field(365, ge=30, le=2555)
    archive_enabled: bool = True
    archive_after_days: int = Field(90, ge=30, le=365)
    
    # Alert settings
    alert_on_critical: bool = True
    alert_on_security: bool = True
    
    # Sensitive field patterns
    sensitive_field_patterns: list[str] = [
        "password",
        "secret",
        "token",
        "api_key",
        "ssn",
        "credit_card"
    ]


class DatabaseConfig(ServiceConfigBase):
    """Database configuration."""
    
    # Connection settings
    pool_size: int = Field(20, ge=5, le=100)
    max_overflow: int = Field(40, ge=0, le=200)
    pool_timeout: int = Field(30, ge=5, le=120)
    pool_recycle: int = Field(3600, ge=300, le=7200)
    pool_pre_ping: bool = True
    
    # Query settings
    echo_sql: bool = False
    slow_query_threshold_ms: int = Field(100, ge=10, le=5000)
    
    # Transaction settings
    transaction_timeout_seconds: int = Field(30, ge=5, le=300)
    retry_on_deadlock: bool = True
    max_retry_attempts: int = Field(3, ge=1, le=10)


class CacheConfig(ServiceConfigBase):
    """Cache configuration."""
    
    # Cache backend
    backend: str = "memory"  # memory, redis, memcached
    
    # Redis settings (if backend=redis)
    redis_url: Optional[str] = "redis://localhost:6379/0"
    redis_password: Optional[SecretStr] = None
    redis_ssl: bool = False
    
    # Memory cache settings
    max_memory_items: int = Field(10000, ge=100, le=1000000)
    
    # TTL settings
    default_ttl_seconds: int = Field(300, ge=10, le=86400)
    max_ttl_seconds: int = Field(86400, ge=60, le=604800)


class ServiceConfiguration:
    """
    Central service configuration management.
    
    Features:
    - Environment-specific configuration
    - Configuration validation
    - Dynamic reloading
    - Secret management
    
    Usage:
        config = ServiceConfiguration()
        user_config = config.get_service_config(UserServiceConfig)
    """
    
    def __init__(
        self,
        environment: Optional[Environment] = None,
        config_path: Optional[Path] = None
    ):
        """
        Initialize configuration manager.
        
        Args:
            environment: Current environment
            config_path: Path to configuration files
        """
        self.environment = environment or self._detect_environment()
        self.config_path = config_path or Path("config")
        
        # Configuration cache
        self._configs: Dict[str, ServiceConfigBase] = {}
        
        # Load configurations
        self._load_configurations()
        
        logger.info(
            f"ServiceConfiguration initialized",
            extra={
                'environment': self.environment.value,
                'config_path': str(self.config_path)
            }
        )
    
    def get_service_config(
        self,
        config_class: Type[ServiceConfigBase],
        reload: bool = False
    ) -> ServiceConfigBase:
        """
        Get configuration for a service.
        
        Args:
            config_class: Configuration class
            reload: Force reload from files
            
        Returns:
            Service configuration instance
        """
        config_name = config_class.__name__
        
        if reload or config_name not in self._configs:
            self._load_service_config(config_class)
        
        return self._configs[config_name]
    
    def update_config(
        self,
        config_class: Type[ServiceConfigBase],
        updates: Dict[str, Any]
    ):
        """
        Update service configuration.
        
        Args:
            config_class: Configuration class
            updates: Configuration updates
        """
        config_name = config_class.__name__
        
        if config_name in self._configs:
            current = self._configs[config_name]
            for key, value in updates.items():
                if hasattr(current, key):
                    setattr(current, key, value)
        else:
            # Create new config with updates
            self._configs[config_name] = config_class(**updates)
        
        logger.info(
            f"Updated configuration: {config_name}",
            extra={'updates': list(updates.keys())}
        )
    
    def _load_configurations(self):
        """Load all service configurations."""
        # Load default configurations
        config_classes = [
            UserServiceConfig,
            RbacServiceConfig,
            WorkspaceServiceConfig,
            AuditServiceConfig,
            DatabaseConfig,
            CacheConfig
        ]
        
        for config_class in config_classes:
            self._load_service_config(config_class)
    
    def _load_service_config(self, config_class: Type[ServiceConfigBase]):
        """
        Load configuration for a specific service.
        
        Args:
            config_class: Configuration class
        """
        config_name = config_class.__name__
        
        # Start with defaults
        config_data = {}
        
        # Load from environment variables
        env_prefix = config_name.replace("Config", "").upper()
        config_data.update(self._load_from_env(env_prefix))
        
        # Load from config file if exists
        config_file = self.config_path / f"{self.environment.value}.json"
        if config_file.exists():
            try:
                with open(config_file) as f:
                    file_config = json.load(f)
                    service_config = file_config.get(config_name, {})
                    config_data.update(service_config)
            except Exception as e:
                logger.warning(f"Failed to load config file: {e}")
        
        # Create configuration instance
        try:
            self._configs[config_name] = config_class(**config_data)
            logger.debug(f"Loaded configuration: {config_name}")
        except Exception as e:
            logger.error(f"Failed to create configuration {config_name}: {e}")
            # Use defaults on error
            self._configs[config_name] = config_class()
    
    def _load_from_env(self, prefix: str) -> Dict[str, Any]:
        """
        Load configuration from environment variables.
        
        Args:
            prefix: Environment variable prefix
            
        Returns:
            Configuration dictionary
        """
        config = {}
        
        for key, value in os.environ.items():
            if key.startswith(prefix + "_"):
                config_key = key[len(prefix) + 1:].lower()
                
                # Convert value types
                if value.lower() in ("true", "false"):
                    config[config_key] = value.lower() == "true"
                elif value.isdigit():
                    config[config_key] = int(value)
                else:
                    config[config_key] = value
        
        return config
    
    def _detect_environment(self) -> Environment:
        """
        Detect current environment from environment variables.
        
        Returns:
            Detected environment
        """
        env_str = os.getenv("ENVIRONMENT", "development").lower()
        
        try:
            return Environment(env_str)
        except ValueError:
            logger.warning(f"Unknown environment: {env_str}, using development")
            return Environment.DEVELOPMENT
    
    def save_to_file(self, file_path: Optional[Path] = None):
        """
        Save current configuration to file.
        
        Args:
            file_path: Path to save to
        """
        file_path = file_path or self.config_path / f"{self.environment.value}.json"
        
        config_data = {}
        for name, config in self._configs.items():
            config_data[name] = config.dict()
        
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(file_path, 'w') as f:
            json.dump(config_data, f, indent=2, default=str)
        
        logger.info(f"Saved configuration to {file_path}")
    
    def validate_all(self) -> Dict[str, bool]:
        """
        Validate all configurations.
        
        Returns:
            Dictionary of config name to validation status
        """
        results = {}
        
        for name, config in self._configs.items():
            try:
                config.validate(config.dict())
                results[name] = True
            except Exception as e:
                logger.error(f"Validation failed for {name}: {e}")
                results[name] = False
        
        return results


# Global configuration instance
_global_config: Optional[ServiceConfiguration] = None


def get_service_configuration(
    environment: Optional[Environment] = None
) -> ServiceConfiguration:
    """
    Get or create global configuration instance.
    
    Args:
        environment: Environment to use
        
    Returns:
        ServiceConfiguration instance
    """
    global _global_config
    
    if _global_config is None:
        _global_config = ServiceConfiguration(environment=environment)
    
    return _global_config


def reset_global_configuration():
    """Reset the global configuration instance."""
    global _global_config
    _global_config = None