"""
Production-ready database utilities for session and transaction management.

Provides robust patterns for session lifecycle, transactions, and error handling.
"""

from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Callable, Optional, TypeVar
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError
import asyncio
from functools import wraps

from core_platform.utils.logging import get_logger, log_timing
from core_platform.exceptions.business import (
    DatabaseException,
    TransactionException,
    DuplicateResourceException
)

T = TypeVar('T')
logger = get_logger(__name__)


class SessionManager:
    """
    Manages database session lifecycle with proper error handling and logging.
    
    Best Practices:
    1. Always use context managers for sessions
    2. Explicit commit/rollback
    3. Proper error logging
    4. Connection pool management
    """
    
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory
    
    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Get a database session with proper lifecycle management.
        
        Usage:
            async with session_manager.get_session() as session:
                # Do work with session
                await session.commit()  # Explicit commit
        """
        session: Optional[AsyncSession] = None
        try:
            session = self.session_factory()
            logger.debug("Database session created", extra={'session_id': id(session)})
            
            yield session
            
            # Note: Caller must explicitly commit or rollback
            # This is intentional for clarity and control
            
        except Exception as e:
            logger.error(f"Session error: {str(e)}", extra={'session_id': id(session) if session else None})
            if session and session.in_transaction():
                await session.rollback()
                logger.info("Transaction rolled back due to error")
            raise
        finally:
            if session:
                await session.close()
                logger.debug("Database session closed", extra={'session_id': id(session)})


class TransactionManager:
    """
    Manages database transactions with automatic rollback and retry logic.
    
    Best Practices:
    1. Clear transaction boundaries
    2. Automatic rollback on errors
    3. Retry logic for transient failures
    4. Proper logging of transaction lifecycle
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    @asynccontextmanager
    @log_timing("database_transaction")
    async def transaction(self, name: str = "unnamed"):
        """
        Execute a database transaction with automatic rollback.
        
        Usage:
            async with transaction_manager.transaction("create_account"):
                # Do work
                # Auto-commits on success, auto-rollbacks on error
        """
        transaction_id = id(self.session)
        logger.info(f"Starting transaction: {name}", extra={'transaction_id': transaction_id})
        
        try:
            # Start transaction if not already in one
            if not self.session.in_transaction():
                async with self.session.begin():
                    yield self.session
                    # Auto-commit happens here on successful exit
                    logger.info(f"Transaction committed: {name}", extra={'transaction_id': transaction_id})
            else:
                # Nested transaction - use savepoint
                async with self.session.begin_nested():
                    yield self.session
                    logger.info(f"Savepoint committed: {name}", extra={'transaction_id': transaction_id})
                    
        except IntegrityError as e:
            logger.warning(f"Integrity error in transaction {name}: {str(e)}", extra={'transaction_id': transaction_id})
            await self.session.rollback()
            
            # Convert to business exception with context
            if "duplicate key" in str(e).lower() or "unique constraint" in str(e).lower():
                raise DuplicateResourceException(f"Duplicate resource in {name}: {str(e.orig)}")
            raise DatabaseException(f"Database constraint violation in {name}: {str(e)}")
            
        except OperationalError as e:
            logger.error(f"Operational error in transaction {name}: {str(e)}", extra={'transaction_id': transaction_id})
            await self.session.rollback()
            raise TransactionException(f"Database operational error in {name}: {str(e)}")
            
        except Exception as e:
            logger.error(f"Transaction failed: {name}", extra={'transaction_id': transaction_id, 'error': str(e)})
            if self.session.in_transaction():
                await self.session.rollback()
                logger.info(f"Transaction rolled back: {name}", extra={'transaction_id': transaction_id})
            raise


def with_retry(max_attempts: int = 3, delay: float = 0.5):
    """
    Decorator for retrying database operations on transient failures.
    
    Usage:
        @with_retry(max_attempts=3)
        async def create_user(...):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            
            for attempt in range(max_attempts):
                try:
                    if attempt > 0:
                        logger.info(f"Retrying operation {func.__name__} (attempt {attempt + 1}/{max_attempts})")
                        await asyncio.sleep(delay * (2 ** (attempt - 1)))  # Exponential backoff
                    
                    return await func(*args, **kwargs)
                    
                except OperationalError as e:
                    last_exception = e
                    if "connection" in str(e).lower() or "timeout" in str(e).lower():
                        logger.warning(f"Transient error in {func.__name__}: {str(e)}")
                        continue
                    raise
                    
                except Exception as e:
                    # Don't retry non-transient errors
                    raise
            
            logger.error(f"Max retry attempts reached for {func.__name__}")
            raise last_exception
        
        return wrapper
    return decorator


class DatabaseContext:
    """
    Context manager for complete database operation with session and transaction.
    
    Usage:
        async with DatabaseContext(session_factory) as ctx:
            # ctx.session is available
            # ctx.transaction() for transactions
            result = await repository.create(...)
            await ctx.commit()
    """
    
    def __init__(self, session_factory, transaction_name: str = "operation"):
        self.session_factory = session_factory
        self.transaction_name = transaction_name
        self.session: Optional[AsyncSession] = None
        self._transaction_manager: Optional[TransactionManager] = None
    
    async def __aenter__(self) -> Any:
        self.session = self.session_factory()
        self._transaction_manager = TransactionManager(self.session)
        logger.debug(f"Database context entered: {self.transaction_name}")
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        try:
            if exc_type:
                if self.session and self.session.in_transaction():
                    await self.session.rollback()
                    logger.info(f"Rolled back due to exception: {exc_type.__name__}")
            # Note: Caller must explicitly commit if needed
        finally:
            if self.session:
                await self.session.close()
                logger.debug(f"Database context exited: {self.transaction_name}")
    
    async def commit(self) -> None:
        """Explicitly commit the session."""
        if self.session:
            await self.session.commit()
            logger.info(f"Session committed: {self.transaction_name}")
    
    async def rollback(self) -> None:
        """Explicitly rollback the session."""
        if self.session:
            await self.session.rollback()
            logger.info(f"Session rolled back: {self.transaction_name}")
    
    def transaction(self, name: Optional[str] = None):
        """Get a transaction context."""
        if not self._transaction_manager:
            raise RuntimeError("Database context not initialized")
        return self._transaction_manager.transaction(name or self.transaction_name)


# Usage example for best practices:
"""
# In Service Layer:
async def create_account_with_admin(...):
    async with DatabaseContext(session_factory, "create_account") as ctx:
        try:
            async with ctx.transaction("create_entities"):
                account = await account_repo.create(ctx.session, ...)
                user = await user_repo.create(ctx.session, ...)
                # More operations...
            
            await ctx.commit()  # Explicit commit
            logger.info(f"Account created: {account.id}")
            return account
            
        except DuplicateResourceException as e:
            logger.warning(f"Duplicate resource: {e}")
            raise
        except Exception as e:
            logger.error(f"Failed to create account: {e}")
            raise
"""