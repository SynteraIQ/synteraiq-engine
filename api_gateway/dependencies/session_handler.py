"""
Session Handler - Advanced database session management

Provides comprehensive session handling with:
- Connection pooling management
- Read/write splitting
- Session lifecycle management
- Transaction isolation levels
- Connection health checks
- Automatic retry logic
- Session metrics
"""

from typing import Any, Dict, Optional, AsyncGenerator, Callable, List
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from enum import Enum
import asyncio
import logging

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession, AsyncEngine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text, select, event
from sqlalchemy.exc import (
    SQLAlchemyError,
    DBAPIError,
    OperationalError,
    TimeoutError,
    InterfaceError
)
from sqlalchemy.sql import func
from sqlalchemy.pool import Pool

from core_platform.db.async_session import get_async_session, async_engine
from core_platform.utils.logging import get_logger
from api_gateway.dependencies.common import get_request_id

logger = get_logger(__name__)


class IsolationLevel(Enum):
    """Database transaction isolation levels."""
    READ_UNCOMMITTED = "READ UNCOMMITTED"
    READ_COMMITTED = "READ COMMITTED"
    REPEATABLE_READ = "REPEATABLE READ"
    SERIALIZABLE = "SERIALIZABLE"
    AUTOCOMMIT = "AUTOCOMMIT"


class SessionMode(Enum):
    """Session operation modes."""
    READ_WRITE = "read_write"
    READ_ONLY = "read_only"
    OPTIMISTIC = "optimistic"  # With version checking
    PESSIMISTIC = "pessimistic"  # With row locking


class SessionMetrics:
    """Tracks session and connection metrics."""
    
    def __init__(self):
        self.active_sessions = 0
        self.total_sessions = 0
        self.failed_sessions = 0
        self.total_queries = 0
        self.slow_queries = 0
        self.connection_errors = 0
        self.last_reset = datetime.now()
    
    def record_session_start(self):
        self.active_sessions += 1
        self.total_sessions += 1
    
    def record_session_end(self, failed: bool = False):
        self.active_sessions -= 1
        if failed:
            self.failed_sessions += 1
    
    def record_query(self, duration_ms: float, slow_threshold_ms: float = 1000):
        self.total_queries += 1
        if duration_ms > slow_threshold_ms:
            self.slow_queries += 1
    
    def record_connection_error(self):
        self.connection_errors += 1
    
    def get_stats(self) -> Dict[str, Any]:
        uptime = (datetime.now() - self.last_reset).total_seconds()
        return {
            "active_sessions": self.active_sessions,
            "total_sessions": self.total_sessions,
            "failed_sessions": self.failed_sessions,
            "success_rate": (
                (self.total_sessions - self.failed_sessions) / max(self.total_sessions, 1) * 100
            ),
            "total_queries": self.total_queries,
            "slow_queries": self.slow_queries,
            "connection_errors": self.connection_errors,
            "uptime_seconds": uptime
        }
    
    def reset(self):
        """Reset metrics (keep active_sessions)."""
        active = self.active_sessions
        self.__init__()
        self.active_sessions = active


# Global metrics instance
session_metrics = SessionMetrics()


