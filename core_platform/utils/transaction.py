"""
Simple transaction handling framework for database operations.

Provides decorators and context managers for automatic transaction management.
"""

from contextlib import asynccontextmanager
from functools import wraps
from typing import Any, Callable, Dict, Optional, TypeVar
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError, IntegrityError

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar('T')


class TransactionMode(Enum):
    """Transaction modes for different use cases."""
    READ_WRITE = "read_write"  # Default - can modify data
    READ_ONLY = "read_only"    # Optimized for reads
    AUTOCOMMIT = "autocommit"  # Each statement auto-commits


class Transactional:
    """
    Simple transaction handling with automatic commit/rollback.
    
    Usage as decorator:
        @Transactional()
        async def create_user(session: AsyncSession, data: Dict[str, Any]):
            user = User(**data)
            session.add(user)
            # Auto-commits on success, auto-rollbacks on error
            return user
    
    Usage as context manager:
        async with Transactional(session) as txn:
            user = await create_user(txn.session, data)
            # Auto-commits on success
    """
    
    def __init__(self, session: Optional[AsyncSession] = None, mode: TransactionMode = TransactionMode.READ_WRITE):
        self.session = session
        self.mode = mode
        self._in_transaction = False
    
    def __call__(self, func: Callable) -> Callable:
        """Use as decorator for automatic transaction handling."""
        
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Find session in arguments
            session = self._find_session(args, kwargs)
            if not session:
                raise ValueError(f"No session found in arguments for {func.__name__}")
            
            # Handle transaction
            if session.in_transaction():
                # Already in transaction, just execute
                logger.debug(f"Executing {func.__name__} in existing transaction")
                return await func(*args, **kwargs)
            else:
                # Start new transaction
                logger.debug(f"Starting transaction for {func.__name__}")
                async with session.begin():
                    try:
                        result = await func(*args, **kwargs)
                        logger.debug(f"Transaction committed for {func.__name__}")
                        return result
                    except Exception as e:
                        logger.error(f"Transaction rolled back for {func.__name__}: {e}")
                        raise
        
        return wrapper
    
    async def __aenter__(self) -> Any:
        """Use as async context manager."""
        if not self.session:
            raise ValueError("Session required for context manager usage")
        
        if self.mode == TransactionMode.READ_ONLY:
            await self.session.execute("SET TRANSACTION READ ONLY")
        
        if not self.session.in_transaction():
            await self.session.begin()
            self._in_transaction = True
            logger.debug("Transaction started")
        
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Handle transaction completion."""
        if self._in_transaction:
            if exc_type:
                await self.session.rollback()
                logger.debug(f"Transaction rolled back due to {exc_type.__name__}")
            else:
                await self.session.commit()
                logger.debug("Transaction committed")
    
    def _find_session(self, args, kwargs) -> Optional[AsyncSession]:
        """Find AsyncSession in function arguments."""
        # Check kwargs first
        if 'session' in kwargs:
            return kwargs['session']
        
        # Check args
        for arg in args:
            if isinstance(arg, AsyncSession):
                return arg
        
        return None


def transactional(mode: TransactionMode = TransactionMode.READ_WRITE):
    """
    Decorator for automatic transaction management.
    
    Usage:
        @transactional()
        async def create_account(session: AsyncSession, data: Dict[str, Any]):
            account = Account(**data)
            session.add(account)
            return account  # Auto-commits
    
        @transactional(mode=TransactionMode.READ_ONLY)
        async def get_accounts(session: AsyncSession):
            return await session.execute(select(Account))
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Find session
            session = None
            
            # First check if it's passed as an argument
            for arg in args:
                if isinstance(arg, AsyncSession):
                    session = arg
                    break
            
            # Check kwargs for 'session'
            if not session and 'session' in kwargs:
                session = kwargs['session']
            
            # Check if first arg is self and has session attribute (for service methods)
            if not session and args and hasattr(args[0], 'session'):
                session = args[0].session
            
            if not session:
                raise ValueError(f"No AsyncSession found for {func.__name__}")
            
            # Execute with transaction
            async with Transactional(session, mode):
                return await func(*args, **kwargs)
        
        return wrapper
    return decorator


