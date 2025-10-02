"""
Audit Handler - Automatic audit logging

Provides centralized audit logging for all operations.
"""
# type: ignore

from typing import Any, Dict, Optional, Type
from datetime import datetime, timezone
from uuid import UUID
from functools import wraps
import logging

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session

logger = logging.getLogger(__name__)


class AuditHandler:
    """
    Centralized audit logging for tracking user actions.
    
    Usage:
        @router.post("/items")
        async def create_item(
            audit: AuditHandler = Depends()
        ):
            # ... create item ...
            await audit.log("item.create", entity_id=item.id)
            
        # Or use as decorator:
        @audit.track("item.create")
        async def create_item(...):
            # ... create item ...
    """
    
    def __init__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ):
        self.user = current_user
        self.session = session
        self.start_time = datetime.now(timezone.utc)
    
    async def log(
        self,
        action: str,
        entity_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        status: str = "success"
    ):
        """
        Log an audit event.
        
        Args:
            action: Action performed (e.g., "item.create", "proposal.approve")
            entity_id: ID of the entity affected
            entity_type: Type[Any]of entity (auto-detected from action if not provided)
            details: Additional details about the action
            status: Status of the action (success/error/warning)
        """
        try:
            from core_platform.services.audit_service import AuditService
            
            # Auto-detect entity type from action if not provided
            if not entity_type and '.' in action:
                entity_type = action.split('.')[0]
            
            service = AuditService(self.session)
            
            # Calculate duration
            duration_ms = int((datetime.now(timezone.utc) - self.start_time).total_seconds() * 1000)
            
            await service.log_action(
                user_id=self.user.id,
                action=action,
                entity_type=entity_type or "unknown",
                entity_id=entity_id,
                details=details or {},
                status=status,
                duration_ms=duration_ms,
                ip_address=getattr(self.user, 'ip_address', None),
                user_agent=getattr(self.user, 'user_agent', None)
            )
            
            logger.info(
                f"Audit: User {self.user.email} performed {action} "
                f"on {entity_type}:{entity_id} - {status}"
            )
            
        except Exception as e:
            # Don't fail the operation if audit logging fails
            logger.error(f"Failed to log audit event: {e}", exc_info=True)
    
    def track(self, action: str, entity_type: Optional[str] = None):
        """
        Decorator to automatically track actions.
        
        Usage:
            @audit.track("item.create")
            async def create_item(...):
                # ... create item ...
                return item
        """
        def decorator(func) -> Any:
            @wraps(func)
            async def wrapper(*args, **kwargs) -> Any:
                try:
                    result = await func(*args, **kwargs)
                    
                    # Try to extract entity_id from result
                    entity_id = None
                    if result and hasattr(result, 'id'):
                        entity_id = result.id
                    elif isinstance(result, dict) and 'id' in result:
                        entity_id = result['id']
                    
                    await self.log(
                        action=action,
                        entity_id=entity_id,
                        entity_type=entity_type,
                        status="success"
                    )
                    
                    return result
                    
                except Exception as e:
                    await self.log(
                        action=action,
                        entity_type=entity_type,
                        status="error",
                        details={"error": str(e)}
                    )
                    raise
            
            return wrapper
        return decorator


# Convenience function for dependency injection
def get_audit_handler() -> AuditHandler:
    """Get audit handler dependency."""
    return AuditHandler()