"""
Service registry for dependency injection and service discovery.

Provides a centralized registry for managing service dependencies
and enabling loose coupling between services.
"""

from __future__ import annotations
from typing import Any, Callable, Dict, List, Optional, Set, Type, TypeVar
from uuid import UUID
from enum import Enum
import asyncio
from weakref import WeakValueDictionary

from sqlalchemy.ext.asyncio import AsyncSession

from .base_service import BaseService
from .service_factory import ServiceFactory
from core_platform.utils.logging import get_logger
from core_platform.exceptions import ValidationException, ResourceNotFoundException

logger = get_logger(__name__)

T = TypeVar('T', bound=BaseService)


class ServiceLifecycle(Enum):
    """Service lifecycle states."""
    CREATED = "created"
    INITIALIZED = "initialized"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


class ServiceDependency:
    """Represents a service dependency."""
    
    def __init__(
        self,
        service_name: str,
        required: bool = True,
        version: Optional[str] = None
    ):
        """
        Initialize service dependency.
        
        Args:
            service_name: Name of required service
            required: Whether dependency is required
            version: Minimum version required
        """
        self.service_name = service_name
        self.required = required
        self.version = version


class ServiceRegistry:
    """
    Central registry for service management and dependency injection.
    
    Features:
    - Service registration and discovery
    - Dependency resolution
    - Service lifecycle management
    - Health monitoring
    - Event broadcasting
    
    Usage:
        # Create registry
        registry = ServiceRegistry()
        
        # Register services
        registry.register('UserService', UserService)
        registry.register('AccountService', AccountService)
        
        # Get service with dependencies resolved
        user_service = await registry.get('UserService')
        
        # Broadcast events
        await registry.broadcast('user.created', {'user_id': user.id})
    """
    
    def __init__(
        self,
        factory: Optional[ServiceFactory] = None,
        session: Optional[AsyncSession] = None
    ):
        """
        Initialize service registry.
        
        Args:
            factory: Service factory to use
            session: Database session
        """
        self.factory = factory or ServiceFactory(session=session)
        self.session = session
        
        # Service metadata
        self._services: Dict[str, Type[BaseService]] = {}
        self._instances: Dict[str, BaseService] = {}
        self._dependencies: Dict[str, List[ServiceDependency]] = {}
        self._lifecycle: Dict[str, ServiceLifecycle] = {}
        
        # Event subscribers
        self._event_subscribers: Dict[str, List[Callable]] = {}
        
        # Weak references to track service usage
        self._service_refs: WeakValueDictionary = WeakValueDictionary()
        
        # Service health checks
        self._health_checks: Dict[str, Callable] = {}
        
        logger.info("ServiceRegistry initialized")
    
    def register(
        self,
        service_name: str,
        service_class: Type[BaseService],
        *,
        dependencies: Optional[List[ServiceDependency]] = None,
        health_check: Optional[Callable] = None,
        auto_start: bool = False
    ):
        """
        Register a service with the registry.
        
        Args:
            service_name: Name for the service
            service_class: Service class
            dependencies: List of dependencies
            health_check: Health check function
            auto_start: Automatically start service
        """
        if service_name in self._services:
            logger.warning(f"Service {service_name} already registered, overwriting")
        
        self._services[service_name] = service_class
        self._dependencies[service_name] = dependencies or []
        self._lifecycle[service_name] = ServiceLifecycle.CREATED
        
        if health_check:
            self._health_checks[service_name] = health_check
        
        # Register with factory
        self.factory.register_service(service_name, service_class)
        
        logger.info(
            f"Registered service: {service_name}",
            extra={
                'dependencies': len(self._dependencies[service_name]),
                'has_health_check': health_check is not None
            }
        )
        
        if auto_start:
            asyncio.create_task(self.start_service(service_name))
    
    async def get(
        self,
        service_name: str,
        *,
        resolve_dependencies: bool = True,
        create_if_missing: bool = True
    ) -> BaseService:
        """
        Get a service instance with dependencies resolved.
        
        Args:
            service_name: Name of service to get
            resolve_dependencies: Automatically resolve dependencies
            create_if_missing: Create service if not instantiated
            
        Returns:
            Service instance
            
        Raises:
            ResourceNotFoundException: Service not found
            ValidationException: Dependency resolution failed
        """
        # Check if service is registered
        if service_name not in self._services:
            raise ResourceNotFoundException(f"Service {service_name} not registered")
        
        # Return existing instance if available
        if service_name in self._instances:
            return self._instances[service_name]
        
        if not create_if_missing:
            raise ResourceNotFoundException(f"Service {service_name} not instantiated")
        
        # Resolve dependencies first
        if resolve_dependencies:
            await self._resolve_dependencies(service_name)
        
        # Create service instance
        service = await self._create_service(service_name)
        
        return service
    
    async def get_typed(self, service_class: Type[T]) -> T:
        """
        Get a typed service instance.
        
        Args:
            service_class: Service class type
            
        Returns:
            Typed service instance
        """
        service_name = service_class.__name__
        service = await self.get(service_name)
        return service
    
    async def start_service(self, service_name: str):
        """
        Start a service and its dependencies.
        
        Args:
            service_name: Service to start
        """
        logger.info(f"Starting service: {service_name}")
        
        # Get or create service
        service = await self.get(service_name)
        
        # Update lifecycle
        self._lifecycle[service_name] = ServiceLifecycle.INITIALIZED
        
        # Call startup hook if exists
        if hasattr(service, 'startup'):
            try:
                await service.startup()
                self._lifecycle[service_name] = ServiceLifecycle.RUNNING
                logger.info(f"Service {service_name} started successfully")
            except Exception as e:
                self._lifecycle[service_name] = ServiceLifecycle.ERROR
                logger.error(f"Failed to start service {service_name}: {e}")
                raise
        else:
            self._lifecycle[service_name] = ServiceLifecycle.RUNNING
    
    async def stop_service(self, service_name: str):
        """
        Stop a service gracefully.
        
        Args:
            service_name: Service to stop
        """
        if service_name not in self._instances:
            return
        
        logger.info(f"Stopping service: {service_name}")
        
        self._lifecycle[service_name] = ServiceLifecycle.STOPPING
        
        service = self._instances[service_name]
        
        # Call shutdown hook if exists
        if hasattr(service, 'shutdown'):
            try:
                await service.shutdown()
            except Exception as e:
                logger.error(f"Error stopping service {service_name}: {e}")
        
        # Remove instance
        del self._instances[service_name]
        self._lifecycle[service_name] = ServiceLifecycle.STOPPED
        
        logger.info(f"Service {service_name} stopped")
    
    async def restart_service(self, service_name: str):
        """
        Restart a service.
        
        Args:
            service_name: Service to restart
        """
        logger.info(f"Restarting service: {service_name}")
        await self.stop_service(service_name)
        await self.start_service(service_name)
    
    async def stop_all(self):
        """Stop all services in dependency order."""
        logger.info("Stopping all services")
        
        # Stop in reverse dependency order
        ordered = self._get_dependency_order()
        for service_name in reversed(ordered):
            if service_name in self._instances:
                await self.stop_service(service_name)
        
        logger.info("All services stopped")
    
    def subscribe(self, event_pattern: str, handler: Callable):
        """
        Subscribe to service events.
        
        Args:
            event_pattern: Event pattern to subscribe to (e.g., "user.*")
            handler: Async function to handle events
        """
        if event_pattern not in self._event_subscribers:
            self._event_subscribers[event_pattern] = []
        
        self._event_subscribers[event_pattern].append(handler)
        
        logger.debug(f"Subscribed to events: {event_pattern}")
    
    async def broadcast(self, event_name: str, data: Any):
        """
        Broadcast an event to subscribers.
        
        Args:
            event_name: Event name (e.g., "user.created")
            data: Event data
        """
        logger.debug(f"Broadcasting event: {event_name}")
        
        # Find matching subscribers
        handlers = []
        
        for pattern, pattern_handlers in self._event_subscribers.items():
            if self._matches_pattern(event_name, pattern):
                handlers.extend(pattern_handlers)
        
        # Call handlers
        if handlers:
            await asyncio.gather(
                *[handler(event_name, data) for handler in handlers],
                return_exceptions=True
            )
            
            logger.debug(f"Broadcasted {event_name} to {len(handlers)} handlers")
    
    async def check_health(self) -> Dict[str, Any]:
        """
        Check health of all registered services.
        
        Returns:
            Health status for all services
        """
        health_status = {}
        
        for service_name in self._services:
            status = {
                'lifecycle': self._lifecycle.get(service_name, ServiceLifecycle.CREATED).value,
                'instantiated': service_name in self._instances,
                'health': 'unknown'
            }
            
            # Run health check if available
            if service_name in self._health_checks and service_name in self._instances:
                try:
                    health_result = await self._health_checks[service_name](
                        self._instances[service_name]
                    )
                    status['health'] = health_result
                except Exception as e:
                    status['health'] = f'error: {str(e)}'
            
            health_status[service_name] = status
        
        return health_status
    
    def get_service_info(self, service_name: str) -> Dict[str, Any]:
        """
        Get information about a service.
        
        Args:
            service_name: Service name
            
        Returns:
            Service information
        """
        if service_name not in self._services:
            raise ResourceNotFoundException(f"Service {service_name} not found")
        
        return {
            'name': service_name,
            'class': self._services[service_name].__name__,
            'lifecycle': self._lifecycle.get(service_name, ServiceLifecycle.CREATED).value,
            'instantiated': service_name in self._instances,
            'dependencies': [
                {
                    'name': dep.service_name,
                    'required': dep.required,
                    'version': dep.version
                }
                for dep in self._dependencies.get(service_name, [])
            ]
        }
    
    def list_services(self) -> List[str]:
        """
        List all registered services.
        
        Returns:
            List of service names
        """
        return list(self._services.keys())
    
    async def _create_service(self, service_name: str) -> BaseService:
        """
        Create a service instance.
        
        Args:
            service_name: Service to create
            
        Returns:
            Service instance
        """
        logger.debug(f"Creating service instance: {service_name}")
        
        # Get dependencies
        dependencies = {}
        for dep in self._dependencies.get(service_name, []):
            if dep.required:
                dependencies[dep.service_name] = await self.get(dep.service_name)
        
        # Create service
        service = self.factory.create_by_name(
            service_name,
            use_cache=False  # Registry manages caching
        )
        
        # Inject dependencies if service supports it
        if hasattr(service, 'inject_dependencies'):
            service.inject_dependencies(dependencies)
        
        # Store instance
        self._instances[service_name] = service
        self._service_refs[service_name] = service
        
        return service
    
    async def _resolve_dependencies(self, service_name: str, visited: Optional[set] = None):
        """
        Resolve service dependencies recursively.
        
        Args:
            service_name: Service to resolve
            visited: Set of visited services (for cycle detection)
        """
        if visited is None:
            visited = set()
        
        if service_name in visited:
            raise ValidationException(f"Circular dependency detected: {service_name}")
        
        visited.add(service_name)
        
        for dep in self._dependencies.get(service_name, []):
            if dep.required and dep.service_name not in self._instances:
                await self._resolve_dependencies(dep.service_name, visited)
                await self.get(dep.service_name, create_if_missing=True)
    
    def _get_dependency_order(self) -> List[str]:
        """
        Get services in dependency order.
        
        Returns:
            List of service names in dependency order
        """
        ordered = []
        visited = set()
        
        def visit(service_name: str):
            if service_name in visited:
                return
            
            visited.add(service_name)
            
            for dep in self._dependencies.get(service_name, []):
                if dep.required:
                    visit(dep.service_name)
            
            ordered.append(service_name)
        
        for service_name in self._services:
            visit(service_name)
        
        return ordered
    
    def _matches_pattern(self, event_name: str, pattern: str) -> bool:
        """
        Check if event name matches pattern.
        
        Args:
            event_name: Event name
            pattern: Pattern to match (supports wildcards)
            
        Returns:
            True if matches
        """
        if pattern == '*':
            return True
        
        if pattern.endswith('.*'):
            prefix = pattern[:-2]
            return event_name.startswith(prefix + '.')
        
        return event_name == pattern


# Global registry instance
_global_registry: Optional[ServiceRegistry] = None


def get_service_registry(
    factory: Optional[ServiceFactory] = None,
    session: Optional[AsyncSession] = None
) -> ServiceRegistry:
    """
    Get or create global service registry.
    
    Args:
        factory: Service factory
        session: Database session
        
    Returns:
        ServiceRegistry instance
    """
    global _global_registry
    
    if _global_registry is None:
        _global_registry = ServiceRegistry(factory=factory, session=session)
    
    return _global_registry


async def reset_global_registry():
    """Reset the global registry instance."""
    global _global_registry
    
    if _global_registry:
        await _global_registry.stop_all()
    
    _global_registry = None