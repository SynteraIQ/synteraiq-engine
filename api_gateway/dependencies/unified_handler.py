"""
Unified Handler - The Complete Solution for Clean Architecture

This is THE handler that combines all capabilities:
- Session management with pooling and health checks
- Transaction handling with isolation levels
- Error handling with retry logic
- Pagination with metadata
- Caching with TTL
- Validation with field-level errors
- Metrics and monitoring
- Bulk operations
- Service instantiation
- User context and permissions

Use this for ALL routers going forward.
"""

from typing import Any, Dict, Optional, List, Callable, TypeVar, Generic, Union, Tuple
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from functools import lru_cache
from enum import Enum
from uuid import uuid4
import hashlib
import json
import asyncio
import traceback

from fastapi import Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text, select
from sqlalchemy.exc import (
    IntegrityError,
    DataError,
    OperationalError,
    SQLAlchemyError
)
from pydantic import BaseModel

from core_platform.db.async_session import get_async_session, async_engine
from core_platform.utils.logging import get_logger
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException,
    UnauthorizedException,
    ForbiddenException,
    BusinessException
)
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.common import get_request_id

logger = get_logger(__name__)

T = TypeVar('T')


class IsolationLevel(Enum):
    """Database transaction isolation levels."""
    READ_UNCOMMITTED = "READ UNCOMMITTED"
    READ_COMMITTED = "READ COMMITTED"
    REPEATABLE_READ = "REPEATABLE READ"
    SERIALIZABLE = "SERIALIZABLE"


class OperationMode(Enum):
    """Operation modes for the handler."""
    NORMAL = "normal"           # Standard read/write
    READ_ONLY = "read_only"     # Optimized for reads
    TRANSACTIONAL = "transactional"  # Explicit transaction
    BULK = "bulk"               # Bulk operations
    CACHED = "cached"           # With caching


class PaginationParams(BaseModel):
    """Standard pagination parameters."""
    page: int = 1
    size: int = 20
    sort_by: Optional[str] = None
    sort_order: str = "asc"
    
    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size
    
    @property
    def limit(self) -> int:
        return self.size