class UnitOfWork:
    """
    Unit of Work pattern for coordinating multiple repository operations.
    
    Usage:
        async with UnitOfWork(session_factory) as uow:
            account = await uow.accounts.create(data)
            user = await uow.users.create(user_data)
            await uow.commit()  # Commits all changes
    """
    
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory
        self.session: Optional[AsyncSession] = None
        self._repositories = {}
    
    async def __aenter__(self) -> Any:
        """Start unit of work."""
        self.session = self.session_factory()
        logger.debug("Unit of work started")
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Complete unit of work."""
        try:
            if exc_type:
                await self.rollback()
            # Note: Caller must explicitly commit
        finally:
            if self.session:
                await self.session.close()
                logger.debug("Unit of work completed")
    
    async def commit(self) -> None:
        """Commit all changes."""
        if self.session:
            await self.session.commit()
            logger.info("Unit of work committed")
    
    async def rollback(self) -> None:
        """Rollback all changes."""
        if self.session:
            await self.session.rollback()
            logger.info("Unit of work rolled back")
    
    def __getattr__(self, name: str) -> Any:
        """
        Lazy-load repositories.
        
        Example: uow.accounts returns AccountRepository(session)
        """
        if name not in self._repositories:
            # Dynamically import and create repository
            repo_class = self._get_repository_class(name)
            if repo_class:
                self._repositories[name] = repo_class(self.session)
            else:
                raise AttributeError(f"Repository {name} not found")
        
        return self._repositories[name]
    
    def _get_repository_class(self, name: str) -> None:
        """Get repository class by name."""
        # This is a simple mapping - could be more dynamic
        mapping = {
            'accounts': 'AccountRepository',
            'users': 'UserRepository',
            'workspaces': 'WorkspaceRepository',
        }
        
        class_name = mapping.get(name)
        if class_name:
            # Import dynamically
            from core_platform.repositories import account_repository, user_repository, workspace_repository
            
            if name == 'accounts':
                return account_repository.AccountRepository
            elif name == 'users':
                return user_repository.UserRepository
            elif name == 'workspaces':
                return workspace_repository.WorkspaceRepository
        
        return None


@asynccontextmanager
async def transaction(session: AsyncSession, name: str = "transaction"):
    """
    Simple context manager for transactions.
    
    Usage:
        async with transaction(session, "create_account"):
            account = Account(**data)
            session.add(account)
            # Auto-commits on success, auto-rollbacks on error
    """
    logger.debug(f"Starting {name}")
    
    try:
        async with session.begin():
            yield session
        logger.debug(f"Committed {name}")
    except Exception as e:
        logger.error(f"Rolled back {name}: {e}")
        raise


@asynccontextmanager
async def savepoint(session: AsyncSession, name: str = "savepoint"):
    """
    Create a savepoint for nested transactions.
    
    Usage:
        async with transaction(session):
            # Main transaction
            await create_account(session)
            
            async with savepoint(session, "optional_operation"):
                # This can fail without affecting main transaction
                await optional_operation(session)
    """
    logger.debug(f"Creating savepoint: {name}")
    
    try:
        async with session.begin_nested():
            yield session
        logger.debug(f"Savepoint committed: {name}")
    except Exception as e:
        logger.warning(f"Savepoint rolled back: {name}: {e}")
        raise


def requires_transaction(func: Callable) -> Callable:
    """
    Ensures function is called within a transaction.
    
    Usage:
        @requires_transaction
        async def critical_operation(session: AsyncSession):
            if not session.in_transaction():
                raise RuntimeError("Not in transaction!")
            # ... do work
    """
    @wraps(func)
    async def wrapper(*args, **kwargs) -> Any:
        # Find session
        session = None
        for arg in args:
            if isinstance(arg, AsyncSession):
                session = arg
                break
        
        if not session and 'session' in kwargs:
            session = kwargs['session']
        
        if not session:
            raise ValueError(f"No session found for {func.__name__}")
        
        if not session.in_transaction():
            raise RuntimeError(f"{func.__name__} must be called within a transaction")
        
        return await func(*args, **kwargs)
    
    return wrapper


class TransactionScope:
    """
    Explicit transaction scope management.
    
    Usage:
        scope = TransactionScope(session)
        await scope.begin()
        try:
            await do_work(session)
            await scope.commit()
        except Exception:
            await scope.rollback()
            raise
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._transaction = None
    
    async def begin(self) -> None:
        """Start transaction."""
        if not self.session.in_transaction():
            self._transaction = await self.session.begin()
            logger.debug("Transaction scope started")
    
    async def commit(self) -> None:
        """Commit transaction."""
        if self._transaction:
            await self.session.commit()
            logger.debug("Transaction scope committed")
            self._transaction = None
    
    async def rollback(self) -> None:
        """Rollback transaction."""
        if self._transaction:
            await self.session.rollback()
            logger.debug("Transaction scope rolled back")
            self._transaction = None


# Convenience functions

async def execute_in_transaction(
    session: AsyncSession,
    func: Callable,
    *args,
    **kwargs
) -> Any:
    """
    Execute a function within a transaction.
    
    Usage:
        result = await execute_in_transaction(
            session,
            create_account,
            account_data
        )
    """
    async with transaction(session, func.__name__):
        return await func(session, *args, **kwargs)


async def execute_read_only(
    session: AsyncSession,
    func: Callable,
    *args,
    **kwargs
) -> Any:
    """
    Execute a read-only operation.
    
    Usage:
        accounts = await execute_read_only(
            session,
            get_all_accounts
        )
    """
    await session.execute("SET TRANSACTION READ ONLY")
    return await func(session, *args, **kwargs)


# Service-aware transaction decorators
# (Consolidated from service_transaction.py)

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
            async def create_user(self, user_data: Dict[str, Any]):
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