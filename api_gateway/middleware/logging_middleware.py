"""
Comprehensive logging and error handling middleware for FastAPI.

Provides request tracing, performance monitoring, and structured error handling.
"""

import json
import time
import traceback
from typing import Callable, Optional
from uuid import uuid4
from datetime import datetime, timezone

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
from sqlalchemy.exc import SQLAlchemyError

from core_platform.utils.logging import (
    get_logger,
    set_request_context,
    generate_request_id,
    LogEvent,
    LogLevel,
    log_security_event,
    log_audit_trail
)
from core_platform.exceptions.business import BusinessException
from core_platform.exceptions.enhanced import EnhancedException


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    Comprehensive logging middleware that provides:
    - Request/response logging with timing
    - Error context capture
    - Security event monitoring
    - Performance tracking
    - Audit trail logging
    """
    
    def __init__(
        self,
        app: ASGIApp,
        log_requests: bool = True,
        log_responses: bool = True,
        log_request_body: bool = False,
        log_response_body: bool = False,
        performance_threshold_ms: int = 5000,
        exclude_paths: Optional[list] = None
    ):
        super().__init__(app)
        self.log_requests = log_requests
        self.log_responses = log_responses
        self.log_request_body = log_request_body
        self.log_response_body = log_response_body
        self.performance_threshold_ms = performance_threshold_ms
        self.exclude_paths = exclude_paths or ["/health", "/metrics", "/docs", "/openapi.json"]
        self.logger = get_logger(__name__)
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with comprehensive logging."""
        
        # Skip logging for excluded paths
        if any(request.url.path.startswith(path) for path in self.exclude_paths):
            return await call_next(request)
        
        # Generate request ID and set context
        request_id = generate_request_id()
        start_time = time.time()
        
        # Extract client information
        client_ip = self._get_client_ip(request)
        user_agent = request.headers.get("user-agent", "")
        
        # Set logging context
        set_request_context(
            request_id=request_id,
            operation=f"{request.method} {request.url.path}"
        )
        
        # Add request ID to request state
        request.state.request_id = request_id
        request.state.start_time = start_time
        
        # Log incoming request
        if self.log_requests:
            await self._log_request(request, client_ip, user_agent)
        
        try:
            # Process request
            response = await call_next(request)
            
            # Calculate duration
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Log successful response
            if self.log_responses:
                await self._log_response(request, response, duration_ms, client_ip)
            
            # Check for performance issues
            if duration_ms > self.performance_threshold_ms:
                self.logger.performance_alert(
                    operation=f"{request.method} {request.url.path}",
                    duration_ms=duration_ms,
                    threshold_ms=self.performance_threshold_ms,
                    extra={
                        'client_ip': client_ip,
                        'user_agent': user_agent,
                        'status_code': response.status_code
                    }
                )
            
            # Add request ID to response headers
            response.headers["X-Request-ID"] = request_id
            
            return response
            
        except Exception as e:
            # Calculate duration for error case
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Log error with full context
            await self._log_error(request, e, duration_ms, client_ip, user_agent)
            
            # Create error response
            error_response = await self._create_error_response(request, e, request_id)
            
            # Add request ID to error response headers
            error_response.headers["X-Request-ID"] = request_id
            
            return error_response
    
    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP address from request."""
        # Check for forwarded IP first (common with load balancers/proxies)
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            # Take the first IP if multiple are present
            return forwarded_for.split(",")[0].strip()
        
        # Check for real IP header (some proxies use this)
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        # Fall back to client host
        if hasattr(request, "client") and request.client:
            return request.client.host
        
        return "unknown"
    
    async def _log_request(self, request: Request, client_ip: str, user_agent: str):
        """Log incoming request details."""
        request_data = {
            'method': request.method,
            'url': str(request.url),
            'path': request.url.path,
            'query_params': dict(request.query_params),
            'headers': dict(request.headers),
            'client_ip': client_ip,
            'user_agent': user_agent,
            'content_type': request.headers.get('content-type', ''),
            'content_length': request.headers.get('content-length', 0)
        }
        
        # Capture request body if enabled (be careful with sensitive data)
        if self.log_request_body and request.method in ["POST", "PUT", "PATCH"]:
            try:
                # Read body (this might affect downstream processing)
                body = await self._read_request_body(request)
                if body:
                    request_data['body_preview'] = body[:1000]  # Limit size
            except Exception as e:
                request_data['body_error'] = str(e)
        
        self.logger.info(
            f"Incoming request: {request.method} {request.url.path}",
            event=LogEvent.EXTERNAL_API_CALL,
            extra=request_data
        )
        
        # Log security-relevant events
        await self._check_security_events(request, client_ip, user_agent)
    
    async def _log_response(
        self,
        request: Request,
        response: Response,
        duration_ms: int,
        client_ip: str
    ):
        """Log response details."""
        response_data = {
            'status_code': response.status_code,
            'duration_ms': duration_ms,
            'client_ip': client_ip,
            'response_headers': dict(response.headers)
        }
        
        # Capture response body if enabled and appropriate
        if (self.log_response_body and 
            response.status_code >= 400 and 
            hasattr(response, 'body')):
            try:
                if hasattr(response, 'body') and response.body:
                    body_str = response.body.decode('utf-8')[:1000]  # Limit size
                    response_data['body_preview'] = body_str
            except Exception as e:
                response_data['body_error'] = str(e)
        
        # Determine log level based on status code
        if response.status_code >= 500:
            log_level = "error"
        elif response.status_code >= 400:
            log_level = "warning"
        else:
            log_level = "info"
        
        getattr(self.logger, log_level)(
            f"Response: {request.method} {request.url.path} -> {response.status_code} ({duration_ms}ms)",
            extra=response_data
        )
    
    async def _log_error(
        self,
        request: Request,
        exception: Exception,
        duration_ms: int,
        client_ip: str,
        user_agent: str
    ):
        """Log error with comprehensive context."""
        error_data = {
            'exception_type': type(exception).__name__,
            'exception_message': str(exception),
            'duration_ms': duration_ms,
            'client_ip': client_ip,
            'user_agent': user_agent,
            'method': request.method,
            'path': request.url.path,
            'query_params': dict(request.query_params),
            'stack_trace': traceback.format_exc()
        }
        
        # Add enhanced context if available
        if isinstance(exception, EnhancedException) and exception.context:
            error_data.update(exception.context.to_dict())
        
        # Log at appropriate level
        if isinstance(exception, BusinessException):
            self.logger.warning(
                f"Business exception in {request.method} {request.url.path}: {str(exception)}",
                extra=error_data
            )
        elif isinstance(exception, SQLAlchemyError):
            self.logger.error(
                f"Database error in {request.method} {request.url.path}: {str(exception)}",
                event=LogEvent.DATABASE_ERROR,
                extra=error_data
            )
        else:
            self.logger.error(
                f"Unhandled exception in {request.method} {request.url.path}: {str(exception)}",
                extra=error_data
            )
    
    async def _check_security_events(
        self,
        request: Request,
        client_ip: str,
        user_agent: str
    ):
        """Check for potential security events."""
        
        # Check for suspicious user agents
        suspicious_agents = [
            'sqlmap', 'nmap', 'nikto', 'burp', 'owasp',
            'crawler', 'bot', 'spider', 'scanner'
        ]
        
        if any(agent.lower() in user_agent.lower() for agent in suspicious_agents):
            log_security_event(
                event=LogEvent.SUSPICIOUS_ACTIVITY,
                message=f"Suspicious user agent detected: {user_agent}",
                level=LogLevel.WARNING,
                ip_address=client_ip,
                extra={
                    'path': request.url.path,
                    'method': request.method,
                    'user_agent': user_agent
                }
            )
        
        # Check for SQL injection patterns in query params
        sql_patterns = [
            'union select', 'drop table', 'insert into',
            'delete from', 'update set', '--', ';--',
            'xp_cmdshell', 'sp_executesql'
        ]
        
        query_string = str(request.query_params).lower()
        for pattern in sql_patterns:
            if pattern in query_string:
                log_security_event(
                    event=LogEvent.SUSPICIOUS_ACTIVITY,
                    message=f"Potential SQL injection attempt detected",
                    level=LogLevel.ERROR,
                    ip_address=client_ip,
                    extra={
                        'path': request.url.path,
                        'method': request.method,
                        'query_params': dict(request.query_params),
                        'detected_pattern': pattern
                    }
                )
                break
        
        # Check for excessive request frequency (basic rate limiting detection)
        # This would typically integrate with a proper rate limiting system
        
        # Log authentication attempts on auth endpoints
        if '/auth/' in request.url.path or '/login' in request.url.path:
            self.logger.info(
                f"Authentication attempt from {client_ip}",
                event=LogEvent.USER_LOGIN,
                extra={
                    'client_ip': client_ip,
                    'user_agent': user_agent,
                    'path': request.url.path
                }
            )
    
    async def _read_request_body(self, request: Request) -> Optional[str]:
        """Safely read request body for logging."""
        try:
            # This is tricky because we can only read the body once
            # In production, you might want to use a different approach
            body = await request.body()
            
            # Try to decode as text
            if body:
                try:
                    return body.decode('utf-8')
                except UnicodeDecodeError:
                    return f"<binary data, {len(body)} bytes>"
            
            return None
            
        except Exception:
            return None
    
    async def _create_error_response(
        self,
        request: Request,
        exception: Exception,
        request_id: str
    ) -> JSONResponse:
        """Create standardized error response."""
        
        if isinstance(exception, BusinessException):
            status_code = self._get_business_exception_status_code(exception)
            error_detail = {
                "message": str(exception),
                "code": getattr(exception, 'code', 'BUSINESS_ERROR'),
                "details": getattr(exception, 'details', {}),
                "request_id": request_id
            }
        elif isinstance(exception, SQLAlchemyError):
            status_code = 503
            error_detail = {
                "message": "A database error occurred. Please try again later.",
                "code": "DATABASE_ERROR",
                "request_id": request_id
            }
        else:
            status_code = 500
            error_detail = {
                "message": "An unexpected error occurred. Please try again or contact support.",
                "code": "INTERNAL_ERROR",
                "request_id": request_id
            }
        
        # Add enhanced error information if available
        if isinstance(exception, EnhancedException):
            error_detail.update({
                "error_id": exception.context.error_id,
                "timestamp": exception.context.timestamp.isoformat(),
                "recovery_suggestions": exception.recovery_suggestions
            })
        
        return JSONResponse(
            status_code=status_code,
            content=error_detail
        )
    
    def _get_business_exception_status_code(self, exception: BusinessException) -> int:
        """Map business exception codes to HTTP status codes."""
        code_mapping = {
            'VALIDATION_ERROR': 422,
            'RESOURCE_NOT_FOUND': 404,
            'DUPLICATE_RESOURCE': 409,
            'UNAUTHORIZED': 401,
            'FORBIDDEN': 403,
            'RATE_LIMIT_EXCEEDED': 429,
            'BUSINESS_RULE_VIOLATION': 400,
            'LIMIT_EXCEEDED': 400,
            'DATABASE_ERROR': 503,
            'TRANSACTION_ERROR': 503
        }
        
        return code_mapping.get(
            getattr(exception, 'code', 'BUSINESS_ERROR'),
            400  # Default to 400 Bad Request
        )


class AuditMiddleware(BaseHTTPMiddleware):
    """
    Audit trail middleware for sensitive operations.
    
    Logs all state-changing operations for compliance and security.
    """
    
    def __init__(
        self,
        app: ASGIApp,
        audit_paths: Optional[list] = None,
        exclude_methods: Optional[list] = None
    ):
        super().__init__(app)
        # Default paths that should be audited
        self.audit_paths = audit_paths or [
            '/api/auth/', '/api/users/', '/api/accounts/',
            '/api/proposals/', '/api/workflows/', '/api/approvals/'
        ]
        # Methods that don't change state (typically don't need auditing)
        self.exclude_methods = exclude_methods or ['GET', 'HEAD', 'OPTIONS']
        self.logger = get_logger("audit")
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request and log audit events."""
        
        # Check if this request needs auditing
        should_audit = (
            request.method not in self.exclude_methods and
            any(request.url.path.startswith(path) for path in self.audit_paths)
        )
        
        if not should_audit:
            return await call_next(request)
        
        # Capture request details for audit
        audit_data = {
            'method': request.method,
            'path': request.url.path,
            'client_ip': self._get_client_ip(request),
            'user_agent': request.headers.get('user-agent', ''),
            'timestamp': datetime.now(timezone.utc).isoformat()
        }
        
        # Extract user information if available
        # This would typically come from authentication middleware
        user_id = getattr(request.state, 'user_id', None)
        account_id = getattr(request.state, 'account_id', None)
        
        if user_id:
            audit_data['user_id'] = str(user_id)
        if account_id:
            audit_data['account_id'] = str(account_id)
        
        try:
            response = await call_next(request)
            
            # Log successful operations
            if response.status_code < 400:
                self.logger.info(
                    f"AUDIT: {request.method} {request.url.path} - Success",
                    extra=audit_data
                )
            
            return response
            
        except Exception as e:
            # Log failed operations
            audit_data.update({
                'error': str(e),
                'exception_type': type(e).__name__
            })
            
            self.logger.warning(
                f"AUDIT: {request.method} {request.url.path} - Failed",
                extra=audit_data
            )
            
            raise
    
    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP address from request."""
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        if hasattr(request, "client") and request.client:
            return request.client.host
        
        return "unknown"