class UnifiedHandler:
    """
    The complete handler for all router needs.
    
    This handler provides everything you need in a single, consistent interface:
    - Database session management
    - Transaction control
    - Error handling
    - Pagination
    - Caching
    - Validation
    - Metrics
    - Service management
    """
    
    def __init__(
        self,
        # Core dependencies
        session: AsyncSession = Depends(get_async_session),
        current_user: CurrentUser = Depends(get_current_user),
        request_id: str = Depends(get_request_id),
        
        # Configuration
        mode: OperationMode = OperationMode.NORMAL,
        isolation_level: Optional[IsolationLevel] = None,
        cache_ttl: int = 60,
        enable_metrics: bool = True,
        enable_retry: bool = True,
        max_retries: int = 3
    ):
        # Core attributes
        self.session = session
        self.current_user = current_user
        self.request_id = request_id
        self.mode = mode
        self.isolation_level = isolation_level
        self.logger = logger
        
        # Configuration
        self.cache_ttl = cache_ttl
        self.enable_metrics = enable_metrics
        self.enable_retry = enable_retry
        self.max_retries = max_retries
        
        # Runtime state
        self._services: Dict[type, Any] = {}
        self._cache: Dict[str, Tuple[Any, datetime]] = {}
        self._metrics: Dict[str, Any] = {
            "start_time": datetime.now(),
            "queries": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "errors": 0,
            "retries": 0
        }
        
        # User context for logging
        self.context = {
            "request_id": request_id,
            "user_id": str(current_user.id),
            "user_email": current_user.email,
            "account_id": str(current_user.account_id),
            "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None
        }
        
        # Configure session based on mode
        self._configure_session()
    
    def _configure_session(self):
        """Configure session based on operation mode."""
        if self.mode == OperationMode.READ_ONLY:
            asyncio.create_task(self._set_read_only())
        
        if self.isolation_level:
            asyncio.create_task(self._set_isolation_level())
        
        # Set session attributes
        self.session.expire_on_commit = False
        
        self.logger.debug(
            f"Handler initialized: mode={self.mode.value}, isolation={self.isolation_level}",
            extra=self.context
        )
    
    async def _set_read_only(self):
        """Set session to read-only mode."""
        try:
            await self.session.execute(text("SET TRANSACTION READ ONLY"))
        except:
            pass
    
    async def _set_isolation_level(self):
        """Set transaction isolation level."""
        try:
            await self.session.execute(
                text(f"SET TRANSACTION ISOLATION LEVEL {self.isolation_level.value}")
            )
        except:
            pass
    
    # ========================================================================
    # SERVICE MANAGEMENT
    # ========================================================================
    
    def service(self, service_class: type) -> Any:
        """
        Get or create a service instance.
        
        Services are cached per request for efficiency.
        """
        if service_class not in self._services:
            self._services[service_class] = service_class(self.session)
        return self._services[service_class]
    
    # ========================================================================
    # CORE EXECUTION
    # ========================================================================
    
    async def execute(
        self,
        operation: Callable,
        *args,
        operation_name: Optional[str] = None,
        validate_result: bool = True,
        with_transaction: bool = None,
        with_retry: bool = None,
        with_cache: bool = False,
        cache_key: Optional[str] = None,
        **kwargs
    ) -> Any:
        """
        Execute any operation with full error handling and features.
        
        Args:
            operation: Async function or service method to execute
            operation_name: Name for logging
            validate_result: Check ServiceResult for errors
            with_transaction: Wrap in transaction (auto for writes)
            with_retry: Enable retry logic
            with_cache: Enable caching
            cache_key: Custom cache key
            
        Returns:
            Operation result (extracted from ServiceResult if applicable)
        """
        op_name = operation_name or getattr(operation, '__name__', 'operation')
        
        # Determine if we need a transaction
        if with_transaction is None:
            with_transaction = self.mode in [OperationMode.TRANSACTIONAL, OperationMode.BULK]
        
        # Determine if we need retry
        if with_retry is None:
            with_retry = self.enable_retry
        
        # Check cache
        if with_cache:
            cached = await self._get_cached(cache_key or op_name, args, kwargs)
            if cached is not None:
                return cached
        
        # Log start
        self.logger.info(f"🚀 {op_name} started", extra={**self.context, "operation": op_name})
        start_time = datetime.now()
        
        try:
            # Execute with retry if enabled
            if with_retry:
                result = await self._execute_with_retry(
                    operation, args, kwargs, op_name
                )
            else:
                result = await self._execute_once(
                    operation, args, kwargs, with_transaction
                )
            
            # Handle ServiceResult
            if validate_result and isinstance(result, ServiceResult):
                result = self._handle_service_result(result, op_name)
            
            # Cache if enabled
            if with_cache:
                await self._set_cache(cache_key or op_name, args, kwargs, result)
            
            # Log success
            duration = (datetime.now() - start_time).total_seconds()
            self.logger.info(
                f"✅ {op_name} completed in {duration:.2f}s",
                extra={**self.context, "operation": op_name, "duration": duration}
            )
            
            self._metrics["queries"] += 1
            
            return result
            
        except HTTPException:
            raise
        except Exception as e:
            self._metrics["errors"] += 1
            self.logger.error(
                f"❌ {op_name} failed: {e}",
                extra={**self.context, "operation": op_name, "error": str(e)},
                exc_info=True
            )
            raise self._convert_exception(e, op_name)
    
    async def _execute_once(
        self,
        operation: Callable,
        args: tuple,
        kwargs: dict,
        with_transaction: bool
    ) -> Any:
        """Execute operation once."""
        if with_transaction and not self.session.in_transaction():
            async with self.session.begin():
                return await operation(*args, **kwargs)
        else:
            return await operation(*args, **kwargs)
    
    async def _execute_with_retry(
        self,
        operation: Callable,
        args: tuple,
        kwargs: dict,
        op_name: str
    ) -> Any:
        """Execute with retry logic."""
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                return await self._execute_once(
                    operation, args, kwargs, 
                    with_transaction=False  # Handle transaction per retry
                )
            except (OperationalError, TimeoutError, ConnectionError) as e:
                last_error = e
                self._metrics["retries"] += 1
                
                if attempt < self.max_retries - 1:
                    wait_time = 0.5 * (2 ** attempt)  # Exponential backoff
                    self.logger.warning(
                        f"Retry {attempt + 1}/{self.max_retries} for {op_name} after {wait_time}s",
                        extra=self.context
                    )
                    await asyncio.sleep(wait_time)
                    
                    # Try to reconnect
                    await self._check_connection()
            except Exception as e:
                # Non-retryable error
                raise
        
        raise last_error
    
    def _handle_service_result(self, result: ServiceResult, op_name: str) -> Any:
        """Process ServiceResult and extract data or raise error."""
        if result.success:
            return result.data if result.data is not None else {}
        else:
            # Map ServiceResult status to HTTP status
            status_map = {
                ServiceResultStatus.NOT_FOUND: status.HTTP_404_NOT_FOUND,
                ServiceResultStatus.UNAUTHORIZED: status.HTTP_403_FORBIDDEN,
                ServiceResultStatus.VALIDATION_ERROR: status.HTTP_422_UNPROCESSABLE_ENTITY,
                ServiceResultStatus.ERROR: status.HTTP_400_BAD_REQUEST
            }
            
            raise HTTPException(
                status_code=status_map.get(result.status, status.HTTP_400_BAD_REQUEST),
                detail={
                    "message": result.message,
                    "code": result.status.value.upper(),
                    "errors": result.errors,
                    "request_id": self.request_id
                }
            )
    
    def _convert_exception(self, e: Exception, op_name: str) -> HTTPException:
        """Convert various exceptions to HTTPException."""
        # Business exceptions
        if isinstance(e, ValidationException):
            return HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": str(e),
                    "code": "VALIDATION_ERROR",
                    "field": getattr(e, 'field', None),
                    "request_id": self.request_id
                }
            )
        
        if isinstance(e, ResourceNotFoundException):
            return HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": str(e),
                    "code": "NOT_FOUND",
                    "request_id": self.request_id
                }
            )
        
        if isinstance(e, DuplicateResourceException):
            return HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": str(e),
                    "code": "DUPLICATE",
                    "request_id": self.request_id
                }
            )
        
        if isinstance(e, UnauthorizedException):
            return HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "message": str(e),
                    "code": "UNAUTHORIZED",
                    "request_id": self.request_id
                }
            )
        
        if isinstance(e, ForbiddenException):
            return HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": str(e),
                    "code": "FORBIDDEN",
                    "request_id": self.request_id
                }
            )
        
        # Database exceptions
        if isinstance(e, IntegrityError):
            return HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Data integrity violation",
                    "code": "INTEGRITY_ERROR",
                    "request_id": self.request_id
                }
            )
        
        if isinstance(e, DataError):
            return HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Invalid data format",
                    "code": "DATA_ERROR",
                    "request_id": self.request_id
                }
            )
        
        # Generic error
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "An unexpected error occurred",
                "code": "INTERNAL_ERROR",
                "operation": op_name,
                "request_id": self.request_id
            }
        )
    
    # ========================================================================
    # PAGINATION
    # ========================================================================
    
    async def paginate(
        self,
        operation: Callable,
        pagination: PaginationParams,
        mapper: Optional[Callable] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Execute operation with pagination.
        
        Returns standard paginated response.
        """
        # Add pagination to kwargs
        kwargs.update({
            "limit": pagination.limit,
            "offset": pagination.offset
        })
        
        if pagination.sort_by:
            kwargs["sort_by"] = pagination.sort_by
            kwargs["sort_order"] = pagination.sort_order
        
        # Execute operation
        result = await self.execute(operation, **kwargs)
        
        # Handle different result formats
        if isinstance(result, dict):
            items = result.get("items", result.get("data", []))
            total = result.get("total", result.get("total_count", len(items)))
        else:
            items = result if isinstance(result, list) else []
            total = len(items)
        
        # Apply mapper if provided
        if mapper:
            items = [mapper(item) for item in items]
        
        # Return paginated response
        total_pages = (total + pagination.size - 1) // pagination.size
        
        return {
            "items": items,
            "pagination": {
                "page": pagination.page,
                "size": pagination.size,
                "total": total,
                "pages": total_pages,
                "has_next": pagination.page < total_pages,
                "has_prev": pagination.page > 1
            },
            "metadata": {
                "sorted_by": pagination.sort_by,
                "sort_order": pagination.sort_order
            }
        }
    
    # ========================================================================
    # VALIDATION
    # ========================================================================
    
    def validate(
        self,
        data: Any,
        validator: Union[Callable, type],
        raise_on_error: bool = True
    ) -> Tuple[bool, Any, Optional[List[Dict[str, str]]]]:
        """
        Validate data with detailed error reporting.
        
        Args:
            data: Data to validate
            validator: Validation function or Pydantic model
            raise_on_error: Raise HTTPException on failure
            
        Returns:
            Tuple of (is_valid, validated_data, errors)
        """
        errors = []
        
        try:
            # Check if validator is a Pydantic model
            if isinstance(validator, type) and issubclass(validator, BaseModel):
                validated = validator(**data)
                return True, validated.dict(), None
            
            # Otherwise assume it's a validation function
            is_valid, validated_data, error_msg = validator(data)
            
            if not is_valid:
                # Parse error message
                if isinstance(error_msg, list):
                    errors = error_msg
                elif isinstance(error_msg, str):
                    errors = [{"field": "general", "message": error_msg}]
                else:
                    errors = [{"field": "general", "message": "Validation failed"}]
                
                if raise_on_error:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail={
                            "message": "Validation failed",
                            "code": "VALIDATION_ERROR",
                            "errors": errors,
                            "request_id": self.request_id
                        }
                    )
                
                return False, None, errors
            
            return True, validated_data, None
            
        except HTTPException:
            raise
        except Exception as e:
            errors = [{"field": "general", "message": str(e)}]
            
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={
                        "message": "Validation error",
                        "code": "VALIDATION_ERROR",
                        "errors": errors,
                        "request_id": self.request_id
                    }
                )
            
            return False, None, errors
    
    # ========================================================================
    # BULK OPERATIONS
    # ========================================================================
    
    async def bulk_execute(
        self,
        items: List[Any],
        operation: Callable,
        batch_size: int = 100,
        stop_on_error: bool = False,
        parallel: bool = False,
        max_parallel: int = 10,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Execute operation on multiple items.
        
        Args:
            items: Items to process
            operation: Operation to execute per item
            batch_size: Items per batch
            stop_on_error: Stop on first error
            parallel: Execute in parallel
            max_parallel: Max parallel operations
            
        Returns:
            Summary with results and errors
        """
        results = {
            "total": len(items),
            "processed": 0,
            "succeeded": 0,
            "failed": 0,
            "errors": [],
            "results": []
        }
        
        if parallel:
            return await self._bulk_parallel(
                items, operation, max_parallel, stop_on_error, kwargs, results
            )
        else:
            return await self._bulk_sequential(
                items, operation, batch_size, stop_on_error, kwargs, results
            )
    
    async def _bulk_sequential(
        self, items, operation, batch_size, stop_on_error, kwargs, results
    ):
        """Process items sequentially in batches."""
        for i in range(0, len(items), batch_size):
            batch = items[i:i + batch_size]
            
            # Begin transaction for batch
            async with self.session.begin():
                for item in batch:
                    try:
                        result = await operation(item, **kwargs)
                        results["succeeded"] += 1
                        results["results"].append({
                            "item": item,
                            "success": True,
                            "result": result
                        })
                    except Exception as e:
                        results["failed"] += 1
                        error = {
                            "item": item,
                            "error": str(e),
                            "type": type(e).__name__
                        }
                        results["errors"].append(error)
                        
                        if stop_on_error:
                            results["stopped_early"] = True
                            return results
                    
                    results["processed"] += 1
        
        return results
    
    async def _bulk_parallel(
        self, items, operation, max_parallel, stop_on_error, kwargs, results
    ):
        """Process items in parallel."""
        semaphore = asyncio.Semaphore(max_parallel)
        
        async def process_item(item):
            async with semaphore:
                try:
                    result = await operation(item, **kwargs)
                    return {"item": item, "success": True, "result": result}
                except Exception as e:
                    return {"item": item, "success": False, "error": str(e)}
        
        # Execute all in parallel
        task_results = await asyncio.gather(
            *[process_item(item) for item in items],
            return_exceptions=False
        )
        
        # Process results
        for task_result in task_results:
            results["processed"] += 1
            if task_result["success"]:
                results["succeeded"] += 1
            else:
                results["failed"] += 1
                results["errors"].append(task_result)
            results["results"].append(task_result)
        
        return results
    
    # ========================================================================
    # CACHING
    # ========================================================================
    
    async def _get_cached(self, key: str, args: tuple, kwargs: dict) -> Optional[Any]:
        """Get cached result if available."""
        if not self.mode == OperationMode.CACHED:
            return None
        
        cache_key = self._generate_cache_key(key, args, kwargs)
        
        if cache_key in self._cache:
            result, timestamp = self._cache[cache_key]
            if datetime.now() - timestamp < timedelta(seconds=self.cache_ttl):
                self._metrics["cache_hits"] += 1
                self.logger.debug(f"Cache hit: {key}")
                return result
        
        self._metrics["cache_misses"] += 1
        return None
    
    async def _set_cache(self, key: str, args: tuple, kwargs: dict, result: Any):
        """Cache a result."""
        if not self.mode == OperationMode.CACHED:
            return
        
        cache_key = self._generate_cache_key(key, args, kwargs)
        self._cache[cache_key] = (result, datetime.now())
        
        # Clean old entries
        self._cleanup_cache()
    
    def _generate_cache_key(self, key: str, args: tuple, kwargs: dict) -> str:
        """Generate a cache key."""
        key_data = {
            "key": key,
            "user": str(self.current_user.id),
            "workspace": str(self.current_user.workspace_id),
            "args": str(args),
            "kwargs": str(sorted(kwargs.items()))
        }
        key_str = json.dumps(key_data, sort_keys=True)
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def _cleanup_cache(self):
        """Remove expired cache entries."""
        now = datetime.now()
        expired = [
            k for k, (_, ts) in self._cache.items()
            if now - ts > timedelta(seconds=self.cache_ttl * 2)
        ]
        for k in expired:
            del self._cache[k]
    
    # ========================================================================
    # DATABASE UTILITIES
    # ========================================================================
    
    async def _check_connection(self) -> bool:
        """Check if database connection is healthy."""
        try:
            await self.session.execute(text("SELECT 1"))
            return True
        except:
            try:
                await self.session.close()
                # Session will be recreated by get_async_session
                return False
            except:
                return False
    
    @asynccontextmanager
    async def transaction(self, savepoint: bool = False):
        """Create a transaction context."""
        if savepoint and self.session.in_transaction():
            async with self.session.begin_nested():
                yield self.session
        else:
            async with self.session.begin():
                yield self.session
    
    async def execute_raw(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Any:
        """Execute raw SQL query."""
        result = await self.session.execute(text(query), params or {})
        self._metrics["queries"] += 1
        return result
    
    # ========================================================================
    # METRICS & MONITORING
    # ========================================================================
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get handler metrics."""
        duration = (datetime.now() - self._metrics["start_time"]).total_seconds()
        
        return {
            "request_id": self.request_id,
            "duration_seconds": duration,
            "queries": self._metrics["queries"],
            "cache_hits": self._metrics["cache_hits"],
            "cache_misses": self._metrics["cache_misses"],
            "cache_hit_rate": (
                self._metrics["cache_hits"] / 
                max(self._metrics["cache_hits"] + self._metrics["cache_misses"], 1) * 100
            ),
            "errors": self._metrics["errors"],
            "retries": self._metrics["retries"],
            "mode": self.mode.value
        }
    
    async def get_pool_status(self) -> Dict[str, Any]:
        """Get connection pool status."""
        pool = async_engine.pool
        return {
            "size": pool.size(),
            "checked_in": pool.checkedin(),
            "checked_out": pool.checkedout(),
            "total": pool.total(),
            "overflow": pool.overflow()
        }
    
    # ========================================================================
    # CONVENIENCE METHODS
    # ========================================================================
    
    def error(
        self,
        message: str,
        code: str = "ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        **details
    ):
        """Raise a formatted error."""
        raise HTTPException(
            status_code=status_code,
            detail={
                "message": message,
                "code": code,
                "request_id": self.request_id,
                **details
            }
        )
    
    def not_found(self, resource: str, identifier: Any = None):
        """Raise a not found error."""
        message = f"{resource} not found"
        if identifier:
            message = f"{resource} '{identifier}' not found"
        
        self.error(message, "NOT_FOUND", status.HTTP_404_NOT_FOUND)
    
    def forbidden(self, action: str, resource: Optional[str] = None):
        """Raise a forbidden error."""
        message = f"You don't have permission to {action}"
        if resource:
            message = f"You don't have permission to {action} {resource}"
        
        self.error(message, "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    
    def success(
        self,
        data: Any = None,
        message: str = "Success",
        **metadata
    ) -> Dict[str, Any]:
        """Return a success response."""
        return {
            "success": True,
            "message": message,
            "data": data,
            "metadata": metadata,
            "request_id": self.request_id
        }


# ============================================================================
# DEPENDENCY INJECTION HELPERS
# ============================================================================

def get_handler(
    mode: OperationMode = OperationMode.NORMAL,
    **kwargs
) -> UnifiedHandler:
    """Get a UnifiedHandler with specified configuration."""
    def _handler(
        session: AsyncSession = Depends(get_async_session),
        current_user: CurrentUser = Depends(get_current_user),
        request_id: str = Depends(get_request_id)
    ):
        return UnifiedHandler(
            session=session,
            current_user=current_user,
            request_id=request_id,
            mode=mode,
            **kwargs
        )
    return Depends(_handler)


# Preset configurations
def normal_handler() -> UnifiedHandler:
    """Standard read/write handler."""
    return get_handler(mode=OperationMode.NORMAL)


def readonly_handler():
    """Read-only optimized handler."""
    return get_handler(mode=OperationMode.READ_ONLY)


def transactional_handler(isolation: IsolationLevel = IsolationLevel.READ_COMMITTED):
    """Transactional handler with isolation."""
    def _handler(
        session: AsyncSession = Depends(get_async_session),
        current_user: CurrentUser = Depends(get_current_user),
        request: Request = None
    ) -> UnifiedHandler:
        request_id = getattr(request, "state", {}).get("request_id", str(uuid4())) if request else str(uuid4())
        return UnifiedHandler(
            session=session,
            current_user=current_user,
            request_id=request_id,
            mode=OperationMode.TRANSACTIONAL,
            isolation_level=isolation
        )
    return _handler


def bulk_handler():
    """Handler for bulk operations."""
    def _handler(
        session: AsyncSession = Depends(get_async_session),
        current_user: CurrentUser = Depends(get_current_user),
        request: Request = None
    ) -> UnifiedHandler:
        request_id = getattr(request, "state", {}).get("request_id", str(uuid4())) if request else str(uuid4())
        return UnifiedHandler(
            session=session,
            current_user=current_user,
            request_id=request_id,
            mode=OperationMode.BULK
        )
    return _handler


def cached_handler(ttl: int = 300):
    """Handler with caching enabled."""
    def _handler(
        session: AsyncSession = Depends(get_async_session),
        current_user: CurrentUser = Depends(get_current_user),
        request: Request = None
    ) -> UnifiedHandler:
        request_id = getattr(request, "state", {}).get("request_id", str(uuid4())) if request else str(uuid4())
        return UnifiedHandler(
            session=session,
            current_user=current_user,
            request_id=request_id,
            mode=OperationMode.CACHED,
            cache_ttl=ttl
        )
    return _handler


# Pagination helper
def get_pagination(
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Page size"),
    sort_by: Optional[str] = Query(None, description="Sort field"),
    sort_order: str = Query("asc", regex="^(asc|desc)$", description="Sort order")
) -> PaginationParams:
    """Get pagination parameters."""
    return PaginationParams(
        page=page,
        size=size,
        sort_by=sort_by,
        sort_order=sort_order
    )