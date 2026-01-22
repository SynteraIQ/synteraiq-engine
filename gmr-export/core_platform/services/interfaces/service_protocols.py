"""
Service Layer Protocols and Interfaces

Defines clean architecture contracts for the service layer:
1. Standardized input/output patterns
2. Consistent error handling
3. Type-safe service interfaces
4. Common service behaviors
"""

from __future__ import annotations
from typing import Protocol, Generic, TypeVar, Optional, Dict, Any, List
from dataclasses import dataclass
from abc import ABC, abstractmethod
from enum import Enum
from uuid import UUID

# Type variables for generic protocols
InputT = TypeVar('InputT')
OutputT = TypeVar('OutputT')
EntityT = TypeVar('EntityT')


# ============================================================================
# Service Result Standards
# ============================================================================

class ServiceResultStatus(str, Enum):
    """Standard service operation status"""
    SUCCESS = "success"
    WARNING = "warning" 
    ERROR = "error"
    PARTIAL = "partial"
    VALIDATION_ERROR = "validation_error"
    SERVER_ERROR = "server_error"
    CREATED = "created"
    UNAUTHORIZED = "unauthorized"
    NOT_FOUND = "not_found"
    BAD_REQUEST = "bad_request"
    ALREADY_EXISTS = "already_exists"
    PERMISSION_ERROR = "permission_error"
    FORBIDDEN = "forbidden"


