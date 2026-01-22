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
from .core.user_service import UserService
from .core.workspace_service import WorkspaceService
from .core.membership_service import MembershipService
from .core.permission_service import PermissionService

# System service imports - REMOVED (services moved to audit/ folder)
# from .audit_service import AuditService, AuditSeverity, AuditMaintenanceService  # DELETED
# from .cleanup_service import CleanupService  # DELETED
# ✅ Use: from core_platform.services.audit import AuditQueryService, EventStoreService

__all__ = [
    # Base class
    "BaseService",

    # Core services
    "AuthService",
    "AccountService",
    "UserService",
    "WorkspaceService",

    # RBAC services
    "PermissionService",

    # Membership management
    "MembershipService",

    # System services - REMOVED (moved to audit/ folder)
    # "AuditService",  # DELETED - use AuditQueryService from services.audit
    # "AuditSeverity",  # DELETED
    # "AuditMaintenanceService",  # DELETED
]

# Version information
__version__ = "1.0.0"
__author__ = "SynteraIQ Team"
__email__ = "engineering@synteraiq.com"
