"""
Integration Audit Logger

Logs all integration API calls for compliance, debugging, and monitoring.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.integration_audit_log import IntegrationAuditLog
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AuditLogger:
    """
    Logs integration API calls to database.
    
    Provides comprehensive audit trail for all external API calls
    made through Connect IQ integrations.
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize audit logger.
        
        Args:
            session: Database session
        """
        self.session = session
    
    async def log_api_call(
        self,
        user_integration_id: UUID,
        account_id: UUID,
        operation: str,
        http_method: str,
        endpoint: str,
        status_code: Optional[int] = None,
        response_time_ms: Optional[int] = None,
        error_message: Optional[str] = None,
        request_metadata: Optional[Dict[str, Any]] = None
    ) -> IntegrationAuditLog:
        """
        Log an API call to external integration.
        
        Args:
            user_integration_id: User integration ID
            account_id: Account ID (for tenant scoping)
            operation: Operation name (e.g., "outlook.send_message")
            http_method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint called
            status_code: HTTP response status code
            response_time_ms: Response time in milliseconds
            error_message: Error message if request failed
            request_metadata: Additional request metadata
            
        Returns:
            Created audit log entry
        """
        try:
            audit_log = IntegrationAuditLog(
                user_integration_id=user_integration_id,
                account_id=account_id,
                operation=operation,
                http_method=http_method,
                endpoint=endpoint,
                status_code=status_code,
                response_time_ms=response_time_ms,
                error_message=error_message,
                request_metadata=request_metadata or {}
            )
            
            from core_platform.services.audit.entity_audit_writers import safe_audit_write
            await safe_audit_write(self.session, audit_log)
            
            # Log to application logs as well
            log_level = "error" if error_message else "info"
            log_msg = (
                f"Integration API call: {operation} - "
                f"{http_method} {endpoint} - "
                f"Status: {status_code} - "
                f"Time: {response_time_ms}ms"
            )
            
            if error_message:
                log_msg += f" - Error: {error_message}"
            
            getattr(logger, log_level)(log_msg)
            
            return audit_log
            
        except Exception as e:
            logger.error(f"Failed to log API call to audit log: {e}")
            # Don't raise - audit logging failure shouldn't break main flow
            raise
    
    async def log_success(
        self,
        user_integration_id: UUID,
        account_id: UUID,
        operation: str,
        http_method: str,
        endpoint: str,
        status_code: int,
        response_time_ms: int,
        request_metadata: Optional[Dict[str, Any]] = None
    ) -> IntegrationAuditLog:
        """
        Log successful API call.
        
        Convenience method for logging successful calls.
        """
        return await self.log_api_call(
            user_integration_id=user_integration_id,
            account_id=account_id,
            operation=operation,
            http_method=http_method,
            endpoint=endpoint,
            status_code=status_code,
            response_time_ms=response_time_ms,
            request_metadata=request_metadata
        )
    
    async def log_error(
        self,
        user_integration_id: UUID,
        account_id: UUID,
        operation: str,
        http_method: str,
        endpoint: str,
        status_code: Optional[int],
        error_message: str,
        response_time_ms: Optional[int] = None,
        request_metadata: Optional[Dict[str, Any]] = None
    ) -> IntegrationAuditLog:
        """
        Log failed API call.
        
        Convenience method for logging failed calls.
        """
        return await self.log_api_call(
            user_integration_id=user_integration_id,
            account_id=account_id,
            operation=operation,
            http_method=http_method,
            endpoint=endpoint,
            status_code=status_code,
            response_time_ms=response_time_ms,
            error_message=error_message,
            request_metadata=request_metadata
        )

