"""
Transaction Management Dependency

Provides centralized transaction handling for API endpoints.
Removes session management complexity from routers.
"""

from typing import AsyncGenerator, Optional, Callable, Any, Dict
from contextlib import asynccontextmanager
import logging

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, DataError, OperationalError

from core_platform.db.async_session import get_async_session
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class TransactionManager:
    """
    Centralized transaction management for API operations.
    
    Features:
    - Automatic transaction handling
    - Consistent error handling
    - Rollback on failure
    - Proper session cleanup
    """
    
    def __init__(self, session: AsyncSession = Depends(get_async_session)):
        self.session = session
        self._in_transaction = False
    
    @asynccontextmanager
    async def transaction(self, operation_name: str = "operation"):
        """
        Create a transaction context.
        
        Usage:
            async with transaction_manager.transaction("create_proposal"):
                # All database operations here are in a transaction
                result = await service.create_proposal(...)
                return result
        """
        if self.session.in_transaction():
            # Already in a transaction, just yield the session
            logger.debug(f"Using existing transaction for {operation_name}")
            yield self.session
        else:
            # Start a new transaction
            logger.debug(f"Starting new transaction for {operation_name}")
            async with self.session.begin():
                try:
                    yield self.session
                    logger.debug(f"Transaction {operation_name} will commit")
                except Exception as e:
                    logger.error(f"Transaction {operation_name} will rollback: {e}")
                    raise
    
    async def execute_in_transaction(
        self,
        operation: Callable,
        operation_name: str = "operation",
        *args,
        **kwargs
    ) -> Any:
        """
        Execute an operation within a transaction.
        
        Args:
            operation: Async function to execute
            operation_name: Name for logging
            *args, **kwargs: Arguments for the operation
            
        Returns:
            Result from the operation
            
        Raises:
            HTTPException with appropriate error messages
        """
        try:
            async with self.transaction(operation_name):
                result = await operation(*args, **kwargs)
                return result
                
        except IntegrityError as e:
            logger.error(f"Integrity error in {operation_name}: {e}")
            error_msg = self._get_integrity_error_message(str(e))
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": error_msg,
                    "code": "INTEGRITY_ERROR",
                    "operation": operation_name
                }
            )
            
        except DataError as e:
            logger.error(f"Data error in {operation_name}: {e}")
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Invalid data format or type",
                    "code": "DATA_ERROR",
                    "operation": operation_name
                }
            )
            
        except OperationalError as e:
            logger.error(f"Operational error in {operation_name}: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "message": "Database temporarily unavailable. Please try again.",
                    "code": "DATABASE_ERROR",
                    "operation": operation_name
                }
            )
            
        except HTTPException:
            # Re-raise HTTP exceptions as-is
            raise
            
        except Exception as e:
            logger.error(f"Unexpected error in {operation_name}: {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": "An unexpected error occurred. Please try again.",
                    "code": "INTERNAL_ERROR",
                    "operation": operation_name
                }
            )
    
    def _get_integrity_error_message(self, error_str: str) -> str:
        """Convert database integrity errors to user-friendly messages."""
        error_lower = error_str.lower()
        
        if "duplicate" in error_lower or "unique" in error_lower:
            if "email" in error_lower:
                return "This email address is already registered."
            elif "name" in error_lower:
                return "This name is already in use."
            elif "proposal_no" in error_lower:
                return "This proposal number already exists."
            else:
                return "A record with these details already exists."
                
        elif "foreign key" in error_lower:
            if "department" in error_lower:
                return "The selected department does not exist."
            elif "workspace" in error_lower:
                return "The selected workspace does not exist."
            elif "user" in error_lower:
                return "The specified user does not exist."
            else:
                return "One or more selected references are invalid."
                
        elif "not null" in error_lower or "cannot be null" in error_lower:
            return "Required information is missing. Please fill in all required fields."
            
        elif "check constraint" in error_lower:
            if "amount" in error_lower or "budget" in error_lower:
                return "Amount must be a positive value."
            else:
                return "One or more values do not meet the requirements."
                
        return "Unable to save due to data constraints. Please check your input."


class TransactionContext:
    """
    Context manager for complex multi-step transactions.
    
    Usage in routers:
        @router.post("/complex-operation")
        async def complex_operation(
            tx_context: TransactionContext = Depends()
        ):
            async with tx_context.atomic("complex_operation"):
                # Step 1
                result1 = await service1.operation(tx_context.session)
                
                # Step 2 
                result2 = await service2.operation(tx_context.session)
                
                # Both succeed or both rollback
                return {"step1": result1, "step2": result2}
    """
    
    def __init__(self, session: AsyncSession = Depends(get_async_session)):
        self.session = session
        self.manager = TransactionManager(session)
    
    @asynccontextmanager
    async def atomic(self, operation_name: str = "operation"):
        """Create an atomic transaction context."""
        async with self.manager.transaction(operation_name):
            yield self
    
    async def execute(self, operation: Callable, *args, **kwargs) -> Any:
        """Execute an operation in the current transaction context."""
        return await operation(*args, **kwargs)


def get_transaction_manager(
    session: AsyncSession = Depends(get_async_session)
) -> TransactionManager:
    """Dependency to get a transaction manager."""
    return TransactionManager(session)


def get_transaction_context(
    session: AsyncSession = Depends(get_async_session)
) -> TransactionContext:
    """Dependency to get a transaction context."""
    return TransactionContext(session)


# Convenience decorators for common patterns
def transactional(operation_name: Optional[str] = None):
    """
    Decorator to make an endpoint transactional.
    
    Usage:
        @router.post("/create")
        @transactional("create_resource")
        async def create_resource(
            data: dict,
            tx_manager: TransactionManager = Depends(get_transaction_manager)
        ):
            return await tx_manager.execute_in_transaction(
                service.create,
                "create_resource",
                data
            )
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Extract transaction manager from kwargs
            tx_manager = kwargs.get('tx_manager')
            if not tx_manager:
                # If not provided, create one
                session = kwargs.get('session')
                if session:
                    tx_manager = TransactionManager(session)
                else:
                    raise ValueError("No transaction manager or session provided")
            
            op_name = operation_name or func.__name__
            return await tx_manager.execute_in_transaction(
                func,
                op_name,
                *args,
                **kwargs
            )
        return wrapper
    return decorator