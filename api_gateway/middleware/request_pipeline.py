"""
Request pipeline middleware for consistent request handling.

Provides request ID generation, logging, timing, and context setup.
"""

import json
import logging
import time
from typing import Any, Awaitable, Callable, Dict, List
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
    
    def __init__(self, app, exclude_paths: List[Any]= None):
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
                    async def receive() -> Awaitable[Dict[str, Any]]:
                        return {"type": "http.request", "body": body}
                    request._receive = receive
            except Exception:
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
                        
            except Exception:
                pass  # Ignore token decode errors (will be handled by auth)
                
        except Exception as e:
            logger.debug(f"Failed to extract user context: {e}")
    
    def _safe_json(self, body: bytes) -> Dict[str, Any]:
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
        except Exception:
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


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Simple in-memory rate limiting middleware.
    
    For production, use Redis-backed rate limiting or delegate to proxy/CDN.
    This is a basic implementation for development/small deployments.
    """
    
    def __init__(
        self, 
        app,
        requests_per_minute: int = 60,
        burst_size: int = 10,
        exclude_paths: List[Any]= None
    ):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.burst_size = burst_size
        self.exclude_paths = exclude_paths or ["/docs", "/openapi.json", "/health"]
        self.request_counts = {}  # IP -> List of timestamps
        self.cleanup_interval = 60  # Cleanup old entries every minute
        self.last_cleanup = time.time()
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Apply rate limiting based on client IP."""
        
        # Skip for excluded paths
        if any(request.url.path.startswith(path) for path in self.exclude_paths):
            return await call_next(request)
        
        # Get client identifier (IP address)
        client_ip = request.client.host if request.client else "unknown"
        if client_ip == "unknown":
            return await call_next(request)
        
        # Cleanup old entries periodically
        current_time = time.time()
        if current_time - self.last_cleanup > self.cleanup_interval:
            self._cleanup_old_entries()
            self.last_cleanup = current_time
        
        # Check rate limit
        if not self._check_rate_limit(client_ip):
            logger.warning(
                f"Rate limit exceeded for client",
                extra={
                    'client_ip': client_ip,
                    'path': request.url.path,
                    'method': request.method
                }
            )
            
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=429,
                content={
                    "error": "Too many requests",
                    "message": f"Rate limit exceeded. Max {self.requests_per_minute} requests per minute."
                },
                headers={
                    "Retry-After": "60",
                    "X-RateLimit-Limit": str(self.requests_per_minute),
                    "X-RateLimit-Remaining": "0"
                }
            )
        
        # Process request
        response = await call_next(request)
        
        # Add rate limit headers
        remaining = self._get_remaining_requests(client_ip)
        response.headers["X-RateLimit-Limit"] = str(self.requests_per_minute)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        
        return response
    
    def _check_rate_limit(self, client_ip: str) -> bool:
        """Check if client is within rate limit."""
        current_time = time.time()
        
        # Initialize or get request timestamps for this IP
        if client_ip not in self.request_counts:
            self.request_counts[client_ip] = []
        
        timestamps = self.request_counts[client_ip]
        
        # Remove timestamps older than 1 minute
        timestamps = [t for t in timestamps if current_time - t < 60]
        
        # Check if within limit
        if len(timestamps) >= self.requests_per_minute:
            # Check burst allowance (allow burst if recent requests are spread out)
            recent_timestamps = [t for t in timestamps if current_time - t < 10]
            if len(recent_timestamps) >= self.burst_size:
                return False
        
        # Add current request
        timestamps.append(current_time)
        self.request_counts[client_ip] = timestamps
        
        return True
    
    def _get_remaining_requests(self, client_ip: str) -> int:
        """Get remaining requests for this minute."""
        if client_ip not in self.request_counts:
            return self.requests_per_minute
        
        current_time = time.time()
        timestamps = self.request_counts[client_ip]
        recent_count = sum(1 for t in timestamps if current_time - t < 60)
        
        return max(0, self.requests_per_minute - recent_count)
    
    def _cleanup_old_entries(self) -> None:
        """Remove old entries to prevent memory growth."""
        current_time = time.time()
        
        # Remove IPs that haven't made requests in the last 5 minutes
        ips_to_remove = []
        for ip, timestamps in self.request_counts.items():
            if not timestamps or (current_time - max(timestamps) > 300):
                ips_to_remove.append(ip)
        
        for ip in ips_to_remove:
            del self.request_counts[ip]
        
        if ips_to_remove:
            logger.debug(f"Cleaned up rate limit entries for {len(ips_to_remove)} IPs")