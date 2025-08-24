"""
Service factory for centralized service instantiation.

Provides a factory pattern for creating service instances with proper
configuration and dependency injection.
"""

from __future__ import annotations
from typing import Type, TypeVar, Optional, Dict, Any, Callable
from uuid import UUID
import inspect

from sqlalchemy.ext.asyncio import AsyncSession

from .base_service import BaseService
from .core.account_service import AccountService
from .core.user_service import UserService
from .core.workspace_service import WorkspaceService
from .core.rbac_service import RbacService
from .core.permission_service import PermissionService
from .core.membership_service import MembershipService
from .audit_service import AuditService
from .health_check_service import HealthCheckService
# from .cleanup_service import CleanupService  # Removed
from core_platform.utils.logging import get_logger
from core_platform.exceptions import ValidationException

logger = get_logger(__name__)

# Type variable for service classes
T = TypeVar('T', bound=BaseService)


class ServiceFactory:
    """
    Factory for creating service instances with dependency injection.
    
    Features:
    - Centralized service instantiation
    - Automatic dependency injection
    - Service lifecycle management
    - Configuration management
    - Service instance caching (singleton pattern)
    
    Usage:
        factory = ServiceFactory(session=db_session)
        user_service = factory.create(UserService)
        
        # Or with custom configuration
        user_service = factory.create(
            UserService,
            current_user_id=user_id,
            request_id=request_id
        )
    """
    
    # Service registry mapping service names to classes
    _service_registry: Dict[str, Type[BaseService]] = {
        'AccountService': AccountService,
        'UserService': UserService,
        'WorkspaceService': WorkspaceService,
        'RbacService': RbacService,
        'PermissionService': PermissionService,
        'MembershipService': MembershipService,
        'AuditService': AuditService,
        'HealthCheckService': HealthCheckService,
        # 'CleanupService': CleanupService,  # Removed
    }
    
    # Service configuration defaults
    _default_config: Dict[str, Dict[str, Any]] = {
        'UserService': {
            'max_login_attempts': 5,
            'lockout_duration_minutes': 30,
        },
        'RbacService': {
            'cache_ttl_seconds': 300,
        },
        'HealthCheckService': {
            'check_interval_seconds': 60,
        },
    }
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize service factory.
        
        Args:
            session: Database session to inject
            current_user_id: Current user ID for audit
            request_id: Request ID for tracing
            session_id: Session ID for audit
            config: Custom configuration overrides
        """
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.session_id = session_id
        self.config = config or {}
        
        # Cache for singleton service instances
        self._service_cache: Dict[str, BaseService] = {}
        
        # Hooks for service lifecycle events
        self._on_create_hooks: Dict[str, Callable] = {}
        self._on_destroy_hooks: Dict[str, Callable] = {}
        
        logger.info(
            "ServiceFactory initialized",
            extra={
                'services_available': len(self._service_registry),
                'has_session': session is not None,
                'user_id': str(current_user_id) if current_user_id else None
            }
        )
    
    def create(
        self,
        service_class: Type[T],
        *,
        use_cache: bool = True,
        **kwargs
    ) -> T:
        """
        Create or retrieve a service instance.
        
        Args:
            service_class: Service class to instantiate
            use_cache: Use cached instance if available
            **kwargs: Additional arguments for service constructor
            
        Returns:
            Service instance
            
        Raises:
            ValidationException: If service class is not registered
        """
        service_name = service_class.__name__
        
        # Validate service is registered
        if service_name not in self._service_registry:
            raise ValidationException(
                f"Service {service_name} is not registered. "
                f"Available services: {list(self._service_registry.keys())}"
            )
        
        # Check cache
        if use_cache and service_name in self._service_cache:
            logger.debug(f"Returning cached {service_name} instance")
            return self._service_cache[service_name]
        
        # Prepare constructor arguments
        init_args = self._prepare_init_args(service_class, **kwargs)
        
        # Apply configuration
        if service_name in self._default_config:
            service_config = {
                **self._default_config[service_name],
                **self.config.get(service_name, {})
            }
            # Set configuration as attributes after instantiation
        else:
            service_config = {}
        
        # Create service instance
        try:
            service = service_class(**init_args)
            
            # Apply configuration as attributes
            for key, value in service_config.items():
                if hasattr(service, key):
                    setattr(service, key, value)
            
            # Run creation hooks
            if service_name in self._on_create_hooks:
                self._on_create_hooks[service_name](service)
            
            # Cache if requested
            if use_cache:
                self._service_cache[service_name] = service
            
            logger.info(
                f"Created {service_name} instance",
                extra={
                    'cached': use_cache,
                    'config_applied': len(service_config) > 0
                }
            )
            
            return service
            
        except Exception as e:
            logger.error(
                f"Failed to create {service_name}: {e}",
                exc_info=True
            )
            raise
    
    def create_by_name(
        self,
        service_name: str,
        *,
        use_cache: bool = True,
        **kwargs
    ) -> BaseService:
        """
        Create service by name string.
        
        Args:
            service_name: Name of service class
            use_cache: Use cached instance
            **kwargs: Additional arguments
            
        Returns:
            Service instance
        """
        if service_name not in self._service_registry:
            raise ValidationException(f"Unknown service: {service_name}")
        
        service_class = self._service_registry[service_name]
        return self.create(service_class, use_cache=use_cache, **kwargs)
    
    def get_all_services(self) -> Dict[str, BaseService]:
        """
        Get all cached service instances.
        
        Returns:
            Dictionary of service name to instance
        """
        return dict(self._service_cache)
    
    def clear_cache(self, service_name: Optional[str] = None):
        """
        Clear service cache.
        
        Args:
            service_name: Specific service to clear, or None for all
        """
        if service_name:
            if service_name in self._service_cache:
                # Run destroy hook if exists
                if service_name in self._on_destroy_hooks:
                    self._on_destroy_hooks[service_name](
                        self._service_cache[service_name]
                    )
                del self._service_cache[service_name]
                logger.info(f"Cleared cache for {service_name}")
        else:
            # Run all destroy hooks
            for name, service in self._service_cache.items():
                if name in self._on_destroy_hooks:
                    self._on_destroy_hooks[name](service)
            
            self._service_cache.clear()
            logger.info("Cleared all service caches")
    
    def register_service(
        self,
        service_name: str,
        service_class: Type[BaseService],
        config: Optional[Dict[str, Any]] = None
    ):
        """
        Register a new service with the factory.
        
        Args:
            service_name: Name for the service
            service_class: Service class
            config: Default configuration
        """
        self._service_registry[service_name] = service_class
        
        if config:
            self._default_config[service_name] = config
        
        logger.info(f"Registered service: {service_name}")
    
    def register_lifecycle_hook(
        self,
        service_name: str,
        on_create: Optional[Callable] = None,
        on_destroy: Optional[Callable] = None
    ):
        """
        Register lifecycle hooks for a service.
        
        Args:
            service_name: Service to hook
            on_create: Called after service creation
            on_destroy: Called before service destruction
        """
        if on_create:
            self._on_create_hooks[service_name] = on_create
        
        if on_destroy:
            self._on_destroy_hooks[service_name] = on_destroy
        
        logger.debug(f"Registered lifecycle hooks for {service_name}")
    
    def _prepare_init_args(
        self,
        service_class: Type[BaseService],
        **kwargs
    ) -> Dict[str, Any]:
        """
        Prepare initialization arguments for service.
        
        Args:
            service_class: Service class
            **kwargs: Additional arguments
            
        Returns:
            Dictionary of initialization arguments
        """
        # Get constructor signature
        sig = inspect.signature(service_class.__init__)
        params = sig.parameters
        
        # Build arguments
        init_args = {}
        
        # Add common arguments if accepted by constructor
        if 'session' in params and 'session' not in kwargs:
            init_args['session'] = self.session
        
        if 'current_user_id' in params and 'current_user_id' not in kwargs:
            init_args['current_user_id'] = self.current_user_id
        
        if 'request_id' in params and 'request_id' not in kwargs:
            init_args['request_id'] = self.request_id
        
        if 'session_id' in params and 'session_id' not in kwargs:
            init_args['session_id'] = self.session_id
        
        # Add any provided kwargs
        init_args.update(kwargs)
        
        # Filter to only parameters accepted by the constructor
        filtered_args = {}
        for key, value in init_args.items():
            if key in params:
                filtered_args[key] = value
        
        return filtered_args
    
    async def shutdown(self):
        """
        Shutdown all services and cleanup resources.
        
        This should be called when the application is shutting down.
        """
        logger.info("Shutting down ServiceFactory")
        
        # Call shutdown on all cached services
        for service_name, service in self._service_cache.items():
            if hasattr(service, 'shutdown'):
                try:
                    await service.shutdown()
                    logger.debug(f"Shutdown {service_name}")
                except Exception as e:
                    logger.error(f"Error shutting down {service_name}: {e}")
        
        # Clear cache
        self.clear_cache()
        
        logger.info("ServiceFactory shutdown complete")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        import asyncio
        loop = asyncio.get_event_loop()
        loop.run_until_complete(self.shutdown())
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.shutdown()


# Global factory instance (optional singleton pattern)
_global_factory: Optional[ServiceFactory] = None


def get_service_factory(
    session: Optional[AsyncSession] = None,
    **kwargs
) -> ServiceFactory:
    """
    Get or create global service factory instance.
    
    Args:
        session: Database session
        **kwargs: Additional factory arguments
        
    Returns:
        ServiceFactory instance
    """
    global _global_factory
    
    if _global_factory is None:
        _global_factory = ServiceFactory(session=session, **kwargs)
    
    return _global_factory


def reset_global_factory():
    """Reset the global factory instance."""
    global _global_factory
    
    if _global_factory:
        import asyncio
        loop = asyncio.get_event_loop()
        loop.run_until_complete(_global_factory.shutdown())
    
    _global_factory = None