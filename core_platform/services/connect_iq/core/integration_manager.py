"""
Integration Manager

Manages user integrations with external providers.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.user_integration import UserIntegration
from core_platform.entities.integrations.integration_provider import IntegrationProvider
from core_platform.repositories.integrations.user_integration import UserIntegrationRepository
from core_platform.repositories.integrations.integration_provider import IntegrationProviderRepository
from core_platform.services.connect_iq.core.token_manager import TokenManager
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class IntegrationManagerError(Exception):
    """Base exception for Integration Manager errors"""
    pass


class IntegrationNotFoundError(IntegrationManagerError):
    """Raised when integration is not found"""
    pass


class ProviderNotFoundError(IntegrationManagerError):
    """Raised when provider is not found"""
    pass


class IntegrationAlreadyExistsError(IntegrationManagerError):
    """Raised when user already has integration with provider"""
    pass


class IntegrationManager:
    """
    Manages user integrations with external providers.
    
    Features:
    - Connect/disconnect integrations
    - Integration status tracking
    - Provider discovery
    - Health checks
    """
    
    def __init__(
        self,
        session: AsyncSession,
        token_manager: Optional[TokenManager] = None
    ):
        """
        Initialize Integration Manager.
        
        Args:
            session: Database session
            token_manager: Optional token manager (creates if not provided)
        """
        self.session = session
        self.user_integration_repo = UserIntegrationRepository(session)
        self.provider_repo = IntegrationProviderRepository(session)
        self.token_manager = token_manager or TokenManager(session)
    
    async def get_provider_by_name(
        self,
        provider_name: str
    ) -> Optional[IntegrationProvider]:
        """
        Get provider by name.
        
        Args:
            provider_name: Provider name (e.g., "microsoft_365")
            
        Returns:
            IntegrationProvider or None
        """
        return await self.provider_repo.get_by_name(provider_name)
    
    async def list_providers(
        self,
        active_only: bool = True
    ) -> List[IntegrationProvider]:
        """
        List available integration providers.
        
        Args:
            active_only: Only return active providers
            
        Returns:
            List of providers
        """
        if active_only:
            return await self.provider_repo.get_active_providers()
        else:
            # Use get_all_by_field with no filter to get all providers
            from sqlalchemy import select
            stmt = select(IntegrationProvider)
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
    
    async def get_user_integration(
        self,
        user_id: UUID,
        provider_name: str
    ) -> Optional[UserIntegration]:
        """
        Get user's integration by provider name.
        
        Args:
            user_id: User ID
            provider_name: Provider name (e.g., "microsoft_365")
            
        Returns:
            UserIntegration or None
        """
        provider = await self.provider_repo.get_by_name(provider_name)
        if not provider:
            return None
        
        return await self.user_integration_repo.get_by_user_and_provider(
            user_id,
            provider.id
        )
    
    async def get_user_integration_by_id(
        self,
        integration_id: UUID
    ) -> Optional[UserIntegration]:
        """
        Get user integration by ID.
        
        Args:
            integration_id: Integration ID
            
        Returns:
            UserIntegration or None
        """
        return await self.user_integration_repo.get_by_id(integration_id)
    
    async def list_user_integrations(
        self,
        user_id: UUID,
        status: Optional[str] = None
    ) -> List[UserIntegration]:
        """
        List all integrations for a user.
        
        Args:
            user_id: User ID
            status: Optional status filter (connected, disconnected, expired, error)
            
        Returns:
            List of user integrations
        """
        return await self.user_integration_repo.get_by_user(user_id, status)
    
    async def create_integration(
        self,
        user_id: UUID,
        account_id: UUID,
        provider_id: UUID,
        scopes: List[str],
        metadata: Optional[Dict[str, Any]] = None,
        workspace_id: Optional[UUID] = None
    ) -> UserIntegration:
        """
        Create a new user integration.
        
        Args:
            user_id: User ID
            account_id: Account ID
            provider_id: Provider ID
            scopes: Granted scopes
            metadata: Optional provider-specific metadata
            workspace_id: Optional workspace ID
            
        Returns:
            Created UserIntegration
            
        Raises:
            IntegrationAlreadyExistsError: If integration already exists
        """
        # Check if integration already exists
        existing = await self.user_integration_repo.get_by_user_and_provider(
            user_id,
            provider_id
        )
        
        if existing and str(existing.status) == "connected":
            raise IntegrationAlreadyExistsError(
                f"User already has active integration with provider {provider_id}"
            )
        
        # Create or update integration
        if existing:
            # Reactivate disconnected integration using update statement
            from sqlalchemy import update as sql_update
            stmt = (
                sql_update(UserIntegration)
                .where(UserIntegration.id == existing.id)
                .values(
                    status="connected",
                    scopes=scopes,
                    consent_granted_at=datetime.now(timezone.utc),
                    provider_metadata=metadata or {},
                    updated_at=datetime.now(timezone.utc)
                )
            )
            await self.session.execute(stmt)
            await self.session.flush()
            
            # Refresh to get updated values
            await self.session.refresh(existing)
            
            logger.info(
                f"Reactivated integration {existing.id} for user {user_id} "
                f"with provider {provider_id}"
            )
            
            return existing
        else:
            # Create new integration
            integration = UserIntegration(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id,
                provider_id=provider_id,
                status="connected",
                scopes=scopes,
                consent_granted_at=datetime.now(timezone.utc),
                provider_metadata=metadata or {}
            )
            
            self.session.add(integration)
            await self.session.flush()
            
            logger.info(
                f"Created integration {integration.id} for user {user_id} "
                f"with provider {provider_id}"
            )
            
            return integration
    
    async def disconnect_integration(
        self,
        integration_id: UUID,
        revoke_tokens: bool = True
    ) -> UserIntegration:
        """
        Disconnect a user integration.
        
        Args:
            integration_id: Integration ID
            revoke_tokens: Whether to revoke tokens
            
        Returns:
            Updated UserIntegration
            
        Raises:
            IntegrationNotFoundError: If integration not found
        """
        integration = await self.user_integration_repo.get_by_id(integration_id)
        
        if not integration:
            raise IntegrationNotFoundError(
                f"Integration not found: {integration_id}"
            )
        
        # Update status using update statement
        from sqlalchemy import update as sql_update
        stmt = (
            sql_update(UserIntegration)
            .where(UserIntegration.id == integration_id)
            .values(
                status="disconnected",
                updated_at=datetime.now(timezone.utc)
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()
        
        # Refresh to get updated values
        await self.session.refresh(integration)
        
        # Revoke tokens if requested
        if revoke_tokens:
            try:
                await self.token_manager.revoke_tokens(integration_id)
                logger.info(f"Revoked tokens for integration {integration_id}")
            except Exception as e:
                logger.error(f"Failed to revoke tokens for integration {integration_id}: {e}")
                # Continue anyway - integration is disconnected
        
        logger.info(f"Disconnected integration {integration_id}")
        
        return integration
    
    async def update_integration_status(
        self,
        integration_id: UUID,
        status: str,
        error_message: Optional[str] = None
    ) -> UserIntegration:
        """
        Update integration status.
        
        Args:
            integration_id: Integration ID
            status: New status (connected, disconnected, expired, error)
            error_message: Optional error message
            
        Returns:
            Updated UserIntegration
            
        Raises:
            IntegrationNotFoundError: If integration not found
        """
        integration = await self.user_integration_repo.get_by_id(integration_id)
        
        if not integration:
            raise IntegrationNotFoundError(
                f"Integration not found: {integration_id}"
            )
        
        # Build update values
        update_values = {
            "status": status,
            "updated_at": datetime.now(timezone.utc)
        }
        
        if error_message:
            import copy
            current_metadata = copy.deepcopy(integration.provider_metadata) if integration.provider_metadata else {}
            if isinstance(current_metadata, dict):
                current_metadata["last_error"] = {
                    "message": error_message,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                update_values["provider_metadata"] = current_metadata
        
        # Update using update statement
        from sqlalchemy import update as sql_update
        stmt = (
            sql_update(UserIntegration)
            .where(UserIntegration.id == integration_id)
            .values(**update_values)
        )
        await self.session.execute(stmt)
        await self.session.flush()
        
        # Refresh to get updated values
        await self.session.refresh(integration)
        
        logger.info(f"Updated integration {integration_id} status to {status}")
        
        return integration
    
    async def mark_synced(
        self,
        integration_id: UUID
    ) -> UserIntegration:
        """
        Mark integration as recently synced.
        
        Args:
            integration_id: Integration ID
            
        Returns:
            Updated UserIntegration
            
        Raises:
            IntegrationNotFoundError: If integration not found
        """
        integration = await self.user_integration_repo.get_by_id(integration_id)
        
        if not integration:
            raise IntegrationNotFoundError(
                f"Integration not found: {integration_id}"
            )
        
        integration.mark_synced()
        await self.session.flush()
        
        return integration
    
    async def health_check(
        self,
        integration_id: UUID
    ) -> Dict[str, Any]:
        """
        Check health of an integration.
        
        Args:
            integration_id: Integration ID
            
        Returns:
            Health check result:
            {
                "healthy": bool,
                "status": str,
                "has_access_token": bool,
                "has_refresh_token": bool,
                "last_sync": datetime (optional),
                "issues": List[str]
            }
        """
        integration = await self.user_integration_repo.get_by_id(integration_id)
        
        if not integration:
            return {
                "healthy": False,
                "status": "not_found",
                "issues": ["Integration not found"]
            }
        
        issues = []
        
        # Check status
        if str(integration.status) != "connected":
            issues.append(f"Integration status is {integration.status}")
        
        # Check for access token
        has_access_token = False
        try:
            access_token = await self.token_manager.get_access_token(integration_id)
            has_access_token = access_token is not None
        except Exception as e:
            issues.append(f"Failed to check access token: {e}")
        
        # Check for refresh token
        has_refresh_token = False
        try:
            refresh_token = await self.token_manager.get_refresh_token(integration_id)
            has_refresh_token = refresh_token is not None
        except Exception as e:
            issues.append(f"Failed to check refresh token: {e}")
        
        if not has_refresh_token:
            issues.append("No refresh token available")
        
        # Overall health
        healthy = (
            str(integration.status) == "connected" and
            has_refresh_token and
            len(issues) == 0
        )
        
        return {
            "healthy": healthy,
            "status": integration.status,
            "has_access_token": has_access_token,
            "has_refresh_token": has_refresh_token,
            "last_sync": integration.last_sync_at,
            "issues": issues
        }

