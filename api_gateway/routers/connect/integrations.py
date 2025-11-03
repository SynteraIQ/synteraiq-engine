"""
Connect IQ - Integration Management Router

API endpoints for managing integrations with external providers.
"""

from typing import List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.connect.integration_contracts import (
    IntegrationProviderResponse,
    UserIntegrationResponse,
    UserIntegrationDetailResponse,
    ConnectIntegrationRequest,
    IntegrationHealthResponse
)
from api_gateway.contracts.v1.connect.oauth_contracts import OAuthURLResponse
from api_gateway.dependencies.auth import get_current_user
from api_gateway.dependencies.common import get_request_id
from api_gateway.middleware.rate_limit import limiter

from core_platform.db.async_session import get_async_session

from core_platform.services.connect_iq.core.integration_manager import (
    IntegrationManager,
    IntegrationNotFoundError,
    ProviderNotFoundError,
    IntegrationAlreadyExistsError
)
from core_platform.services.connect_iq.mcp.oauth_handler import MicrosoftOAuthHandler
from core_platform.services.connect_iq.mcp.scopes import get_scopes_for_service
from core_platform.entities.core.user import User
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/connect",
    tags=["Connect IQ"]
)


@router.get(
    "/providers",
    response_model=List[IntegrationProviderResponse],
    summary="List integration providers",
    description="Get list of available integration providers"
)
@limiter.limit("100 per minute")
async def list_providers(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> List[IntegrationProviderResponse]:
    """
    List all available integration providers.
    
    Returns list of providers that can be integrated with SynteraIQ.
    """
    try:
        integration_manager = IntegrationManager(session)

        providers = await integration_manager.list_providers(active_only=True)

        return [
            IntegrationProviderResponse(
                id=provider.id,
                name=provider.name,
                display_name=provider.display_name,
                provider_type=provider.provider_type,
                status=provider.status,
                capabilities=provider.capabilities or []
            )
            for provider in providers
        ]

    except ValueError as e:
        # Configuration error (e.g., missing encryption key)
        error_msg = str(e)
        logger.error(f"Configuration error: {error_msg}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Integration service is not configured properly. {error_msg}"
        )

    except Exception as e:
        logger.error(f"Failed to list providers: {e}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list integration providers"
        )


@router.get(
    "/my-integrations",
    response_model=List[UserIntegrationResponse],
    summary="List my integrations",
    description="Get list of user's connected integrations"
)
@limiter.limit("100 per minute")
async def list_my_integrations(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> List[UserIntegrationResponse]:
    """
    List all integrations for the current user.
    
    Returns list of connected, disconnected, and error integrations.
    """
    try:
        integration_manager = IntegrationManager(session)
        
        integrations = await integration_manager.list_user_integrations(
            user_id=current_user.id
        )
        
        # Get provider details for each integration
        responses = []
        for integration in integrations:
            provider = await integration_manager.provider_repo.get_by_id(integration.provider_id)
            
            if provider:
                responses.append(
                    UserIntegrationResponse(
                        id=integration.id,
                        provider_id=provider.id,
                        provider_name=provider.name,
                        provider_display_name=provider.display_name,
                        status=str(integration.status),
                        consent_granted_at=integration.consent_granted_at,
                        last_sync_at=integration.last_sync_at
                    )
                )
        
        return responses

    except ValueError as e:
        # Configuration error (e.g., missing encryption key)
        error_msg = str(e)
        logger.error(
            f"Configuration error for user {current_user.id}: {error_msg}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Integration service is not configured properly. {error_msg}"
        )

    except Exception as e:
        logger.error(
            f"Failed to list integrations for user {current_user.id}: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list integrations"
        )


@router.get(
    "/integrations/{integration_id}",
    response_model=UserIntegrationDetailResponse,
    summary="Get integration details",
    description="Get detailed information about a specific integration"
)
@limiter.limit("100 per minute")
async def get_integration_details(
    request: Request,
    integration_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> UserIntegrationDetailResponse:
    """
    Get detailed information about a specific integration.
    
    Includes scopes, metadata, and sync information.
    """
    try:
        integration_manager = IntegrationManager(session)
        
        integration = await integration_manager.get_user_integration_by_id(integration_id)
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Integration {integration_id} not found"
            )
        
        # Verify ownership
        if integration.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have access to this integration"
            )
        
        # Get provider details
        provider = await integration_manager.provider_repo.get_by_id(integration.provider_id)
        
        if not provider:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Provider not found"
            )
        
        return UserIntegrationDetailResponse(
            id=integration.id,
            provider_id=provider.id,
            provider_name=provider.name,
            provider_display_name=provider.display_name,
            status=str(integration.status),
            scopes=integration.scopes or [],
            consent_granted_at=integration.consent_granted_at,
            last_sync_at=integration.last_sync_at,
            metadata=integration.provider_metadata or {},
            created_at=integration.created_at,
            updated_at=integration.updated_at
        )
        
    except HTTPException:
        raise
    except ValueError as e:
        # Configuration error (e.g., missing encryption key)
        error_msg = str(e)
        logger.error(f"Configuration error: {error_msg}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Integration service is not configured properly. {error_msg}"
        )
    except Exception as e:
        logger.error(
            f"Failed to get integration details: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get integration details"
        )


