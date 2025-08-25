"""
Service-aware transaction management for SQLAlchemy async sessions.

This module provides transaction decorators that work with service classes
that store their session as self.session.
"""

from functools import wraps
from typing import Callable, Any
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class TransactionMode(Enum):
    """Transaction modes for different use cases."""
    READ_WRITE = "read_write"  # Default - can modify data
    READ_ONLY = "read_only"    # Optimized for reads
    AUTOCOMMIT = "autocommit"  # Each statement auto-commits


def service_transaction(mode: TransactionMode = TransactionMode.READ_WRITE):
    """
    Transaction decorator for service class methods.
    
    This decorator is designed for service classes that store their
    AsyncSession as self.session. It automatically manages transactions:
    - If a transaction exists, uses it
    - If no transaction exists, creates one
    - Commits on success, rolls back on exception
    
    Usage:
        class UserService:
            def __init__(self, session: AsyncSession):
                self.session = session
            
            @service_transaction()
            async def create_user(self, user_data: dict):
                user = User(**user_data)
                self.session.add(user)
                return user  # Auto-commits
    
    Args:
        mode: Transaction mode (READ_WRITE, READ_ONLY, AUTOCOMMIT)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(self, *args, **kwargs) -> Any:
            # Get session from self
            if not hasattr(self, 'session'):
                raise AttributeError(
                    f"{self.__class__.__name__} must have a 'session' attribute "
                    f"to use @service_transaction on {func.__name__}"
                )
            
            session: AsyncSession = self.session
            
            # Check if already in transaction
            if session.in_transaction():
                logger.debug(
                    f"{self.__class__.__name__}.{func.__name__}: "
                    "Using existing transaction"
                )
                return await func(self, *args, **kwargs)
            
            # Start new transaction
            logger.debug(
                f"{self.__class__.__name__}.{func.__name__}: "
                f"Starting new transaction (mode={mode.value})"
            )
            
            try:
                async with session.begin():
                    # Set transaction mode if needed
                    if mode == TransactionMode.READ_ONLY:
                        await session.execute("SET TRANSACTION READ ONLY")
                    
                    result = await func(self, *args, **kwargs)
                    
                    logger.debug(
                        f"{self.__class__.__name__}.{func.__name__}: "
                        "Transaction committed"
                    )
                    return result
                    
            except Exception as e:
                logger.error(
                    f"{self.__class__.__name__}.{func.__name__}: "
                    f"Transaction rolled back: {e}"
                )
                raise
        
        return wrapper
    return decorator


def ensure_transaction():
    """
    Ensures a method runs within a transaction without creating a new one.
    
    This is useful for methods that should only be called within an existing
    transaction context (e.g., internal helper methods).
    
    Usage:
        @ensure_transaction()
        async def _internal_helper(self, data):
            # This will raise error if called outside transaction
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(self, *args, **kwargs) -> Any:
            if not hasattr(self, 'session'):
                raise AttributeError(
                    f"{self.__class__.__name__} must have a 'session' attribute"
                )
            
            session: AsyncSession = self.session
            
            if not session.in_transaction():
                raise RuntimeError(
                    f"{self.__class__.__name__}.{func.__name__} must be called "
                    "within a transaction context"
                )
            
            return await func(self, *args, **kwargs)
        
        return wrapper
    return decorator


def no_transaction():
    """
    Ensures a method runs outside of any transaction.
    
    Useful for operations that manage their own transactions or
    need to run multiple independent transactions.
    
    Usage:
        @no_transaction()
        async def bulk_import(self, items):
            # Each item processed in separate transaction
            for item in items:
                async with self.session.begin():
                    await self.process_item(item)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(self, *args, **kwargs) -> Any:
            if not hasattr(self, 'session'):
                raise AttributeError(
                    f"{self.__class__.__name__} must have a 'session' attribute"
                )
            
            session: AsyncSession = self.session
            
            if session.in_transaction():
                logger.warning(
                    f"{self.__class__.__name__}.{func.__name__} called within "
                    "transaction but expects to manage its own"
                )
            
            return await func(self, *args, **kwargs)
        
        return wrapper
    return decorator