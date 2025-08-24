"""
Request pipeline middleware for consistent request handling.

Provides request ID generation, logging, timing, and context setup.
"""

import json
import logging
import time
from typing import Callable
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from core_platform.utils.logging import (
    request_id_context,
    user_id_context,
    account_id_context
)

logger = logging.getLogger(__name__)


class RequestPipelineMiddleware(BaseHTTPMiddleware):
    """
    Middleware for consistent request processing.
    
    Features:
    - Request ID generation and propagation
    - Request/response logging
    - Performance timing
    - Context setup for structured logging
    - Request body caching for error logging
    """
    
    def __init__(self, app, exclude_paths: list = None):
        super().__init__(app)
        self.exclude_paths = exclude_paths or ["/docs", "/openapi.json", "/health", "/"]
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request through pipeline."""
        
        # Skip middleware for excluded paths
        if any(request.url.path.startswith(path) for path in self.exclude_paths):
            return await call_next(request)
        
        # 1. Generate or extract request ID
        request_id = request.headers.get("X-Request-ID", str(uuid4()))
        request.state.request_id = request_id
        
        # 2. Set logging context
        request_id_context.set(request_id)
        
        # 3. Extract user context from auth header if present
        await self._set_user_context(request)
        
        # 4. Log request start
        start_time = time.time()
        
        # Cache request body for error logging (small bodies only)
        body = None
        if request.method in ["POST", "PUT", "PATCH"]:
            try:
                content_length = request.headers.get("content-length", 0)
                if content_length and int(content_length) < 10240:  # 10KB limit
                    body = await request.body()
                    # Reset body for downstream processing
                    async def receive():
                        return {"type": "http.request", "body": body}
                    request._receive = receive
            except:
                pass  # Ignore body reading errors
        
        logger.info(
            f"Request started: {request.method} {request.url.path}",
            extra={
                'request_id': request_id,
                'method': request.method,
                'path': request.url.path,
                'query_params': dict(request.query_params),
                'client_ip': request.client.host if request.client else None,
                'user_agent': request.headers.get("user-agent")
            }
        )
        
        # 5. Process request
        response = None
        error = None
        
        try:
            response = await call_next(request)
            
            # 6. Calculate duration
            duration_ms = (time.time() - start_time) * 1000
            
            # 7. Log response
            log_level = logging.INFO
            if response.status_code >= 500:
                log_level = logging.ERROR
            elif response.status_code >= 400:
                log_level = logging.WARNING
            
            logger.log(
                log_level,
                f"Request completed: {request.method} {request.url.path}",
                extra={
                    'request_id': request_id,
                    'method': request.method,
                    'path': request.url.path,
                    'status_code': response.status_code,
                    'duration_ms': round(duration_ms, 2),
                    'client_ip': request.client.host if request.client else None
                }
            )
            
            # 8. Add response headers
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
            
            return response
            
        except Exception as e:
            error = e
            duration_ms = (time.time() - start_time) * 1000
            
            # Log error with request details
            logger.error(
                f"Request failed: {request.method} {request.url.path}",
                extra={
                    'request_id': request_id,
                    'method': request.method,
                    'path': request.url.path,
                    'duration_ms': round(duration_ms, 2),
                    'error': str(e),
                    'error_type': type(e).__name__,
                    'request_body': self._safe_json(body) if body else None
                },
                exc_info=True
            )
            
            raise
        
        finally:
            # Clear context
            request_id_context.set(None)
            user_id_context.set(None)
            account_id_context.set(None)
    
    async def _set_user_context(self, request: Request):
        """Extract and set user context from JWT token."""
        try:
            # Check for Authorization header
            auth_header = request.headers.get("Authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                return
            
            # Decode token (basic extraction, not validation)
            from core_platform.services.token_service import decode_token
            token = auth_header.replace("Bearer ", "")
            
            try:
                payload = decode_token(token)
                if payload:
                    # Set user context for logging
                    if user_id := payload.get("sub") or payload.get("user_id"):
                        from uuid import UUID
                        user_id_context.set(UUID(user_id))
                    
                    if account_id := payload.get("account_id"):
                        account_id_context.set(UUID(account_id))
                        
            except:
                pass  # Ignore token decode errors (will be handled by auth)
                
        except Exception as e:
            logger.debug(f"Failed to extract user context: {e}")
    
    def _safe_json(self, body: bytes) -> dict:
        """Safely parse JSON body for logging."""
        try:
            if body:
                data = json.loads(body)
                # Redact sensitive fields
                sensitive_fields = ["password", "token", "secret", "api_key", "credit_card"]
                for field in sensitive_fields:
                    if field in data:
                        data[field] = "***REDACTED***"
                return data
        except:
            return {"raw": body[:200].decode('utf-8', errors='ignore') if body else None}
        return None


class PerformanceMiddleware(BaseHTTPMiddleware):
    """
    Lightweight performance monitoring middleware.
    
    Tracks request performance and slow requests.
    """
    
    def __init__(self, app, slow_request_threshold_ms: float = 1000):
        super().__init__(app)
        self.slow_request_threshold_ms = slow_request_threshold_ms
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Monitor request performance."""
        
        start_time = time.time()
        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000
        
        # Log slow requests
        if duration_ms > self.slow_request_threshold_ms:
            logger.warning(
                f"Slow request detected: {request.method} {request.url.path}",
                extra={
                    'duration_ms': round(duration_ms, 2),
                    'threshold_ms': self.slow_request_threshold_ms,
                    'method': request.method,
                    'path': request.url.path,
                    'query_params': dict(request.query_params)
                }
            )
        
        # Add performance header
        response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
        
        return response