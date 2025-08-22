"""
Request tracking middleware for debugging and monitoring.

Adds request ID, timing, and context to all requests.
"""

import time
from typing import Callable
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from core_platform.utils.logging import (
    get_logger,
    set_request_context,
    generate_request_id
)

logger = get_logger(__name__)


class RequestTrackingMiddleware(BaseHTTPMiddleware):
    """
    Middleware to track requests with unique IDs and timing.
    
    Features:
    1. Generates unique request ID
    2. Tracks request timing
    3. Logs request/response details
    4. Sets logging context
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Generate or extract request ID
        request_id = request.headers.get("X-Request-ID") or generate_request_id()
        
        # Set request context for logging
        set_request_context(request_id=request_id)
        
        # Store in request state for access in endpoints
        request.state.request_id = request_id
        
        # Start timing
        start_time = time.time()
        
        # Log request
        logger.info(
            f"Request started: {request.method} {request.url.path}",
            extra={
                'method': request.method,
                'path': request.url.path,
                'query_params': str(request.query_params),
                'client_host': request.client.host if request.client else None,
                'request_id': request_id
            }
        )
        
        try:
            # Process request
            response = await call_next(request)
            
            # Calculate duration
            duration = time.time() - start_time
            
            # Add headers
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Response-Time"] = f"{duration:.3f}"
            
            # Log response
            logger.info(
                f"Request completed: {request.method} {request.url.path}",
                extra={
                    'method': request.method,
                    'path': request.url.path,
                    'status_code': response.status_code,
                    'duration_ms': int(duration * 1000),
                    'request_id': request_id
                }
            )
            
            return response
            
        except Exception as e:
            duration = time.time() - start_time
            
            logger.error(
                f"Request failed: {request.method} {request.url.path}",
                extra={
                    'method': request.method,
                    'path': request.url.path,
                    'error': str(e),
                    'duration_ms': int(duration * 1000),
                    'request_id': request_id
                }
            )
            raise


class PerformanceMonitoringMiddleware(BaseHTTPMiddleware):
    """
    Middleware to monitor performance and log slow requests.
    
    Features:
    1. Tracks slow requests
    2. Monitors database query counts
    3. Tracks memory usage
    """
    
    SLOW_REQUEST_THRESHOLD = 1.0  # seconds
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.time()
        
        # Track database queries (if available)
        request.state.db_query_count = 0
        request.state.db_query_time = 0.0
        
        try:
            response = await call_next(request)
            
            duration = time.time() - start_time
            
            # Log slow requests
            if duration > self.SLOW_REQUEST_THRESHOLD:
                logger.warning(
                    f"Slow request detected: {request.method} {request.url.path}",
                    extra={
                        'method': request.method,
                        'path': request.url.path,
                        'duration_ms': int(duration * 1000),
                        'db_queries': getattr(request.state, 'db_query_count', 0),
                        'db_time_ms': int(getattr(request.state, 'db_query_time', 0) * 1000),
                        'request_id': getattr(request.state, 'request_id', 'unknown')
                    }
                )
            
            # Add performance headers
            response.headers["X-DB-Queries"] = str(getattr(request.state, 'db_query_count', 0))
            response.headers["X-DB-Time"] = f"{getattr(request.state, 'db_query_time', 0):.3f}"
            
            return response
            
        except Exception as e:
            duration = time.time() - start_time
            logger.error(
                f"Request failed after {duration:.2f}s: {str(e)}",
                extra={
                    'duration_ms': int(duration * 1000),
                    'request_id': getattr(request.state, 'request_id', 'unknown')
                }
            )
            raise


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for consistent error handling and logging.
    
    Features:
    1. Catches unhandled exceptions
    2. Logs with full context
    3. Returns consistent error responses
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        try:
            return await call_next(request)
            
        except Exception as e:
            request_id = getattr(request.state, 'request_id', 'unknown')
            
            logger.error(
                f"Unhandled exception in request",
                extra={
                    'request_id': request_id,
                    'method': request.method,
                    'path': request.url.path,
                    'error_type': type(e).__name__,
                    'error_message': str(e)
                },
                exc_info=True
            )
            
            # Return generic error response
            # In production, you might want to customize based on exception type
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=500,
                content={
                    "error": "Internal server error",
                    "request_id": request_id,
                    "message": "An unexpected error occurred. Please try again later."
                },
                headers={"X-Request-ID": request_id}
            )