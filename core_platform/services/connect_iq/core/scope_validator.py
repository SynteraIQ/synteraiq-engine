"""
Scope Validator

Validates that user integrations have required scopes before executing operations.
"""

from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.user_integration import UserIntegration
from core_platform.repositories.integrations.user_integration import UserIntegrationRepository
from core_platform.services.connect_iq.mcp.scopes import (
    validate_scopes_for_operation,
    get_missing_scopes
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ScopeValidationError(Exception):
    """Raised when scope validation fails"""
    
    def __init__(self, message: str, missing_scopes: Optional[List[str]] = None):
        super().__init__(message)
        self.missing_scopes = missing_scopes or []


class ScopeValidator:
    """
    Validates OAuth scopes for operations.
    
    Ensures user integrations have required scopes before
    executing Microsoft Graph API operations.
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize scope validator.
        
        Args:
            session: Database session
        """
        self.session = session
        self.repository = UserIntegrationRepository(session)
    
    async def validate_operation(
        self,
        user_integration_id: UUID,
        operation: str
    ) -> bool:
        """
        Validate that user integration has required scopes for operation.
        
        Args:
            user_integration_id: User integration ID
            operation: Operation name (e.g., "outlook.send_message")
            
        Returns:
            True if validation passes
            
        Raises:
            ScopeValidationError: If validation fails
        """
        # Get user integration
        user_integration = await self.repository.get_by_id(user_integration_id)
        
        if not user_integration:
            raise ScopeValidationError(
                f"User integration not found: {user_integration_id}"
            )
        
        # Check if integration is active
        if not user_integration.is_active():
            raise ScopeValidationError(
                f"Integration is not active (status: {user_integration.status})"
            )
        
        # Get granted scopes
        granted_scopes = user_integration.scopes or []
        
        # Validate scopes
        if not validate_scopes_for_operation(operation, granted_scopes):
            missing_scopes = get_missing_scopes(operation, granted_scopes)
            
            logger.warning(
                f"Scope validation failed for operation '{operation}': "
                f"missing scopes {missing_scopes}"
            )
            
            raise ScopeValidationError(
                f"Insufficient permissions for operation '{operation}'. "
                f"Missing scopes: {', '.join(missing_scopes)}",
                missing_scopes=missing_scopes
            )
        
        logger.debug(
            f"Scope validation passed for operation '{operation}' "
            f"(integration: {user_integration_id})"
        )
        
        return True
    
    async def validate_scopes(
        self,
        user_integration_id: UUID,
        required_scopes: List[str]
    ) -> bool:
        """
        Validate that user integration has specific scopes.
        
        Args:
            user_integration_id: User integration ID
            required_scopes: List of required scopes
            
        Returns:
            True if validation passes
            
        Raises:
            ScopeValidationError: If validation fails
        """
        # Get user integration
        user_integration = await self.repository.get_by_id(user_integration_id)
        
        if not user_integration:
            raise ScopeValidationError(
                f"User integration not found: {user_integration_id}"
            )
        
        # Check if integration is active
        if not user_integration.is_active():
            raise ScopeValidationError(
                f"Integration is not active (status: {user_integration.status})"
            )
        
        # Get granted scopes
        granted_scopes = set(user_integration.scopes or [])
        required_set = set(required_scopes)
        
        # Check if all required scopes are granted
        missing_scopes = required_set - granted_scopes
        
        if missing_scopes:
            logger.warning(
                f"Scope validation failed: missing scopes {missing_scopes}"
            )
            
            raise ScopeValidationError(
                f"Insufficient permissions. Missing scopes: {', '.join(missing_scopes)}",
                missing_scopes=list(missing_scopes)
            )
        
        logger.debug(
            f"Scope validation passed for scopes {required_scopes} "
            f"(integration: {user_integration_id})"
        )
        
        return True