@dataclass
class ServiceResult(Generic[OutputT]):
    """
    Standardized service result for clean architecture.
    
    All service methods should return this format for consistency.
    """
    success: bool
    status: ServiceResultStatus
    message: str
    data: Optional[OutputT] = None
    errors: Optional[List[str]] = None
    warnings: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None

    @classmethod
    def success_result(
        cls, 
        message: str, 
        data: Optional[OutputT] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'ServiceResult[OutputT]':
        """Create success result"""
        return cls(
            success=True,
            status=ServiceResultStatus.SUCCESS,
            message=message,
            data=data,
            metadata=metadata
        )

    @classmethod
    def error_result(
        cls, 
        message: str, 
        errors: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'ServiceResult[OutputT]':
        """Create error result"""
        return cls(
            success=False,
            status=ServiceResultStatus.ERROR,
            message=message,
            errors=errors or [message],
            metadata=metadata,
            data=None
        )

    @classmethod
    def warning_result(
        cls, 
        message: str, 
        data: Optional[OutputT] = None,
        warnings: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'ServiceResult[OutputT]':
        """Create warning result"""
        return cls(
            success=True,
            status=ServiceResultStatus.WARNING,
            message=message,
            data=data,
            warnings=warnings or [message],
            metadata=metadata
        )


# ============================================================================
# Service Input/Output Interfaces
# ============================================================================

class ServiceInput(Protocol):
    """
    Protocol for service input DTOs.
    
    All service input objects should implement validation.
    """
    
    def validate(self) -> None:
        """Validate input data, raise ValidationException if invalid"""
        ...


class ServiceOutput(Protocol):
    """
    Protocol for service output DTOs.
    
    All service output objects should be serializable.
    """
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert output to dictionary format"""
        ...


# ============================================================================
# Repository Interface
# ============================================================================

class Repository(Protocol, Generic[EntityT]):
    """
    Generic repository interface for clean architecture.
    
    Services should depend on repository interfaces, not implementations.
    """
    
    async def get_by_id(self, entity_id: UUID) -> Optional[EntityT]:
        """Get entity by ID"""
        ...
    
    async def create(self, data: Dict[str, Any]) -> EntityT:
        """Create new entity"""
        ...
    
    async def update(self, entity_id: UUID, data: Dict[str, Any]) -> EntityT:
        """Update existing entity"""
        ...
    
    async def delete(self, entity_id: UUID) -> bool:
        """Delete entity"""
        ...
    
    async def list(
        self, 
        filters: Optional[Dict[str, Any]] = None,
        skip: int = 0,
        limit: int = 20
    ) -> List[EntityT]:
        """List entities with optional filtering"""
        ...


# ============================================================================
# Service Interfaces
# ============================================================================

class CRUDService(Protocol, Generic[InputT, OutputT, EntityT]):
    """
    Protocol for CRUD service operations.
    
    Provides standard interface for Create, Read, Update, Delete operations.
    """
    
    async def create(self, input_data: InputT) -> ServiceResult[OutputT]:
        """Create new entity"""
        ...
    
    async def get_by_id(self, entity_id: UUID) -> ServiceResult[OutputT]:
        """Get entity by ID"""
        ...
    
    async def update(self, entity_id: UUID, input_data: InputT) -> ServiceResult[OutputT]:
        """Update existing entity"""
        ...
    
    async def delete(self, entity_id: UUID) -> ServiceResult[bool]:
        """Delete entity"""
        ...
    
    async def list(
        self, 
        filters: Optional[Dict[str, Any]] = None,
        skip: int = 0,
        limit: int = 20
    ) -> ServiceResult[List[OutputT]]:
        """List entities with filtering"""
        ...


class BusinessService(Protocol):
    """
    Protocol for business service operations.
    
    Business services handle complex workflows and business rules.
    """
    
    def get_service_name(self) -> str:
        """Return service name for logging and monitoring"""
        ...
    
    async def validate_business_rules(self, data: Dict[str, Any]) -> ServiceResult[bool]:
        """Validate business rules for operations"""
        ...


class DomainService(Protocol):
    """
    Protocol for domain services.
    
    Domain services handle complex domain logic that doesn't belong in entities.
    """
    
    def get_domain_name(self) -> str:
        """Return domain name this service handles"""
        ...


# ============================================================================
# Service Decorators and Mixins
# ============================================================================

class LoggingServiceMixin:
    """
    Mixin for consistent service logging.
    """
    
    def log_operation_start(self, operation: str, **context: Any) -> None:
        """Log operation start with context"""
        from core_platform.utils.logging import get_logger
        logger = get_logger(self.__class__.__name__)
        logger.info(f"Starting {operation}", extra=context)
    
    def log_operation_success(self, operation: str, **context: Any) -> None:
        """Log operation success with context"""
        from core_platform.utils.logging import get_logger
        logger = get_logger(self.__class__.__name__)
        logger.info(f"Completed {operation}", extra=context)
    
    def log_operation_error(self, operation: str, error: Exception, **context: Any) -> None:
        """Log operation error with context"""
        from core_platform.utils.logging import get_logger
        logger = get_logger(self.__class__.__name__)
        logger.error(f"Failed {operation}: {error}", extra=context, exc_info=True)


class ValidationServiceMixin:
    """
    Mixin for input validation in services.
    """
    
    def validate_uuid(self, value: Any, field_name: str) -> UUID:
        """Validate UUID field"""
        if isinstance(value, str):
            try:
                return UUID(value)
            except ValueError:
                raise ValidationException(f"Invalid {field_name}: must be a valid UUID")
        elif isinstance(value, UUID):
            return value
        else:
            raise ValidationException(f"Invalid {field_name}: must be a UUID")
    
    def validate_required_field(self, value: Any, field_name: str) -> Any:
        """Validate required field is present"""
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValidationException(f"{field_name} is required")
        return value


# ============================================================================
# Advanced Service Patterns
# ============================================================================

class ServiceCommand(ABC, Generic[InputT, OutputT]):
    """
    Command pattern for service operations.
    
    Encapsulates a service operation as an object.
    """
    
    @abstractmethod
    async def execute(self, input_data: InputT) -> ServiceResult[OutputT]:
        """Execute the command"""
        pass
    
    @abstractmethod
    def get_command_name(self) -> str:
        """Get command name for logging"""
        pass


class ServiceQuery(ABC, Generic[InputT, OutputT]):
    """
    Query pattern for service read operations.
    
    Encapsulates a query operation as an object.
    """
    
    @abstractmethod
    async def execute(self, input_data: InputT) -> ServiceResult[OutputT]:
        """Execute the query"""
        pass
    
    @abstractmethod
    def get_query_name(self) -> str:
        """Get query name for logging"""
        pass


class ServiceHandler(ABC, Generic[InputT, OutputT]):
    """
    Handler pattern for service operations.
    
    Combines command and query patterns.
    """
    
    @abstractmethod
    async def handle(self, input_data: InputT) -> ServiceResult[OutputT]:
        """Handle the operation"""
        pass


# ============================================================================
# Service Factory
# ============================================================================

class ServiceFactory(Protocol):
    """
    Factory for creating service instances.
    """
    
    def create_service(self, service_type: type, **kwargs: Any) -> Any:
        """Create service instance with dependencies"""
        ...


# ============================================================================
# Common Exceptions
# ============================================================================

class ValidationException(Exception):
    """Validation error in service layer"""
    pass


class BusinessRuleViolationException(Exception):
    """Business rule violation in service layer"""
    pass


class ServiceOperationException(Exception):
    """Generic service operation error"""
    pass