@router.post(
    "/{provider_name}/connect",
    response_model=OAuthURLResponse,
    summary="Connect integration",
    description="Initiate OAuth flow to connect an integration"
)
@limiter.limit("10 per minute")
async def connect_integration(
    request: Request,
    provider_name: str,
    request_body: ConnectIntegrationRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> OAuthURLResponse:
    """
    Initiate OAuth flow to connect an integration.
    
    Returns authorization URL for user to grant consent.
    """
    try:
        integration_manager = IntegrationManager(session)
        
        # Get provider
        provider = await integration_manager.get_provider_by_name(provider_name)
        
        if not provider:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Provider '{provider_name}' not found"
            )
        
        # Check if user already has integration
        existing = await integration_manager.get_user_integration(
            current_user.id,
            provider_name
        )
        
        if existing and str(existing.status) == "connected":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Already connected to {provider_name}"
            )
        
        # For Microsoft, use MicrosoftOAuthHandler
        if provider_name == "microsoft_365":
            oauth_handler = MicrosoftOAuthHandler()
            
            if not oauth_handler.is_configured():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Microsoft integration is not configured"
                )
            
            # Initiate delegated OAuth flow
            result = await oauth_handler.initiate_delegated_flow(
                user_id=current_user.id,
                provider_id=provider.id,
                scopes=request_body.scopes
            )
            
            return OAuthURLResponse(
                authorization_url=result["authorization_url"],
                state=result["state"],
                provider_id=provider.id,
                provider_name=provider_name
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail=f"OAuth flow not implemented for provider '{provider_name}'"
            )
        
    except HTTPException:
        raise
    except ValueError as e:
        # Configuration error (e.g., missing encryption key)
        error_msg = str(e)
        logger.error(f"Configuration error: {error_msg}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Integration service is not configured properly. {error_msg}"
        )
    except Exception as e:
        logger.error(
            f"Failed to initiate connection for {provider_name}: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate integration connection"
        )


@router.delete(
    "/integrations/{integration_id}",
    summary="Disconnect integration",
    description="Disconnect and revoke an integration"
)
@limiter.limit("10 per minute")
async def disconnect_integration(
    request: Request,
    integration_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Disconnect an integration and revoke all tokens.
    
    This will:
    - Update integration status to 'disconnected'
    - Remove access token from Redis
    - Remove refresh token from PostgreSQL
    """
    try:
        integration_manager = IntegrationManager(session)
        
        # Get integration
        integration = await integration_manager.get_user_integration_by_id(integration_id)
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Integration {integration_id} not found"
            )
        
        # Verify ownership
        if integration.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have access to this integration"
            )
        
        # Disconnect integration
        updated_integration = await integration_manager.disconnect_integration(
            integration_id=integration_id,
            revoke_tokens=True
        )
        
        # Commit handled by session lifecycle
        
        logger.info(
            f"Disconnected integration {integration_id} for user {current_user.id}",
            extra={"request_id": request_id}
        )
        
        return {
            "success": True,
            "integration_id": str(integration_id),
            "status": str(updated_integration.status),
            "message": "Integration disconnected successfully"
        }
        
    except HTTPException:
        raise
    except IntegrationNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ValueError as e:
        # Configuration error (e.g., missing encryption key)
        error_msg = str(e)
        logger.error(f"Configuration error: {error_msg}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Integration service is not configured properly. {error_msg}"
        )
    except Exception as e:
        logger.error(
            f"Failed to disconnect integration {integration_id}: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to disconnect integration"
        )


@router.get(
    "/integrations/{integration_id}/health",
    response_model=IntegrationHealthResponse,
    summary="Check integration health",
    description="Check health status of an integration"
)
@limiter.limit("30 per minute")
async def check_integration_health(
    request: Request,
    integration_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> IntegrationHealthResponse:
    """
    Check health of an integration.
    
    Returns health status including:
    - Overall health status
    - Token availability
    - Last sync time
    - Any issues or errors
    """
    try:
        integration_manager = IntegrationManager(session)
        
        # Get integration
        integration = await integration_manager.get_user_integration_by_id(integration_id)
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Integration {integration_id} not found"
            )
        
        # Verify ownership
        if integration.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have access to this integration"
            )
        
        # Run health check
        health_result = await integration_manager.health_check(integration_id)
        
        return IntegrationHealthResponse(
            integration_id=integration_id,
            healthy=health_result["healthy"],
            status=health_result["status"],
            has_access_token=health_result["has_access_token"],
            has_refresh_token=health_result["has_refresh_token"],
            last_sync=health_result.get("last_sync"),
            issues=health_result.get("issues", [])
        )
        
    except HTTPException:
        raise
    except ValueError as e:
        # Configuration error (e.g., missing encryption key)
        error_msg = str(e)
        logger.error(f"Configuration error: {error_msg}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Integration service is not configured properly. {error_msg}"
        )
    except Exception as e:
        logger.error(
            f"Failed to check integration health: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check integration health"
        )

