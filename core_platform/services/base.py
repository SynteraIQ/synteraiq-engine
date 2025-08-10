"""
Base Service Class

Provides common patterns and utilities for all service classes.
"""

from typing import Optional, TypeVar, Generic, Type
from contextlib import asynccontextmanager
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

# Type variable for generic entity types
T = TypeVar('T')

logger = logging.getLogger(__name__)


class BaseService:
    """
    Base service class with common patterns.
    
    Features:
    - Async session management
    - Transaction handling
    - Error logging
    - Common validation patterns
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize service with async session.
        
        Args:
            session: Async database session
        """
        self.session = session
        self.logger = logging.getLogger(self.__class__.__name__)
    
    @asynccontextmanager
    async def transaction(self):
        """
        Context manager for handling transactions.
        
        Usage:
            async with self.transaction():
                # Perform multiple operations
                await self.repo1.create(entity1)
                await self.repo2.update(entity2)
                # Automatically commits on success, rolls back on error
        """
        try:
            yield self.session
            await self.session.commit()
        except IntegrityError as e:
            await self.session.rollback()
            self.logger.error(f"Integrity error in transaction: {e}")
            raise ValueError(f"Data integrity violation: {str(e.orig)}")
        except SQLAlchemyError as e:
            await self.session.rollback()
            self.logger.error(f"Database error in transaction: {e}")
            raise
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"Unexpected error in transaction: {e}")
            raise
    
    async def execute_in_transaction(self, func, *args, **kwargs):
        """
        Execute a function within a transaction.
        
        Args:
            func: Async function to execute
            *args: Positional arguments for func
            **kwargs: Keyword arguments for func
            
        Returns:
            Result of func
        """
        async with self.transaction():
            return await func(*args, **kwargs)
    
    def validate_required_fields(self, data: dict, required_fields: list) -> None:
        """
        Validate that required fields are present and not None.
        
        Args:
            data: Dictionary to validate
            required_fields: List of required field names
            
        Raises:
            ValueError: If any required field is missing or None
        """
        missing_fields = []
        for field in required_fields:
            if field not in data or data[field] is None:
                missing_fields.append(field)
        
        if missing_fields:
            raise ValueError(f"Missing required fields: {', '.join(missing_fields)}")
    
    def log_operation(self, operation: str, entity_type: str, entity_id: str = None):
        """
        Log a service operation.
        
        Args:
            operation: Operation name (create, update, delete, etc.)
            entity_type: Type of entity being operated on
            entity_id: Optional entity ID
        """
        if entity_id:
            self.logger.info(f"{operation} {entity_type} with ID: {entity_id}")
        else:
            self.logger.info(f"{operation} {entity_type}")
    
    async def handle_db_error(self, error: Exception, operation: str) -> None:
        """
        Handle database errors with appropriate logging and re-raising.
        
        Args:
            error: The exception that occurred
            operation: Description of the operation that failed
            
        Raises:
            ValueError: For integrity constraint violations
            Exception: Re-raises other exceptions
        """
        if isinstance(error, IntegrityError):
            self.logger.error(f"Integrity error during {operation}: {error}")
            # Parse common constraint violations
            error_msg = str(error.orig).lower()
            if "unique" in error_msg:
                raise ValueError(f"Duplicate value error during {operation}")
            elif "foreign key" in error_msg:
                raise ValueError(f"Referenced entity not found during {operation}")
            elif "not null" in error_msg:
                raise ValueError(f"Required field missing during {operation}")
            else:
                raise ValueError(f"Data constraint violation during {operation}")
        else:
            self.logger.error(f"Unexpected error during {operation}: {error}")
            raise


class CRUDService(BaseService, Generic[T]):
    """
    Generic CRUD service with common operations.
    
    Provides standard CRUD operations with proper error handling and logging.
    """
    
    def __init__(
        self, 
        session: AsyncSession,
        repository_class: Type,
        entity_name: str
    ):
        """
        Initialize CRUD service.
        
        Args:
            session: Async database session
            repository_class: Repository class to use
            entity_name: Name of entity for logging
        """
        super().__init__(session)
        self.repository = repository_class(session)
        self.entity_name = entity_name
    
    async def get_by_id(self, entity_id, **kwargs) -> Optional[T]:
        """
        Get entity by ID.
        
        Args:
            entity_id: Entity ID
            **kwargs: Additional repository options
            
        Returns:
            Entity if found, None otherwise
        """
        self.log_operation("get", self.entity_name, str(entity_id))
        try:
            return await self.repository.get_by_id(entity_id, **kwargs)
        except Exception as e:
            await self.handle_db_error(e, f"fetching {self.entity_name}")
    
    async def list_all(self, skip: int = 0, limit: int = 100, **filters) -> list[T]:
        """
        List entities with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum records to return
            **filters: Additional filters
            
        Returns:
            List of entities
        """
        self.log_operation("list", self.entity_name)
        try:
            if hasattr(self.repository, 'list'):
                return await self.repository.list(skip, limit, filters)
            else:
                return await self.repository.get_all(skip, limit)
        except Exception as e:
            await self.handle_db_error(e, f"listing {self.entity_name}")
    
    async def create(self, data: dict) -> T:
        """
        Create new entity.
        
        Args:
            data: Entity data
            
        Returns:
            Created entity
        """
        self.log_operation("create", self.entity_name)
        try:
            async with self.transaction():
                if hasattr(self.repository, 'create_from_dict'):
                    return await self.repository.create_from_dict(data)
                else:
                    return await self.repository.create(**data)
        except Exception as e:
            await self.handle_db_error(e, f"creating {self.entity_name}")
    
    async def update(self, entity_id, data: dict) -> Optional[T]:
        """
        Update entity.
        
        Args:
            entity_id: Entity ID
            data: Update data
            
        Returns:
            Updated entity if found
        """
        self.log_operation("update", self.entity_name, str(entity_id))
        try:
            async with self.transaction():
                return await self.repository.update(entity_id, data)
        except Exception as e:
            await self.handle_db_error(e, f"updating {self.entity_name}")
    
    async def delete(self, entity_id, soft: bool = True) -> bool:
        """
        Delete entity.
        
        Args:
            entity_id: Entity ID
            soft: Whether to soft delete (default True)
            
        Returns:
            True if deleted, False if not found
        """
        self.log_operation("delete", self.entity_name, str(entity_id))
        try:
            async with self.transaction():
                if soft and hasattr(self.repository, 'soft_delete'):
                    return await self.repository.soft_delete(entity_id)
                else:
                    return await self.repository.delete(entity_id)
        except Exception as e:
            await self.handle_db_error(e, f"deleting {self.entity_name}")
    
    async def count(self, **filters) -> int:
        """
        Count entities with optional filters.
        
        Args:
            **filters: Filter criteria
            
        Returns:
            Count of entities
        """
        self.log_operation("count", self.entity_name)
        try:
            return await self.repository.count(filters if filters else None)
        except Exception as e:
            await self.handle_db_error(e, f"counting {self.entity_name}")
            return 0