class SessionHandler:
    """
    Advanced session handler with lifecycle management and monitoring.
    
    Features:
    - Automatic session lifecycle management
    - Connection health checks
    - Retry logic for transient failures
    - Session-level caching
    - Query logging and metrics
    - Read/write splitting support
    """
    
    def __init__(
        self,
        session: AsyncSession = Depends(get_async_session),
        request_id: str = Depends(get_request_id),
        mode: SessionMode = SessionMode.READ_WRITE,
        isolation_level: Optional[IsolationLevel] = None,
        auto_commit: bool = True,
        auto_flush: bool = True,
        expire_on_commit: bool = False
    ):
        self.session = session
        self.request_id = request_id
        self.mode = mode
        self.isolation_level = isolation_level
        self.auto_commit = auto_commit
        self.auto_flush = auto_flush
        self.expire_on_commit = expire_on_commit
        self.logger = logger
        self._query_count = 0
        self._start_time = datetime.now()
        self._cache: Dict[str, Any] = {}
        
        # Configure session
        self._configure_session()
        
        # Record metrics
        session_metrics.record_session_start()
    
    def _configure_session(self):
        """Configure session based on mode and settings."""
        # Set autoflush
        self.session.autoflush = self.auto_flush
        
        # Set expire_on_commit
        self.session.expire_on_commit = self.expire_on_commit
        
        # Set isolation level if specified
        if self.isolation_level:
            asyncio.create_task(self._set_isolation_level())
        
        # Set read-only mode if specified
        if self.mode == SessionMode.READ_ONLY:
            asyncio.create_task(self._set_read_only())
    
    async def _set_isolation_level(self):
        """Set transaction isolation level."""
        try:
            await self.session.execute(
                text(f"SET TRANSACTION ISOLATION LEVEL {self.isolation_level.value}")
            )
            self.logger.debug(f"Set isolation level: {self.isolation_level.value}")
        except Exception as e:
            self.logger.warning(f"Failed to set isolation level: {e}")
    
    async def _set_read_only(self):
        """Set session to read-only mode."""
        try:
            await self.session.execute(text("SET TRANSACTION READ ONLY"))
            self.logger.debug("Set session to read-only mode")
        except Exception as e:
            self.logger.warning(f"Failed to set read-only mode: {e}")
    
    async def health_check(self) -> bool:
        """
        Check if database connection is healthy.
        
        Returns:
            True if connection is healthy, False otherwise
        """
        try:
            result = await self.session.execute(text("SELECT 1"))
            return result.scalar() == 1
        except Exception as e:
            self.logger.error(f"Health check failed: {e}")
            session_metrics.record_connection_error()
            return False
    
    async def execute_with_retry(
        self,
        operation: Callable,
        max_retries: int = 3,
        retry_delay: float = 0.5,
        **kwargs
    ) -> Any:
        """
        Execute an operation with automatic retry on transient failures.
        
        Args:
            operation: Async function to execute
            max_retries: Maximum number of retries
            retry_delay: Delay between retries in seconds
            **kwargs: Arguments for the operation
            
        Returns:
            Result from the operation
        """
        last_error = None
        
        for attempt in range(max_retries):
            try:
                return await operation(**kwargs)
                
            except (OperationalError, TimeoutError, InterfaceError) as e:
                last_error = e
                self.logger.warning(
                    f"Transient error on attempt {attempt + 1}/{max_retries}: {e}"
                )
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay * (attempt + 1))
                    
                    # Check connection health
                    if not await self.health_check():
                        # Try to reconnect
                        await self.reconnect()
                
            except Exception as e:
                # Non-transient error, don't retry
                raise
        
        # All retries exhausted
        session_metrics.record_connection_error()
        raise last_error
    
    async def reconnect(self):
        """Attempt to reconnect the session."""
        try:
            await self.session.close()
            self.session = AsyncSession(bind=async_engine)
            self._configure_session()
            self.logger.info("Session reconnected successfully")
        except Exception as e:
            self.logger.error(f"Failed to reconnect session: {e}")
            raise
    
    @asynccontextmanager
    async def transaction(self, savepoint: bool = False):
        """
        Create a transaction context.
        
        Args:
            savepoint: Use savepoint for nested transactions
            
        Yields:
            The session object
        """
        if savepoint and self.session.in_transaction():
            # Use savepoint for nested transaction
            async with self.session.begin_nested():
                yield self.session
        else:
            # Regular transaction
            async with self.session.begin():
                yield self.session
    
    async def bulk_insert(self, objects: List[Any], batch_size: int = 1000):
        """
        Efficiently insert multiple objects.
        
        Args:
            objects: List of ORM objects to insert
            batch_size: Number of objects per batch
        """
        for i in range(0, len(objects), batch_size):
            batch = objects[i:i + batch_size]
            self.session.add_all(batch)
            
            if i + batch_size < len(objects):
                # Flush intermediate batches
                await self.session.flush()
        
        if self.auto_commit:
            await self.session.commit()
    
    async def bulk_update(self, mappings: List[Dict[str, Any]], model_class: type):
        """
        Efficiently update multiple records.
        
        Args:
            mappings: List of dictionaries with updates
            model_class: SQLAlchemy model class
        """
        await self.session.execute(
            model_class.__table__.update(),
            mappings
        )
        
        if self.auto_commit:
            await self.session.commit()
    
    def enable_query_cache(self, key: str, value: Any):
        """Cache a query result for this session."""
        self._cache[key] = value
    
    def get_cached_query(self, key: str) -> Optional[Any]:
        """Get a cached query result."""
        return self._cache.get(key)
    
    def clear_cache(self):
        """Clear session-level cache."""
        self._cache.clear()
    
    async def execute_raw(self, query: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """
        Execute raw SQL with parameter binding.
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            Query result
        """
        start_time = datetime.now()
        
        try:
            result = await self.session.execute(text(query), params or {})
            duration_ms = (datetime.now() - start_time).total_seconds() * 1000
            
            self._query_count += 1
            session_metrics.record_query(duration_ms)
            
            self.logger.debug(
                f"Query executed in {duration_ms:.2f}ms",
                extra={
                    "request_id": self.request_id,
                    "query_num": self._query_count,
                    "duration_ms": duration_ms
                }
            )
            
            return result
            
        except Exception as e:
            self.logger.error(f"Query failed: {e}", extra={"query": query[:200]})
            raise
    
    async def get_connection_pool_status(self) -> Dict[str, Any]:
        """Get current connection pool statistics."""
        pool = async_engine.pool
        
        return {
            "size": pool.size(),
            "checked_in": pool.checkedin(),
            "checked_out": pool.checkedout(),
            "total": pool.total(),
            "overflow": pool.overflow()
        }
    
    def get_session_stats(self) -> Dict[str, Any]:
        """Get statistics for this session."""
        duration = (datetime.now() - self._start_time).total_seconds()
        
        return {
            "request_id": self.request_id,
            "mode": self.mode.value,
            "duration_seconds": duration,
            "query_count": self._query_count,
            "cache_size": len(self._cache),
            "is_active": self.session.is_active,
            "in_transaction": self.session.in_transaction(),
            "dirty_objects": len(self.session.dirty),
            "new_objects": len(self.session.new),
            "deleted_objects": len(self.session.deleted)
        }
    
    async def cleanup(self):
        """Clean up session resources."""
        try:
            # Clear cache
            self.clear_cache()
            
            # Expunge all objects
            self.session.expunge_all()
            
            # Close session
            await self.session.close()
            
            # Record metrics
            session_metrics.record_session_end(failed=False)
            
            # Log session stats
            stats = self.get_session_stats()
            if stats["query_count"] > 0:
                self.logger.info(
                    f"Session completed: {stats['query_count']} queries in {stats['duration_seconds']:.2f}s",
                    extra=stats
                )
                
        except Exception as e:
            session_metrics.record_session_end(failed=True)
            self.logger.error(f"Session cleanup failed: {e}")
    
    def __del__(self):
        """Ensure cleanup on deletion."""
        try:
            asyncio.create_task(self.cleanup())
        except:
            pass


class ReadWriteSplitHandler:
    """
    Handler for read/write splitting across multiple database connections.
    
    Useful for scaling read operations with read replicas.
    """
    
    def __init__(
        self,
        write_session: AsyncSession = Depends(get_async_session),
        read_session: Optional[AsyncSession] = None,
        request_id: str = Depends(get_request_id)
    ):
        self.write_session = write_session
        self.read_session = read_session or write_session  # Fallback to write if no read replica
        self.request_id = request_id
        self.logger = logger
    
    def get_session(self, for_write: bool = False) -> AsyncSession:
        """
        Get appropriate session based on operation type.
        
        Args:
            for_write: True for write operations, False for read
            
        Returns:
            Appropriate session
        """
        if for_write:
            self.logger.debug("Using write session")
            return self.write_session
        else:
            self.logger.debug("Using read session")
            return self.read_session
    
    async def execute_read(self, operation: Callable, **kwargs) -> Any:
        """Execute a read operation on read replica."""
        session = self.get_session(for_write=False)
        return await operation(session, **kwargs)
    
    async def execute_write(self, operation: Callable, **kwargs) -> Any:
        """Execute a write operation on primary database."""
        session = self.get_session(for_write=True)
        return await operation(session, **kwargs)


class SessionPoolManager:
    """
    Manages session pool and provides pool-level operations.
    """
    
    @staticmethod
    async def get_pool_status() -> Dict[str, Any]:
        """Get connection pool status."""
        pool = async_engine.pool
        
        return {
            "size": pool.size(),
            "checked_in": pool.checkedin(),
            "checked_out": pool.checkedout(),
            "total": pool.total(),
            "overflow": pool.overflow(),
            "metrics": session_metrics.get_stats()
        }
    
    @staticmethod
    async def recreate_pool():
        """Recreate the connection pool (useful for connection issues)."""
        try:
            await async_engine.dispose()
            logger.info("Connection pool recreated")
        except Exception as e:
            logger.error(f"Failed to recreate pool: {e}")
            raise
    
    @staticmethod
    async def check_pool_health() -> bool:
        """Check if connection pool is healthy."""
        try:
            async with AsyncSession(bind=async_engine) as session:
                result = await session.execute(text("SELECT 1"))
                return result.scalar() == 1
        except Exception as e:
            logger.error(f"Pool health check failed: {e}")
            return False


# Dependency injection functions
def get_session_handler(
    mode: SessionMode = SessionMode.READ_WRITE,
    isolation_level: Optional[IsolationLevel] = None
) -> SessionHandler:
    """Get a session handler with specified configuration."""
    def _get_handler(
        session: AsyncSession = Depends(get_async_session),
        request_id: str = Depends(get_request_id)
    ) -> SessionHandler:
        return SessionHandler(
            session=session,
            request_id=request_id,
            mode=mode,
            isolation_level=isolation_level
        )
    return Depends(_get_handler)


def get_read_only_session() -> SessionHandler:
    """Get a read-only session handler."""
    return get_session_handler(mode=SessionMode.READ_ONLY)


def get_transactional_session(
    isolation_level: IsolationLevel = IsolationLevel.READ_COMMITTED
) -> SessionHandler:
    """Get a session handler with specific isolation level."""
    return get_session_handler(isolation_level=isolation_level)


# Context manager for explicit session management
@asynccontextmanager
async def managed_session(
    mode: SessionMode = SessionMode.READ_WRITE,
    isolation_level: Optional[IsolationLevel] = None,
    auto_commit: bool = True
) -> AsyncGenerator[SessionHandler, None]:
    """
    Create a managed session with automatic cleanup.
    
    Usage:
        async with managed_session() as handler:
            result = await handler.execute_raw("SELECT * FROM users")
    """
    async with AsyncSession(bind=async_engine) as session:
        handler = SessionHandler(
            session=session,
            request_id="managed",
            mode=mode,
            isolation_level=isolation_level,
            auto_commit=auto_commit
        )
        
        try:
            yield handler
            
            if auto_commit and session.in_transaction():
                await session.commit()
                
        except Exception as e:
            if session.in_transaction():
                await session.rollback()
            raise
            
        finally:
            await handler.cleanup()