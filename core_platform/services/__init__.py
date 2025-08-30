"""
Core platform services.

Production-ready service layer with comprehensive business logic.

This module provides the service layer for the SynteraIQ platform.

The service layer implements all business logic and orchestrates interactions
between repositories, entities, and external systems. All services inherit from
BaseService and provide consistent patterns for:

- Error handling with specific exceptions
- Comprehensive audit trails
- Rate limiting for sensitive operations
- Performance monitoring
- Session lifecycle management
- Caching support

Usage:
    from core_platform.services import UserService, AccountService
    
    # Create service instance
    user_service = UserService(
        session=db_session,
        current_user_id=authenticated_user_id,
        request_id=request_id
    )
    
    # Use service methods
    user, password = await user_service.create_user(
        email="user@example.com",
        first_name="John",
        last_name="Doe"
    )
"""

# Core service imports
from .base_service import BaseService
from .auth_service import AuthService
from .core.account_service import AccountService
from .core.rbac_service import RbacService
from .core.user_service import UserService
from .core.workspace_service import WorkspaceService
from .core.membership_service import MembershipService
from .core.permission_service import PermissionService

# System service imports
from .audit_service import AuditService, AuditSeverity, AuditMaintenanceService
# from .cleanup_service import CleanupService  # Removed - will implement with entity-specific audit tables
from .health_check_service import HealthCheckService

# Service infrastructure imports
from .service_factory import ServiceFactory, get_service_factory
from .service_registry import ServiceRegistry, ServiceDependency, ServiceLifecycle, get_service_registry
from .service_config import (
    ServiceConfiguration,
    Environment,
    ServiceConfigBase,
    UserServiceConfig,
    RbacServiceConfig,
    WorkspaceServiceConfig,
    AuditServiceConfig,
    DatabaseConfig,
    CacheConfig,
    get_service_configuration
)

__all__ = [
    # Base class
    "BaseService",
    
    # Core services
    "AuthService",
    "AccountService",
    "UserService",
    "WorkspaceService",
    
    # RBAC services
    "RbacService",
    "PermissionService",
    
    # Membership management
    "MembershipService",
    
    # System services
    "AuditService",
    "AuditSeverity",
    "AuditMaintenanceService",
    # "CleanupService",  # Removed - will implement with entity-specific audit tables
    "HealthCheckService",
    # "HealthStatus",  # May not exist
    # "ComponentHealth",  # May not exist
    
    # Service infrastructure
    "ServiceFactory",
    "ServiceRegistry",
    "ServiceDependency",
    "ServiceLifecycle",
    "ServiceConfiguration",
    "Environment",
    
    # Configuration classes
    "ServiceConfigBase",
    "UserServiceConfig",
    "RbacServiceConfig",
    "WorkspaceServiceConfig",
    "AuditServiceConfig",
    "DatabaseConfig",
    "CacheConfig",
    
    # Helper functions
    "get_service_factory",
    "get_service_registry",
    "get_service_configuration",
]

# Version information
__version__ = "1.0.0"
__author__ = "SynteraIQ Team"
__email__ = "engineering@synteraiq.com"