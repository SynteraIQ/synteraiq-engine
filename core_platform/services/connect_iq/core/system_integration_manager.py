"""
System Integration Manager

Manages system-level integrations for automated operations (e.g., sending emails).

System integrations use application-level OAuth tokens (client credentials)
instead of user-delegated tokens.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.user_integration import UserIntegration
from core_platform.repositories.integrations.user_integration import UserIntegrationRepository
from core_platform.repositories.integrations.integration_provider import IntegrationProviderRepository
from core_platform.config import settings
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class SystemIntegrationNotFoundError(Exception):
    """Raised when system integration is not found"""
    pass


class SystemIntegrationManager:
    """
    Manages system-level integrations for automated operations.
    
    System integrations are used for:
    - Sending automated emails (via Outlook)
    - Background file syncs (via OneDrive)
    - Automated notifications (via Teams)
    
    These use application-level permissions (client credentials flow)
    instead of user-delegated permissions.
    """
    
    # Well-known system user ID (UUID for system account)
    # This should be created during initial setup/migration
    SYSTEM_USER_EMAIL = "system@synteraiq.internal"
    
    def __init__(self, session: AsyncSession):
        """
        Initialize System Integration Manager.
        
        Args:
            session: Database session
        """
        self.session = session
        self.user_integration_repo = UserIntegrationRepository(session)
        self.provider_repo = IntegrationProviderRepository(session)
    
    async def get_system_outlook_integration(
        self,
        account_id: UUID
    ) -> Optional[UserIntegration]:
        """
        Get system Outlook integration for sending automated emails.
        
        Args:
            account_id: Account ID (for multi-tenancy)
            
        Returns:
            System user's Microsoft integration or None
            
        Raises:
            SystemIntegrationNotFoundError: If system integration not found
        """
        # Get Microsoft provider
        provider = await self.provider_repo.get_by_name("microsoft_365")
        
        if not provider:
            logger.error("Microsoft 365 provider not found")
            raise SystemIntegrationNotFoundError(
                "Microsoft 365 provider not found. Run setup script to initialize providers."
            )
        
        # Get system user for this account
        system_user = await self._get_or_create_system_user(account_id)
        
        # Get system user's Microsoft integration
        integration = await self.user_integration_repo.get_by_user_and_provider(
            system_user.id,
            provider.id
        )
        
        if not integration or str(integration.status) != "connected":
            logger.error(
                f"System Outlook integration not found or not connected for account {account_id}"
            )
            raise SystemIntegrationNotFoundError(
                "System Outlook integration not configured. "
                "Please configure service account integration in Connect IQ settings."
            )
        
        # Verify integration has Mail.Send permission
        if not integration.has_scope("Mail.Send"):
            logger.error("System integration missing Mail.Send scope")
            raise SystemIntegrationNotFoundError(
                "System integration missing Mail.Send permission"
            )
        
        return integration
    
    async def _get_or_create_system_user(self, account_id: UUID):
        """
        Get or create system user for automated operations.
        
        Args:
            account_id: Account ID
            
        Returns:
            System user entity
        """
        from core_platform.repositories import UserRepository
        from core_platform.entities.core.user import User
        
        user_repo = UserRepository(self.session)
        
        # Try to find existing system user
        # Note: System user should be account-specific
        # For now, we'll use email-based lookup
        # In production, create account-specific system users (e.g., system+{account_id}@synteraiq.internal)
        
        system_email = f"system+{account_id}@synteraiq.internal"
        system_user = await user_repo.get_by_email(system_email)
        
        if not system_user:
            # Fall back to generic system user
            system_user = await user_repo.get_by_email(self.SYSTEM_USER_EMAIL)
        
        if not system_user:
            # System user doesn't exist - should be created during setup
            logger.error(
                f"System user not found for account {account_id}. "
                f"System user should be created during initial setup. "
                f"Expected email: {system_email} or {self.SYSTEM_USER_EMAIL}"
            )
            
            raise SystemIntegrationNotFoundError(
                "System user not configured. Please run setup script to create system user."
            )
        
        return system_user
    
    async def validate_system_integration(
        self,
        account_id: UUID,
        required_scopes: Optional[list] = None
    ) -> bool:
        """
        Validate that system integration exists and has required scopes.
        
        Args:
            account_id: Account ID
            required_scopes: Optional list of required scopes
            
        Returns:
            True if valid, False otherwise
        """
        try:
            integration = await self.get_system_outlook_integration(account_id)
            
            if not integration:
                return False
            
            # Check required scopes
            if required_scopes:
                return integration.has_all_scopes(required_scopes)
            
            return True
            
        except SystemIntegrationNotFoundError:
            return False
        except Exception as e:
            logger.error(f"Error validating system integration: {e}")
            return False

