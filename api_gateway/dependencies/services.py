"""
Service Provider Dependency

Centralized service instantiation and dependency injection.
Provides services with proper session and context.
"""

from typing import Type, TypeVar, Optional, Dict, Any
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.services.base_service import BaseService
from core_platform.utils.logging import get_logger

# Import all services
from core_platform.services.core.user_service import UserService
from core_platform.services.core.account_service import AccountService
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.core.role_service import RoleService
from core_platform.services.auth.permission_service import PermissionService
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from core_platform.services.finance.capex.approval_service import ApprovalService
from core_platform.services.finance.capex.attachment_service import AttachmentService
from core_platform.services.finance.capex.aop_project_service import AOPProjectService
from core_platform.services.finance.capex.aop_upload_service import AOPUploadService
from core_platform.services.workflow.execution.execution_service import WorkflowExecutionService
from core_platform.services.workflow.management.authoring_service import WorkflowAuthoringService
from core_platform.services.audit_service import AuditService
from core_platform.services.chat_service import ChatService

logger = get_logger(__name__)

T = TypeVar('T', bound=BaseService)


class ServiceProvider:
    """
    Centralized service provider for dependency injection.
    
    Features:
    - Automatic service instantiation
    - Session management
    - User context injection
    - Service caching per request
    
    Usage:
        @router.post("/endpoint")
        async def endpoint(
            services: ServiceProvider = Depends()
        ):
            proposal_service = await services.get(CapExProposalService)
            result = await proposal_service.create(...)
    """
    
    def __init__(
        self,
        session: AsyncSession = Depends(get_async_session),
        current_user: Optional[CurrentUser] = Depends(get_current_user)
    ):
        self.session = session
        self.current_user = current_user
        self._services: Dict[Type, BaseService] = {}
    
    async def get(self, service_class: Type[T]) -> T:
        """
        Get or create a service instance.
        
        Args:
            service_class: The service class to instantiate
            
        Returns:
            Service instance with session injected
        """
        # Check cache first
        if service_class in self._services:
            return self._services[service_class]
        
        # Create new instance
        service = self._create_service(service_class)
        
        # Cache for this request
        self._services[service_class] = service
        
        return service
    
    def _create_service(self, service_class: Type[T]) -> T:
        """Create a service instance with proper dependencies."""
        
        # Special handling for services that need user context
        if hasattr(service_class, 'with_user_context'):
            service = service_class(self.session)
            if self.current_user:
                service.with_user_context(
                    user_id=self.current_user.id,
                    account_id=self.current_user.account_id,
                    workspace_id=None  # Services should get workspace_id from endpoint parameters
                )
            return service
        
        # Standard service instantiation
        return service_class(self.session)
    
    @property
    def user_service(self) -> UserService:
        """Get UserService instance."""
        return self.get(UserService)
    
    @property
    def account_service(self) -> AccountService:
        """Get AccountService instance."""
        return self.get(AccountService)
    
    @property
    def workspace_service(self) -> WorkspaceService:
        """Get WorkspaceService instance."""
        return self.get(WorkspaceService)
    
    @property
    def role_service(self) -> RoleService:
        """Get RoleService instance."""
        return self.get(RoleService)
    
    @property
    def permission_service(self) -> PermissionService:
        """Get PermissionService instance."""
        return self.get(PermissionService)
    
    @property
    def proposal_service(self) -> CapExProposalService:
        """Get CapExProposalService instance."""
        return self.get(CapExProposalService)
    
    @property
    def approval_service(self) -> ApprovalService:
        """Get ApprovalService instance."""
        return self.get(ApprovalService)
    
    @property
    def attachment_service(self) -> AttachmentService:
        """Get AttachmentService instance."""
        return self.get(AttachmentService)
    
    @property
    def aop_project_service(self) -> AOPProjectService:
        """Get AOPProjectService instance."""
        return self.get(AOPProjectService)
    
    @property
    def aop_upload_service(self) -> AOPUploadService:
        """Get AOPUploadService instance."""
        return self.get(AOPUploadService)
    
    @property
    def workflow_execution_service(self) -> WorkflowExecutionService:
        """Get WorkflowExecutionService instance."""
        return self.get(WorkflowExecutionService)
    
    @property
    def workflow_authoring_service(self) -> WorkflowAuthoringService:
        """Get WorkflowAuthoringService instance."""
        return self.get(WorkflowAuthoringService)
    
    @property
    def audit_service(self) -> AuditService:
        """Get AuditService instance."""
        return self.get(AuditService)
    
    @property
    def chat_service(self) -> ChatService:
        """Get ChatService instance."""
        return self.get(ChatService)


class ServiceContext:
    """
    Extended service provider with additional context.
    
    Provides services with transaction and user context.
    """
    
    def __init__(
        self,
        provider: ServiceProvider = Depends(ServiceProvider),
        session: AsyncSession = Depends(get_async_session)
    ):
        self.provider = provider
        self.session = session
    
    def get_service(self, service_class: Type[T]) -> T:
        """Get a service with context."""
        return self.provider.get(service_class)
    
    def with_transaction(self, service_class: Type[T]) -> T:
        """Get a service that will use transaction."""
        service = self.get_service(service_class)
        # Services already have session with transaction support
        return service


# Specific service dependencies for cleaner injection

def get_user_service(
    provider: ServiceProvider = Depends(ServiceProvider)
) -> UserService:
    """Get UserService dependency."""
    return provider.user_service


def get_account_service(
    provider: ServiceProvider = Depends(ServiceProvider)
) -> AccountService:
    """Get AccountService dependency."""
    return provider.account_service


def get_workspace_service(
    provider: ServiceProvider = Depends(ServiceProvider)
) -> WorkspaceService:
    """Get WorkspaceService dependency."""
    return provider.workspace_service


def get_proposal_service(
    provider: ServiceProvider = Depends(ServiceProvider)
) -> CapExProposalService:
    """Get CapExProposalService dependency."""
    return provider.proposal_service


def get_approval_service(
    provider: ServiceProvider = Depends(ServiceProvider)
) -> ApprovalService:
    """Get ApprovalService dependency."""
    return provider.approval_service


def get_workflow_execution_service(
    provider: ServiceProvider = Depends(ServiceProvider)
) -> WorkflowExecutionService:
    """Get WorkflowExecutionService dependency."""
    return provider.workflow_execution_service


def get_audit_service(
    provider: ServiceProvider = Depends(ServiceProvider)
) -> AuditService:
    """Get AuditService dependency."""
    return provider.audit_service


# Service factory for dynamic service creation
class ServiceFactory:
    """
    Factory for creating services dynamically.
    
    Useful when service type is determined at runtime.
    """
    
    # Registry of available services
    _registry: Dict[str, Type[BaseService]] = {
        "user": UserService,
        "account": AccountService,
        "workspace": WorkspaceService,
        "role": RoleService,
        "permission": PermissionService,
        "proposal": CapExProposalService,
        "approval": ApprovalService,
        "attachment": AttachmentService,
        "aop_project": AOPProjectService,
        "aop_upload": AOPUploadService,
        "workflow_execution": WorkflowExecutionService,
        "workflow_authoring": WorkflowAuthoringService,
        "audit": AuditService,
        "chat": ChatService
    }
    
    @classmethod
    def create(
        cls,
        service_name: str,
        session: AsyncSession,
        user_context: Optional[CurrentUser] = None
    ) -> BaseService:
        """
        Create a service by name.
        
        Args:
            service_name: Name of the service
            session: Database session
            user_context: Optional user context
            
        Returns:
            Service instance
            
        Raises:
            ValueError: If service not found
        """
        service_class = cls._registry.get(service_name.lower())
        
        if not service_class:
            raise ValueError(f"Service '{service_name}' not found in registry")
        
        service = service_class(session)
        
        # Add user context if available
        if user_context and hasattr(service, 'with_user_context'):
            service.with_user_context(
                user_id=user_context.id,
                account_id=user_context.account_id,
                workspace_id=user_context.workspace_id
            )
        
        return service
    
    @classmethod
    def register(cls, name: str, service_class: Type[BaseService]):
        """Register a new service type."""
        cls._registry[name.lower()] = service_class
    
    @classmethod
    def list_services(cls) -> list[str]:
        """Get list of available services."""
        return list(cls._registry.keys())