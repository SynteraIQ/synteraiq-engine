"""
Connect IQ - Microsoft 365 Router

API endpoints for Microsoft 365 integration (Outlook, OneDrive, Teams, Calendar).
"""

from typing import List, Dict, Any, Optional, Set
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.connect.microsoft_contracts import (
    EmailMessageSummary,
    SendEmailRequest,
    ListMessagesRequest,
)
from api_gateway.contracts.v1.connect.oauth_contracts import OAuthCallbackResponse
from pydantic import BaseModel

# Contract for MSAL-acquired token registration
class RegisterMSALIntegrationRequest(BaseModel):
    """Register integration using MSAL-acquired token from frontend"""
    access_token: str
    scopes: List[str]
    expires_in: int = 3600
    account_info: Optional[Dict[str, Any]] = None
from api_gateway.dependencies.auth import get_current_user
from api_gateway.dependencies.common import get_request_id
from api_gateway.middleware.rate_limit import limiter

from core_platform.db.async_session import get_async_session

from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
from core_platform.services.connect_iq.core.token_manager import TokenManager
from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper
from core_platform.services.connect_iq.mcp.oauth_handler import (
    MicrosoftOAuthHandler,
    OAuthStateError,
    OAuthTokenError
)
from core_platform.entities.core.user import User
from core_platform.utils.logging import get_logger
from datetime import datetime, timezone

logger = get_logger(__name__)

router = APIRouter(
    prefix="/connect/microsoft",
    tags=["Connect IQ - Microsoft 365"]
)


async def _revoke_permissions_from_azure_ad(
    user_integration_id: UUID,
    user_object_id: str,
    session: AsyncSession,
    scopes_to_remove: Optional[Set[str]] = None,
    request_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Remove OAuth2 permission grants from Azure AD using Microsoft Graph API.
    
    This ACTUALLY removes the permissions from Azure AD, not just from our database.
    
    Steps:
    1. Get the Service Principal Object ID from the Application ID
    2. Find the OAuth2PermissionGrant for our app and this user
    3. If scopes_to_remove is provided, update the grant to remove only those scopes
    4. If all scopes are removed or scopes_to_remove is None, delete the entire grant
    
    Args:
        user_integration_id: User integration ID to get access token
        user_object_id: Azure AD user object ID (from 'oid' claim in metadata)
        session: Database session
        scopes_to_remove: Set of scope names to remove (e.g., {'Mail.Read', 'Calendars.Read'})
                         If None, removes ALL scopes (deletes the entire grant)
        request_id: Request ID for logging
        
    Returns:
        Dict with success status and details
        
    Note:
        The oauth2PermissionGrants API requires the Service Principal Object ID,
        not the Application (client) ID. We look up the Service Principal first.
    """
    import httpx
    from core_platform.config import settings
    from core_platform.services.connect_iq.core.token_manager import TokenManager
    
    result = {
        "success": False,
        "method": None,
        "grants_deleted": 0,
        "message": None
    }
    
    try:
        token_manager = TokenManager(session, redis_client=None)
        
        # IMPORTANT: Get refresh token FIRST, before checking access token
        # This ensures we have it available even if access token is missing or expired
        refresh_token = await token_manager.get_refresh_token(user_integration_id)
        access_token = await token_manager.get_access_token(user_integration_id)
        
        logger.debug(
            f"Token availability check: refresh_token={'present' if refresh_token else 'missing'}, "
            f"access_token={'present' if access_token else 'missing'}",
            extra={"request_id": request_id, "user_integration_id": str(user_integration_id)}
        )
        
        # If we have refresh token but no access token, refresh immediately
        if refresh_token and not access_token:
            logger.info(
                "Access token not found in Redis, attempting to refresh using refresh token",
                extra={"request_id": request_id, "user_integration_id": str(user_integration_id)}
            )
            
            try:
                from core_platform.services.connect_iq.mcp.oauth_handler import MicrosoftOAuthHandler
                
                oauth_handler = MicrosoftOAuthHandler()
                token_response = await oauth_handler.refresh_access_token(refresh_token)
                
                access_token = token_response.get("access_token")
                
                if access_token:
                    # Store the new access token in Redis for future use
                    try:
                        redis_client = await token_manager._get_redis_client()
                        redis_key = token_manager._get_redis_key(user_integration_id, "access")
                        ttl = token_response.get("expires_in", 3600) - 300  # 5 min buffer
                        await redis_client.setex(redis_key, ttl, access_token)
                        
                        logger.info(
                            "Successfully refreshed and cached access token for Azure AD revocation",
                            extra={"request_id": request_id}
                        )
                    except Exception as cache_error:
                        # Log but continue - we have the token even if caching failed
                        logger.warning(
                            f"Failed to cache refreshed token (continuing anyway): {cache_error}",
                            extra={"request_id": request_id}
                        )
                else:
                    result["message"] = "Failed to refresh access token: no access_token in response"
                    logger.warning(
                        "Cannot revoke from Azure AD: token refresh returned no access token",
                        extra={"request_id": request_id}
                    )
                    return result
                    
            except Exception as refresh_error:
                result["message"] = f"Token refresh failed: {str(refresh_error)}"
                logger.warning(
                    f"Cannot revoke from Azure AD: token refresh failed - {refresh_error}",
                    extra={"request_id": request_id},
                    exc_info=True
                )
                return result
        
        # If we still don't have an access token after trying refresh, check if refresh token exists
        if not access_token:
            if not refresh_token:
                result["message"] = "No access token or refresh token available. Cannot revoke from Azure AD."
                logger.warning(
                    "Cannot revoke from Azure AD: no tokens available (access token missing and refresh token not found)",
                    extra={
                        "request_id": request_id,
                        "user_integration_id": str(user_integration_id),
                        "note": "This may happen if tokens were already deleted in a previous operation"
                    }
                )
                return result
            else:
                # We have refresh token but refresh failed above - should not reach here
                result["message"] = "Failed to obtain access token despite having refresh token"
                logger.error(
                    "Unexpected state: refresh token exists but access token unavailable",
                    extra={"request_id": request_id, "user_integration_id": str(user_integration_id)}
                )
                return result
        
        client_id = settings.MICROSOFT_CLIENT_ID
        
        if not client_id:
            result["message"] = "Microsoft client ID not configured"
            logger.warning("Cannot revoke from Azure AD: no client ID configured", extra={"request_id": request_id})
            return result
        
        async with httpx.AsyncClient() as client:
            # Step 1: Get the Service Principal Object ID from the Application ID
            # The oauth2PermissionGrants API requires the service principal object ID, not the app ID
            sp_url = "https://graph.microsoft.com/v1.0/servicePrincipals"
            sp_params = {
                "$filter": f"appId eq '{client_id}'",
                "$select": "id,appId,displayName"
            }
            
            logger.info(
                f"Looking up service principal for appId={client_id}",
                extra={"request_id": request_id}
            )
            
            sp_response = await client.get(
                sp_url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json"
                },
                params=sp_params,
                timeout=10.0
            )
            
            if sp_response.status_code == 403:
                result["message"] = "Insufficient permissions to read service principals. Requires Application.Read.All or Directory.Read.All scope."
                result["method"] = "graph_api_insufficient_permissions"
                logger.warning(
                    "Insufficient permissions to read service principals",
                    extra={"request_id": request_id}
                )
                return result
            
            if sp_response.status_code != 200:
                result["message"] = f"Failed to lookup service principal: {sp_response.status_code}"
                logger.error(
                    f"Failed to lookup service principal: {sp_response.status_code} - {sp_response.text}",
                    extra={"request_id": request_id}
                )
                return result
            
            sp_data = sp_response.json().get("value", [])
            if not sp_data:
                result["message"] = f"Service principal not found for appId {client_id}"
                logger.error(
                    f"Service principal not found for appId {client_id}",
                    extra={"request_id": request_id}
                )
                return result
            
            service_principal_id = sp_data[0]["id"]
            logger.info(
                f"Found service principal: id={service_principal_id}, displayName={sp_data[0].get('displayName')}",
                extra={"request_id": request_id}
            )
            
            # Step 2: Find OAuth2 permission grants for our app and this user
            list_url = "https://graph.microsoft.com/v1.0/oauth2PermissionGrants"
            list_params = {
                "$filter": f"clientId eq '{service_principal_id}' and principalId eq '{user_object_id}'"
            }
            
            logger.info(
                f"Searching for permission grants: servicePrincipalId={service_principal_id}, principalId={user_object_id}",
                extra={"request_id": request_id}
            )
            
            list_response = await client.get(
                list_url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json"
                },
                params=list_params,
                timeout=10.0
            )
            
            if list_response.status_code == 403:
                result["message"] = "Insufficient permissions to revoke from Azure AD. Requires DelegatedPermissionGrant.ReadWrite.All scope."
                result["method"] = "graph_api_insufficient_permissions"
                logger.warning(
                    "Insufficient permissions to list OAuth2 grants. User token doesn't have DelegatedPermissionGrant.ReadWrite.All",
                    extra={"request_id": request_id}
                )
                return result
            
            if list_response.status_code != 200:
                result["message"] = f"Failed to list permission grants: {list_response.status_code}"
                logger.error(
                    f"Failed to list OAuth2 permission grants: {list_response.status_code} - {list_response.text}",
                    extra={"request_id": request_id}
                )
                return result
            
            grants = list_response.json().get("value", [])
            
            if not grants:
                result["success"] = True
                result["method"] = "graph_api_no_grants_found"
                result["message"] = "No permission grants found (already revoked or never granted)"
                logger.info("No OAuth2 permission grants found to revoke", extra={"request_id": request_id})
                return result
            
            # Azure typically has one grant per app+user combination
            # If there are multiple, we'll process each one
            logger.info(f"Found {len(grants)} permission grant(s)", extra={"request_id": request_id})
            
            # Step 3: Update or delete grants based on scopes_to_remove
            processed_count = 0
            scopes_removed_list = []
            
            for grant in grants:
                grant_id = grant.get("id")
                current_scope_string = grant.get("scope", "")
                current_scopes = set(s.strip() for s in current_scope_string.split() if s.strip())
                
                logger.info(
                    f"Processing grant {grant_id} with current scopes: {current_scopes}",
                    extra={"request_id": request_id}
                )
                
                # If scopes_to_remove is None or empty, delete the entire grant
                if not scopes_to_remove:
                    logger.info(
                        f"Deleting entire permission grant {grant_id}",
                        extra={"request_id": request_id}
                    )
                    
                    delete_response = await client.delete(
                        f"https://graph.microsoft.com/v1.0/oauth2PermissionGrants/{grant_id}",
                        headers={
                            "Authorization": f"Bearer {access_token}"
                        },
                        timeout=10.0
                    )
                    
                    if delete_response.status_code == 204:
                        processed_count += 1
                        scopes_removed_list.extend(current_scopes)
                        logger.info(
                            f"✅ Successfully deleted permission grant {grant_id}",
                            extra={"request_id": request_id}
                        )
                    else:
                        logger.warning(
                            f"Failed to delete grant {grant_id}: {delete_response.status_code} - {delete_response.text}",
                            extra={"request_id": request_id}
                        )
                else:
                    # Remove only specified scopes that actually exist in Azure AD
                    scopes_actually_removed = current_scopes & scopes_to_remove
                    remaining_scopes = current_scopes - scopes_to_remove
                    
                    if not scopes_actually_removed:
                        # This is OK - it means those scopes weren't actually granted in Azure AD
                        # Maybe user didn't consent, or admin consent wasn't given
                        logger.info(
                            f"No matching scopes to remove from grant {grant_id}. "
                            f"Requested to remove: {scopes_to_remove}, but Azure AD grant has: {current_scopes}. "
                            f"This is normal if those scopes weren't granted during consent.",
                            extra={"request_id": request_id}
                        )
                        continue
                    
                    logger.info(
                        f"Removing scopes {scopes_actually_removed} from grant {grant_id}. "
                        f"Remaining: {remaining_scopes}",
                        extra={"request_id": request_id}
                    )
                    
                    if remaining_scopes:
                        # Update the grant with remaining scopes
                        new_scope_string = " ".join(sorted(remaining_scopes))
                        
                        patch_response = await client.patch(
                            f"https://graph.microsoft.com/v1.0/oauth2PermissionGrants/{grant_id}",
                            headers={
                                "Authorization": f"Bearer {access_token}",
                                "Content-Type": "application/json"
                            },
                            json={
                                "scope": new_scope_string
                            },
                            timeout=10.0
                        )
                        
                        # Azure AD returns 204 (No Content) for successful PATCH, or sometimes 200 (OK)
                        if patch_response.status_code in (200, 204):
                            processed_count += 1
                            scopes_removed_list.extend(scopes_actually_removed)
                            logger.info(
                                f"✅ Successfully updated grant {grant_id} to remove scopes: {scopes_actually_removed}",
                                extra={"request_id": request_id}
                            )
                        else:
                            logger.warning(
                                f"Failed to update grant {grant_id}: {patch_response.status_code} - {patch_response.text}",
                                extra={"request_id": request_id}
                            )
                    else:
                        # No scopes remaining, delete the grant entirely
                        logger.info(
                            f"All scopes removed from grant {grant_id}, deleting it",
                            extra={"request_id": request_id}
                        )
                        
                        delete_response = await client.delete(
                            f"https://graph.microsoft.com/v1.0/oauth2PermissionGrants/{grant_id}",
                            headers={
                                "Authorization": f"Bearer {access_token}"
                            },
                            timeout=10.0
                        )
                        
                        if delete_response.status_code == 204:
                            processed_count += 1
                            scopes_removed_list.extend(scopes_actually_removed)
                            logger.info(
                                f"✅ Successfully deleted permission grant {grant_id}",
                                extra={"request_id": request_id}
                            )
                        else:
                            logger.warning(
                                f"Failed to delete grant {grant_id}: {delete_response.status_code} - {delete_response.text}",
                                extra={"request_id": request_id}
                            )
            
            # Calculate scopes removed list first
            scopes_removed = list(set(scopes_removed_list))
            
            # Success if we processed any grants OR if there were no scopes to remove (already not present)
            # If scopes weren't in Azure AD to begin with, that's OK - they're effectively "removed"
            if scopes_to_remove:
                # Check if any requested scopes exist in Azure AD
                all_azure_scopes = set()
                for grant in grants:
                    grant_scope_string = grant.get("scope", "")
                    all_azure_scopes.update(s.strip() for s in grant_scope_string.split() if s.strip())
                
                matching_scopes = scopes_to_remove & all_azure_scopes
                if matching_scopes and processed_count > 0:
                    result["success"] = True
                    result["message"] = f"Removed scopes {scopes_removed} from Azure AD"
                elif matching_scopes and processed_count == 0:
                    result["success"] = False
                    result["message"] = f"Failed to remove scopes {scopes_to_remove} from Azure AD (API call failed)"
                else:
                    # Requested scopes don't exist in Azure AD - not a failure, just means they weren't granted
                    result["success"] = True
                    result["message"] = f"Scopes {scopes_to_remove} were not present in Azure AD (likely not granted during consent). No action needed."
                    scopes_removed = []  # No scopes were actually removed since they weren't there
            else:
                result["success"] = processed_count > 0
                result["message"] = f"Deleted {processed_count} permission grant(s) from Azure AD"
            
            result["method"] = "graph_api_updated" if scopes_to_remove else "graph_api_deleted"
            result["grants_processed"] = processed_count
            result["scopes_removed"] = scopes_removed
            
            return result
                
    except Exception as e:
        result["message"] = f"Exception during revocation: {str(e)}"
        logger.error(
            f"Failed to revoke permissions from Azure AD: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        return result


# ============================================================================
# MSAL Integration (Frontend-Acquired Token)
# ============================================================================

@router.post(
    "/register-integration",
    response_model=OAuthCallbackResponse,
    summary="Register Microsoft integration from MSAL token",
    description="Register integration using MSAL-acquired token from frontend (recommended)"
)
@limiter.limit("10 per minute")
async def register_msal_integration(
    request: Request,
    body: RegisterMSALIntegrationRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> OAuthCallbackResponse:
    """
    Register Microsoft 365 integration using MSAL-acquired token.
    
    This endpoint is designed for frontend MSAL flows where the frontend
    acquires tokens via Microsoft Graph Client and sends them to backend.
    
    Flow:
    1. Frontend uses @microsoft/microsoft-graph-client to acquire token
    2. Frontend sends access token + scopes to this endpoint
    3. Backend validates token by calling Microsoft Graph API
    4. Backend stores encrypted token in database
    5. Returns integration ID for future API calls
    
    This is the recommended approach - consistent with Azure SSO.
    """
    try:
        # Validate token by calling Microsoft Graph /me endpoint
        import httpx
        
        headers = {"Authorization": f"Bearer {body.access_token}"}
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://graph.microsoft.com/v1.0/me",
                headers=headers,
                timeout=10.0
            )
            
            if response.status_code != 200:
                logger.error(
                    f"Token validation failed: {response.status_code} - {response.text}",
                    extra={"request_id": request_id}
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired access token"
                )
            
            # Token is valid - get user info
            graph_user_info = response.json()
            logger.info(
                f"Validated token for Microsoft user: {graph_user_info.get('mail') or graph_user_info.get('userPrincipalName')}",
                extra={"request_id": request_id}
            )
        
        # Get Microsoft 365 provider
        integration_manager = IntegrationManager(session)
        provider = await integration_manager.get_provider_by_name("microsoft_365")
        
        if not provider:
            # Automatically seed the provider instead of raising error
            logger.info("Microsoft 365 provider not found. Auto-seeding during MSAL registration...")
            
            from scripts.connect_iq.seed_microsoft_provider import ensure_microsoft_provider_exists
            provider = await ensure_microsoft_provider_exists(session)
            
            logger.info(f"✅ Microsoft 365 provider auto-created (ID: {provider.id}) during MSAL registration")
        
        # Check if integration already exists
        existing = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if existing and str(existing.status) == "connected":
            # Update existing integration
            logger.info(
                f"Updating existing Microsoft integration for user {current_user.id}",
                extra={"request_id": request_id}
            )
            
            # Update fields
            await integration_manager.update_integration_status(
                existing.id,
                status="connected"
            )
            
            # Update metadata
            metadata = {
                **(existing.provider_metadata or {}),
                **(body.account_info or {}),
                **graph_user_info,  # Add Graph API user info
                "last_updated": datetime.now(timezone.utc).isoformat(),
                "connection_method": "msal_frontend"
            }
            
            existing.provider_metadata = metadata
            existing.consent_granted_at = datetime.now(timezone.utc)
            
            integration = existing
        else:
            # Create new integration
            logger.info(
                f"Creating new Microsoft integration for user {current_user.id}",
                extra={"request_id": request_id}
            )
            
            metadata = {
                **(body.account_info or {}),
                **graph_user_info,  # Store Graph API user info
                "connection_method": "msal_frontend",
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            
            # Get account_id from user
            account_id = getattr(current_user, 'account_id', None)
            if not account_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="User account not found"
                )
            
            integration = await integration_manager.create_integration(
                user_id=current_user.id,
                account_id=account_id,
                provider_id=provider.id,
                scopes=body.scopes,
                metadata=metadata
            )
        
        # Store tokens (access token only - MSAL doesn't expose refresh token)
        token_manager = TokenManager(session, redis_client=None)
        
        account_id = getattr(current_user, 'account_id', None)
        if account_id:
            await token_manager.store_tokens(
                user_integration_id=integration.id,
                account_id=account_id,
                access_token=body.access_token,
                refresh_token=None,  # MSAL doesn't expose refresh token
                expires_in=body.expires_in,
                scopes=body.scopes
            )
        
        # Commit handled by session lifecycle
        
        logger.info(
            f"Successfully registered Microsoft integration via MSAL for user {current_user.id}",
            extra={"request_id": request_id}
        )
        
        return OAuthCallbackResponse(
            success=True,
            integration_id=integration.id,
            provider_name="microsoft_365",
            scopes=body.scopes,
            message="Microsoft 365 integration connected successfully"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to register MSAL integration: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to register Microsoft integration"
        )


@router.get(
    "/services",
    summary="Get available Microsoft services",
    description="List all Microsoft services and their connection status"
)
@limiter.limit("60 per minute")
async def get_microsoft_services(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Get all available Microsoft services and their individual connection status.
    
    Returns list of services (Outlook, Teams, OneDrive) with:
    - Connection status for each service
    - Required scopes
    - Available features
    """
    try:
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        # Define available services
        services = [
            {
                "id": "outlook",
                "name": "Outlook",
                "description": "Send and receive emails, manage calendar",
                "icon": "📧",
                "capabilities": ["email", "calendar"],
                "required_scopes": ["User.Read", "Mail.Read", "Mail.Send", "Mail.ReadWrite", "offline_access"]
            },
            {
                "id": "teams",
                "name": "Microsoft Teams",
                "description": "Access teams, channels, and messages",
                "icon": "💬",
                "capabilities": ["teams", "chat", "channels"],
                "required_scopes": ["User.Read", "Team.ReadBasic.All", "ChannelMessage.Read.All", "Chat.ReadWrite.All", "Chat.Read", "offline_access"]
            },
            {
                "id": "onedrive",
                "name": "OneDrive",
                "description": "Access and manage files",
                "icon": "📁",
                "capabilities": ["files", "storage"],
                "required_scopes": ["User.Read", "Files.Read", "Files.ReadWrite", "offline_access"]
            }
        ]
        
        # Get enabled services from metadata
        enabled_services = []
        if integration and integration.provider_metadata:
            enabled_services = integration.provider_metadata.get("enabled_services", [])
        
        # Build response with connection status
        services_status = []
        for service in services:
            is_connected = service["id"] in enabled_services
            
            services_status.append({
                **service,
                "connected": is_connected,
                "status": "connected" if is_connected else "not_connected"
            })
        
        return {
            "provider": "microsoft_365",
            "provider_connected": integration is not None and str(integration.status) == "connected",
            "services": services_status
        }
        
    except Exception as e:
        logger.error(
            f"Failed to get Microsoft services: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get Microsoft services"
        )


@router.post(
    "/services/{service_id}/connect",
    summary="Connect individual Microsoft service",
    description="Connect a specific Microsoft service (outlook, teams, onedrive)"
)
@limiter.limit("10 per minute")
async def connect_microsoft_service(
    request: Request,
    service_id: str,
    body: RegisterMSALIntegrationRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Connect a specific Microsoft service.
    
    Services:
    - outlook: Email and calendar
    - teams: Teams, channels, chat
    - onedrive: File storage
    
    This updates the integration to enable the specific service.
    """
    try:
        # Validate service_id
        valid_services = ["outlook", "teams", "onedrive"]
        if service_id not in valid_services:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid service_id. Must be one of: {', '.join(valid_services)}"
            )
        
        # Validate token by calling Microsoft Graph /me endpoint
        import httpx
        
        headers = {"Authorization": f"Bearer {body.access_token}"}
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://graph.microsoft.com/v1.0/me",
                headers=headers,
                timeout=10.0
            )
            
            if response.status_code != 200:
                logger.error(
                    f"Token validation failed: {response.status_code}",
                    extra={"request_id": request_id}
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired access token"
                )
            
            graph_user_info = response.json()
        
        # Get Microsoft 365 provider
        integration_manager = IntegrationManager(session)
        provider = await integration_manager.get_provider_by_name("microsoft_365")
        
        if not provider:
            # Automatically seed the provider instead of raising error
            logger.info(f"Microsoft 365 provider not found. Auto-seeding during {service_id} service connection...")
            
            from scripts.connect_iq.seed_microsoft_provider import ensure_microsoft_provider_exists
            provider = await ensure_microsoft_provider_exists(session)
            
            logger.info(f"✅ Microsoft 365 provider auto-created (ID: {provider.id}) during service connection")
        
        # Get or create integration
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if integration:
            # Update existing integration - add service to enabled_services
            # This handles both: 1) Azure SSO created integration, 2) Already has services
            metadata = integration.provider_metadata or {}
            
            # Preserve existing Azure SSO metadata
            existing_azure_data = {
                "azure_id": metadata.get("azure_id"),
                "tenant_id": metadata.get("tenant_id"),
                "display_name": metadata.get("display_name"),
                "auth_flow": metadata.get("auth_flow"),
                "created_via": metadata.get("created_via"),
            }
            
            # Get or initialize service tracking
            enabled_services = set(metadata.get("enabled_services", []))
            enabled_services.add(service_id)
            
            # Update metadata - merge new data with existing
            metadata.update({
                # Keep Azure SSO data
                **{k: v for k, v in existing_azure_data.items() if v is not None},
                
                # Add/update Graph API user info
                **graph_user_info,
                
                # Service tracking
                "enabled_services": list(enabled_services),
                f"{service_id}_connected_at": datetime.now(timezone.utc).isoformat(),
                "last_updated": datetime.now(timezone.utc).isoformat(),
                
                # Connection method (update if not set)
                "connection_method": metadata.get("connection_method", "msal_frontend"),
            })
            
            # Update scopes (merge with existing)
            existing_scopes = set(integration.scopes or [])
            new_scopes = existing_scopes.union(set(body.scopes))
            metadata["active_scopes"] = list(new_scopes)
            
            # Track per-service scopes
            service_scopes = metadata.get("service_scopes", {})
            service_scopes[service_id] = body.scopes
            metadata["service_scopes"] = service_scopes
            
            logger.info(
                f"About to update integration {integration.id} with metadata",
                extra={
                    "request_id": request_id,
                    "old_metadata_keys": list((integration.provider_metadata or {}).keys()),
                    "new_metadata_keys": list(metadata.keys()),
                    "enabled_services": metadata.get("enabled_services"),
                    "active_scopes_count": len(metadata.get("active_scopes", []))
                }
            )
            
            # Update integration using SQL statement (ensures metadata is saved)
            # SQLAlchemy doesn't track JSON field changes automatically
            from sqlalchemy import update as sql_update
            from core_platform.entities.integrations.user_integration import UserIntegration
            
            stmt = (
                sql_update(UserIntegration)
                .where(UserIntegration.id == integration.id)
                .values(
                    provider_metadata=metadata,
                    scopes=list(new_scopes),  # ✅ Update scopes column too!
                    consent_granted_at=datetime.now(timezone.utc),
                    status="connected",
                    updated_at=datetime.now(timezone.utc)
                )
            )
            result = await session.execute(stmt)
            await session.flush()
            
            logger.info(
                f"SQL UPDATE executed: {result.rowcount} rows affected",
                extra={"request_id": request_id}
            )
            
            # Refresh the integration object to get updated values
            await session.refresh(integration)
            
            logger.info(
                f"After refresh - metadata keys: {list((integration.provider_metadata or {}).keys())}, "
                f"scopes count: {len(integration.scopes or [])}",
                extra={
                    "request_id": request_id,
                    "scopes": integration.scopes or []
                }
            )
            
            logger.info(
                f"Updated integration for {service_id}: added {len(body.scopes)} scopes. "
                f"Total services: {len(enabled_services)}, Total scopes: {len(new_scopes)}",
                extra={
                    "request_id": request_id,
                    "enabled_services": list(enabled_services),
                    "preserved_azure_sso": bool(existing_azure_data.get("auth_flow"))
                }
            )
            
        else:
            # Create new integration
            account_id = getattr(current_user, 'account_id', None)
            if not account_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="User account not found"
                )
            
            metadata = {
                **(body.account_info or {}),
                **graph_user_info,
                "enabled_services": [service_id],
                f"{service_id}_connected_at": datetime.now(timezone.utc).isoformat(),
                "connection_method": "msal_frontend",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "active_scopes": body.scopes,
                "service_scopes": {
                    service_id: body.scopes
                }
            }
            
            integration = await integration_manager.create_integration(
                user_id=current_user.id,
                account_id=account_id,
                provider_id=provider.id,
                scopes=body.scopes,
                metadata=metadata
            )
            
            new_scopes = set(body.scopes)
            
            logger.info(
                f"Created new integration for {service_id} with {len(body.scopes)} scopes",
                extra={"request_id": request_id}
            )
        
        # Store tokens
        token_manager = TokenManager(session, redis_client=None)
        account_id = getattr(current_user, 'account_id', None)
        
        if account_id:
            await token_manager.store_tokens(
                user_integration_id=integration.id,
                account_id=account_id,
                access_token=body.access_token,
                refresh_token=None,
                expires_in=body.expires_in,
                scopes=list(new_scopes)
            )
        
        # Commit handled by session lifecycle
        
        logger.info(
            f"Connected {service_id} service for user {current_user.id}",
            extra={"request_id": request_id}
        )
        
        return {
            "success": True,
            "service": service_id,
            "integration_id": str(integration.id),
            "message": f"{service_id.capitalize()} connected successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to connect {service_id} service: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to connect {service_id} service"
        )


@router.delete(
    "/services/{service_id}/disconnect",
    summary="Disconnect individual Microsoft service",
    description="Disconnect a specific Microsoft service"
)
@limiter.limit("10 per minute")
async def disconnect_microsoft_service(
    request: Request,
    service_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Disconnect a specific Microsoft service.
    
    This removes the service from enabled_services but keeps the integration
    active if other services are still connected.
    """
    try:
        # Validate service_id
        valid_services = ["outlook", "teams", "onedrive"]
        if service_id not in valid_services:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid service_id. Must be one of: {', '.join(valid_services)}"
            )
        
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 integration not found"
            )
        
        # Define service-specific scopes
        service_specific_scopes = {
            "outlook": [
                "Mail.Read",
                "Mail.Send",
                "Mail.ReadWrite",
                "Calendars.Read",
                "Calendars.ReadWrite"
            ],
            "teams": [
                "Team.ReadBasic.All",
                "TeamSettings.Read.All",
                "TeamSettings.ReadWrite.All",
                "ChannelMessage.Read.All",
                "ChannelMessage.Send",
                "Chat.Read",
                "Chat.ReadWrite",
                "Chat.ReadWrite.All",
            ],
            "onedrive": [
                "Files.Read",
                "Files.Read.All",
                "Files.ReadWrite",
                "Files.ReadWrite.All"
            ]
        }
        
        # Common scopes that should never be removed
        common_scopes = {"User.Read", "offline_access"}
        
        # Remove service from enabled_services
        metadata = integration.provider_metadata or {}
        enabled_services = set(metadata.get("enabled_services", []))
        
        if service_id not in enabled_services:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{service_id} is not connected"
            )
        
        enabled_services.remove(service_id)
        
        # Update metadata
        metadata["enabled_services"] = list(enabled_services)
        metadata[f"{service_id}_disconnected_at"] = datetime.now(timezone.utc).isoformat()
        metadata["last_updated"] = datetime.now(timezone.utc).isoformat()
        
        # Get scopes that were ACTUALLY granted for this service (from when it was connected)
        # This is more accurate than assuming based on service definitions
        service_scopes_map = metadata.get("service_scopes", {})
        service_actual_scopes = set(service_scopes_map.get(service_id, []))
        
        # Fallback to service-specific scope definitions if we don't have actual scopes recorded
        if not service_actual_scopes:
            service_actual_scopes = set(service_specific_scopes.get(service_id, []))
            logger.info(
                f"No stored scopes for service {service_id}, using service definition scopes",
                extra={"request_id": request_id}
            )
        
        # Remove service-specific scopes
        current_scopes = set(integration.scopes or [])
        scopes_to_remove = service_actual_scopes  # Use actual scopes that were granted
        
        # Calculate which scopes are still needed by remaining services
        scopes_still_needed = set(common_scopes)
        for remaining_service in enabled_services:
            remaining_service_scopes = set(service_scopes_map.get(remaining_service, []))
            if not remaining_service_scopes:
                # Fallback to service definitions
                remaining_service_scopes = set(service_specific_scopes.get(remaining_service, []))
            scopes_still_needed.update(remaining_service_scopes)
        
        # Only remove scopes that are no longer needed
        actually_removed = scopes_to_remove - scopes_still_needed
        new_scopes = (current_scopes - scopes_to_remove) | scopes_still_needed
        
        # Update metadata with scope information
        metadata["active_scopes"] = list(new_scopes)
        metadata["removed_scopes"] = list(actually_removed)
        
        # Remove service from service_scopes mapping (already have service_scopes_map from above)
        if service_id in service_scopes_map:
            del service_scopes_map[service_id]
        metadata["service_scopes"] = service_scopes_map
        
        logger.info(
            f"Disconnecting {service_id}. Removing scopes: {actually_removed}. "
            f"Remaining scopes: {new_scopes}",
            extra={"request_id": request_id}
        )
        
        # If no services left, disconnect entire integration
        new_status = "disconnected" if len(enabled_services) == 0 else "connected"
        if len(enabled_services) == 0:
            metadata["active_scopes"] = []
            metadata["all_services_disconnected_at"] = datetime.now(timezone.utc).isoformat()
        
        # Revoke permissions from Azure AD by deleting OAuth2 permission grants
        # This ACTUALLY removes the permissions from Microsoft Azure AD
        token_manager = TokenManager(session, redis_client=None)
        revocation_result = None
        
        try:
            # Get Azure AD user object ID from metadata
            user_object_id = metadata.get("azure_id")
            
            if user_object_id:
                logger.info(
                    f"Attempting to revoke permissions from Azure AD for user {user_object_id}",
                    extra={"request_id": request_id}
                )
                
                # Call Graph API to update/delete OAuth2 permission grants
                # Pass the scopes that should be removed from Azure AD
                revocation_result = await _revoke_permissions_from_azure_ad(
                    user_integration_id=integration.id,
                    user_object_id=user_object_id,
                    session=session,
                    scopes_to_remove=actually_removed,
                    request_id=request_id
                )
                
                if revocation_result.get("success"):
                    logger.info(
                        f"✅ Successfully revoked permissions from Azure AD: {revocation_result.get('message')}",
                        extra={"request_id": request_id}
                    )
                else:
                    logger.warning(
                        f"⚠️  Could not revoke permissions from Azure AD: {revocation_result.get('message')}",
                        extra={"request_id": request_id}
                    )
            else:
                logger.warning(
                    f"No Azure user object ID found in metadata, cannot revoke from Azure AD",
                    extra={"request_id": request_id}
                )
        except Exception as e:
            # Log but don't fail - we still want to disconnect locally
            logger.error(
                f"Failed to revoke permissions from Azure AD (continuing with disconnect): {e}",
                extra={"request_id": request_id},
                exc_info=True
            )
        
        # NOTE: We do NOT remove tokens during service disconnect
        # Tokens (both access and refresh) are preserved to enable:
        # 1. Azure AD revocation on subsequent disconnects
        # 2. Reconnecting services without re-authentication
        # 3. Proper cleanup when user explicitly revokes integration
        #
        # Tokens will naturally expire or can be manually revoked via the integration disconnect endpoint
        logger.info(
            f"Tokens preserved in storage for service {service_id}. "
            f"Remaining services: {enabled_services if len(enabled_services) > 0 else 'none'}",
            extra={"request_id": request_id}
        )
        
        # Update using SQL statement to ensure JSON field is saved
        from sqlalchemy import update as sql_update
        from core_platform.entities.integrations.user_integration import UserIntegration
        
        stmt = (
            sql_update(UserIntegration)
            .where(UserIntegration.id == integration.id)
            .values(
                provider_metadata=metadata,
                scopes=list(new_scopes) if len(enabled_services) > 0 else [],  # ✅ Update scopes column too!
                status=new_status,
                updated_at=datetime.now(timezone.utc)
            )
        )
        result = await session.execute(stmt)
        await session.flush()
        
        logger.info(
            f"SQL UPDATE executed for disconnect: {result.rowcount} rows affected",
            extra={"request_id": request_id}
        )
        
        # Commit handled by session lifecycle
        
        logger.info(
            f"Disconnected {service_id} service for user {current_user.id}. "
            f"Removed {len(actually_removed)} scopes, {len(new_scopes)} scopes remaining",
            extra={"request_id": request_id}
        )
        
        # Build response with Azure AD revocation details
        response_data = {
            "success": True,
            "service": service_id,
            "message": f"{service_id.capitalize()} disconnected successfully",
            "remaining_services": list(enabled_services),
            "removed_scopes": list(actually_removed),
            "active_scopes": list(new_scopes) if len(enabled_services) > 0 else [],
            
            # Tell frontend about token preservation
            "frontend_action": {
                "clear_msal_cache": False,
                "force_consent_on_reconnect": False,
                "reason": "Tokens preserved in database. Service can be reconnected without re-authentication."
            },
            
            # Azure AD permission revocation details
            "azure_ad_revocation": revocation_result if revocation_result else {
                "success": False,
                "message": "No Azure AD user object ID found, permissions not revoked from Azure AD"
            },
            
            # Provide manual revocation option
            "info": {
                "note": "Service disconnected locally. Tokens preserved for reconnection and Azure AD operations.",
                "manual_revocation_url": "https://myapps.microsoft.com",
                "token_expiry": "Tokens are preserved. Access tokens expire within 1 hour, refresh token remains valid."
            }
        }
        
        # Add additional info if Azure AD revocation succeeded
        if revocation_result and revocation_result.get("success"):
            response_data["info"]["note"] = "✅ Permissions removed from both our database AND Azure AD."
            response_data["info"]["azure_ad_grants_deleted"] = revocation_result.get("grants_deleted", 0)
        elif revocation_result and revocation_result.get("method") == "graph_api_insufficient_permissions":
            response_data["info"]["note"] = "⚠️  Permissions removed from our database. Could not revoke from Azure AD (requires DelegatedPermissionGrant.ReadWrite.All scope). You can manually revoke at the URL below."
        
        return response_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to disconnect {service_id} service: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to disconnect {service_id} service"
        )


@router.get(
    "/integration-status",
    summary="Check Microsoft integration status",
    description="Check if user has connected Microsoft 365 integration"
)
@limiter.limit("60 per minute")
async def get_integration_status(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Check if user has Microsoft 365 integration connected.
    
    Returns connection status, scopes, and metadata.
    """
    try:
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            return {
                "connected": False,
                "provider_name": "microsoft_365",
                "message": "Microsoft 365 not connected"
            }
        
        # Safely access attributes
        consent_time = None
        if hasattr(integration, 'consent_granted_at') and integration.consent_granted_at:
            consent_time = integration.consent_granted_at.isoformat()
        
        return {
            "connected": str(integration.status) == "connected",
            "integration_id": str(integration.id),
            "provider_name": "microsoft_365",
            "status": str(integration.status),
            "scopes": integration.scopes or [],
            "consent_granted_at": consent_time,
            "metadata": integration.provider_metadata or {},
            "message": f"Microsoft 365 {integration.status}"
        }
        
    except Exception as e:
        logger.error(
            f"Failed to get integration status: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get integration status"
        )


# ============================================================================
# OAuth Callback (Backend Flow - Alternative)
# ============================================================================

@router.get(
    "/callback",
    response_model=OAuthCallbackResponse,
    summary="Microsoft OAuth callback (backend flow)",
    description="Handle OAuth callback from Microsoft (alternative to MSAL frontend flow)"
)
@limiter.limit("10 per minute")
async def microsoft_oauth_callback(
    request: Request,
    code: str = Query(..., description="Authorization code from Microsoft"),
    state: str = Query(..., description="State parameter for validation"),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> OAuthCallbackResponse:
    """
    Handle OAuth callback from Microsoft.
    
    This endpoint is called by Microsoft after user grants consent.
    It exchanges the authorization code for access/refresh tokens and
    creates the user integration record.
    """
    try:
        oauth_handler = MicrosoftOAuthHandler()
        
        # Exchange authorization code for tokens
        token_response = await oauth_handler.handle_callback(code, state)
        
        # Extract state data
        state_data = token_response["state_data"]
        user_id = UUID(state_data["user_id"])
        provider_id = UUID(state_data["provider_id"])
        
        # Get user's account_id
        from core_platform.repositories import UserRepository
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(user_id)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        account_id = user.account_id
        
        # Create or update user integration
        integration_manager = IntegrationManager(session)
        
        # Parse scopes from token response
        scopes = token_response.get("scope", "").split() if token_response.get("scope") else []
        
        # Create integration
        integration = await integration_manager.create_integration(
            user_id=user_id,
            account_id=account_id,
            provider_id=provider_id,
            scopes=scopes,
            metadata={
                "token_type": token_response.get("token_type", "Bearer"),
                "scope": token_response.get("scope", ""),
                "id_token_present": bool(token_response.get("id_token"))
            }
        )
        
        # Store tokens (redis_client=None means TokenManager creates its own)
        token_manager = TokenManager(session, redis_client=None)
        
        await token_manager.store_tokens(
            user_integration_id=integration.id,
            account_id=account_id,
            access_token=token_response["access_token"],
            refresh_token=token_response.get("refresh_token"),
            expires_in=token_response.get("expires_in", 3600),
            scopes=scopes
        )
        
        # Commit transaction
        # Commit handled by session lifecycle
        
        logger.info(
            f"Microsoft integration completed for user {user_id}",
            extra={"request_id": request_id}
        )
        
        return OAuthCallbackResponse(
            success=True,
            integration_id=integration.id,
            provider_name="microsoft_365",
            scopes=scopes,
            message="Microsoft 365 integration connected successfully"
        )
        
    except OAuthStateError as e:
        logger.error(f"OAuth state validation failed: {e}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OAuth state: {str(e)}"
        )
    except OAuthTokenError as e:
        logger.error(f"OAuth token exchange failed: {e}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth token exchange failed: {str(e)}"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Microsoft OAuth callback failed: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to complete Microsoft integration"
        )


# ============================================================================
# Outlook Endpoints
# ============================================================================

@router.get(
    "/outlook/messages",
    response_model=Dict[str, Any],
    summary="List Outlook messages",
    description="Get user's Outlook email messages"
)
@limiter.limit("60 per minute")
async def list_outlook_messages(
    request: Request,
    folder: str = Query("inbox", description="Folder to list"),
    filter_query: Optional[str] = Query(None, description="OData filter"),
    top: int = Query(10, ge=1, le=100, description="Number of messages"),
    skip: int = Query(0, ge=0, description="Skip messages for pagination"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List user's Outlook email messages.
    
    Requires: Mail.Read scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # List messages
        result = await mcp.outlook.list_messages(
            user_integration_id=integration.id,
            folder=folder,
            filter_query=filter_query,
            top=top,
            skip=skip
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to list Outlook messages: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list Outlook messages"
        )


@router.post(
    "/outlook/send",
    summary="Send Outlook email",
    description="Send email via user's Outlook account"
)
@limiter.limit("30 per minute")
async def send_outlook_email(
    request: Request,
    email: SendEmailRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Send email via user's Outlook account.
    
    Requires: Mail.Send scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Send email
        await mcp.outlook.send_message(
            user_integration_id=integration.id,
            to=email.to,
            subject=email.subject,
            body=email.body,
            body_type=email.body_type,
            cc=email.cc,
            bcc=email.bcc,
            importance=email.importance
        )
        
        return {
            "success": True,
            "message": "Email sent successfully",
            "to": email.to,
            "subject": email.subject
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to send Outlook email: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send email"
        )


@router.get(
    "/outlook/messages/{message_id}",
    summary="Get Outlook message",
    description="Get details of a specific email message"
)
@limiter.limit("60 per minute")
async def get_outlook_message(
    request: Request,
    message_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Get details of a specific email message.
    
    Requires: Mail.Read scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Get message
        message = await mcp.outlook.get_message(
            user_integration_id=integration.id,
            message_id=message_id
        )
        
        return message
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to get Outlook message: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get message"
        )


@router.delete(
    "/outlook/messages/{message_id}",
    summary="Delete Outlook message",
    description="Delete an email message"
)
@limiter.limit("30 per minute")
async def delete_outlook_message(
    request: Request,
    message_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Delete an email message.
    
    Requires: Mail.ReadWrite scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Delete message
        await mcp.outlook.delete_message(
            user_integration_id=integration.id,
            message_id=message_id
        )
        
        return {
            "success": True,
            "message": "Email deleted successfully",
            "message_id": message_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to delete Outlook message: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete message"
        )


@router.get(
    "/outlook/folders",
    summary="List Outlook folders",
    description="Get user's mail folders"
)
@limiter.limit("60 per minute")
async def list_outlook_folders(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List user's Outlook mail folders.
    
    Requires: Mail.Read scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Get folders
        folders = await mcp.outlook.get_folders(
            user_integration_id=integration.id
        )
        
        return {
            "success": True,
            "folders": folders
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to list Outlook folders: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list folders"
        )


@router.post(
    "/outlook/messages/{message_id}/mark-read",
    summary="Mark message as read",
    description="Mark an email message as read or unread"
)
@limiter.limit("60 per minute")
async def mark_message_read(
    request: Request,
    message_id: str,
    is_read: bool = Query(True, description="True for read, False for unread"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Mark email message as read or unread.
    
    Requires: Mail.ReadWrite scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Mark as read/unread
        await mcp.outlook.mark_as_read(
            user_integration_id=integration.id,
            message_id=message_id,
            is_read=is_read
        )
        
        return {
            "success": True,
            "message": f"Message marked as {'read' if is_read else 'unread'}",
            "message_id": message_id,
            "is_read": is_read
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to mark message as read: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update message"
        )


# ============================================================================
# OneDrive Endpoints
# ============================================================================

@router.get(
    "/onedrive/files",
    summary="List OneDrive files",
    description="List files from user's OneDrive"
)
@limiter.limit("60 per minute")
async def list_onedrive_files(
    request: Request,
    path: str = Query("root", description="Folder path to list"),
    top: int = Query(100, ge=1, le=1000, description="Number of items"),
    skip: int = Query(0, ge=0, description="Skip items for pagination"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List files and folders from user's OneDrive.
    
    Requires: Files.Read scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # List files
        result = await mcp.onedrive.list_files(
            user_integration_id=integration.id,
            path=path,
            top=top,
            skip=skip
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to list OneDrive files: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list OneDrive files"
        )


@router.post(
    "/onedrive/folders",
    summary="Create OneDrive folder",
    description="Create a new folder in OneDrive"
)
@limiter.limit("30 per minute")
async def create_onedrive_folder(
    request: Request,
    folder_name: str = Query(..., description="Folder name"),
    parent_path: str = Query("root", description="Parent folder path"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Create a new folder in OneDrive.
    
    Requires: Files.ReadWrite scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Create folder
        result = await mcp.onedrive.create_folder(
            user_integration_id=integration.id,
            folder_name=folder_name,
            parent_path=parent_path
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to create OneDrive folder: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create folder"
        )


@router.delete(
    "/onedrive/items/{item_id}",
    summary="Delete OneDrive item",
    description="Delete a file or folder from OneDrive"
)
@limiter.limit("30 per minute")
async def delete_onedrive_item(
    request: Request,
    item_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Delete a file or folder from OneDrive.
    
    Requires: Files.ReadWrite scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Delete item
        await mcp.onedrive.delete_file(
            user_integration_id=integration.id,
            item_id=item_id
        )
        
        return {
            "success": True,
            "message": "Item deleted successfully",
            "item_id": item_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to delete OneDrive item: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete item"
        )


@router.get(
    "/onedrive/items/{item_id}/download",
    summary="Get OneDrive file download URL",
    description="Get download URL for a OneDrive file"
)
@limiter.limit("60 per minute")
async def get_onedrive_download_url(
    request: Request,
    item_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Get download URL for a OneDrive file.
    
    Requires: Files.Read scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Get download URL
        result = await mcp.onedrive.download_file(
            user_integration_id=integration.id,
            item_id=item_id
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to get OneDrive download URL: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get download URL"
        )


# ============================================================================
# Teams Endpoints
# ============================================================================

@router.get(
    "/teams",
    summary="List Teams",
    description="Get list of teams user is a member of"
)
@limiter.limit("60 per minute")
async def list_teams(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List teams user is a member of.
    
    Requires: Team.ReadBasic.All scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # List teams
        teams_list = await mcp.teams.list_teams(
            user_integration_id=integration.id
        )
        
        return {
            "success": True,
            "teams": teams_list
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to list Teams: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list Teams"
        )


@router.get(
    "/teams/{team_id}/channels",
    summary="List Team channels",
    description="Get channels in a team"
)
@limiter.limit("60 per minute")
async def list_team_channels(
    request: Request,
    team_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List channels in a team.
    
    Requires: Team.ReadBasic.All scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # List channels
        channels_list = await mcp.teams.list_channels(
            user_integration_id=integration.id,
            team_id=team_id
        )
        
        return {
            "success": True,
            "channels": channels_list
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to list channels: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list channels"
        )


@router.get(
    "/teams/{team_id}/channels/{channel_id}/messages",
    summary="List channel messages",
    description="Get messages from a Teams channel"
)
@limiter.limit("60 per minute")
async def list_channel_messages(
    request: Request,
    team_id: str,
    channel_id: str,
    top: int = Query(50, ge=1, le=50, description="Number of messages"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List messages in a Teams channel.
    
    Requires: ChannelMessage.Read.All scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # List messages
        messages_list = await mcp.teams.list_channel_messages(
            user_integration_id=integration.id,
            team_id=team_id,
            channel_id=channel_id,
            top=top
        )
        
        return {
            "success": True,
            "messages": messages_list
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to list channel messages: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list messages"
        )


@router.post(
    "/teams/{team_id}/channels/{channel_id}/messages",
    summary="Send channel message",
    description="Send message to a Teams channel"
)
@limiter.limit("30 per minute")
async def send_channel_message(
    request: Request,
    team_id: str,
    channel_id: str,
    message: str = Query(..., description="Message content"),
    content_type: str = Query("text", description="Content type (text or html)"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Send message to a Teams channel.
    
    Requires: ChannelMessage.Send scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Send message
        result = await mcp.teams.send_channel_message(
            user_integration_id=integration.id,
            team_id=team_id,
            channel_id=channel_id,
            message=message,
            content_type=content_type
        )
        
        return {
            "success": True,
            "message": "Message sent successfully",
            "message_id": result.get("id")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to send channel message: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send message"
        )


@router.get(
    "/teams/chats",
    summary="List user's chats",
    description="Get list of user's 1:1 and group chats"
)
@limiter.limit("60 per minute")
async def list_chats(
    request: Request,
    top: int = Query(50, ge=1, le=50, description="Number of chats"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    List user's chats.
    
    Requires: Chat.Read scope
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # List chats
        chats_list = await mcp.teams.list_chats(
            user_integration_id=integration.id,
            top=top
        )
        
        return {
            "success": True,
            "chats": chats_list
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to list chats: {e}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list chats"
        )


@router.post(
    "/teams/messages/send-to-user",
    summary="Send message to user by email",
    description="Send 1:1 Teams message to a user by their email address"
)
@limiter.limit("30 per minute")
async def send_message_to_user(
    request: Request,
    recipient_email: str = Query(..., description="Recipient's email address"),
    message: str = Query(..., description="Message content"),
    content_type: str = Query("text", description="Content type (text or html)"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Send 1:1 Teams message to a user by their email address.
    
    This endpoint automatically finds or creates a chat with the recipient.
    
    Requires: Chat.ReadWrite scope
    
    **Request Parameters:**
    - **recipient_email** (query): Recipient's email address (e.g., john.doe@company.com)
    - **message** (query): Message text or HTML content
    - **content_type** (query): "text" (default) or "html"
    
    **Response:**
    ```json
    {
        "success": true,
        "message": "Message sent successfully",
        "message_id": "1234567890",
        "chat_id": "19:abc...",
        "recipient_email": "john.doe@company.com",
        "created_datetime": "2024-01-15T10:30:00Z"
    }
    ```
    
    **Example Usage:**
    
    Text Message:
    ```bash
    POST /api/v1/connect/microsoft/teams/messages/send-to-user
         ?recipient_email=john.doe@company.com
         &message=Hello%20John!
         &content_type=text
    ```
    
    HTML Message:
    ```bash
    POST /api/v1/connect/microsoft/teams/messages/send-to-user
         ?recipient_email=jane@company.com
         &message=<strong>Important:</strong>%20Meeting%20at%203pm
         &content_type=html
    ```
    
    Python Example:
    ```python
    import httpx
    
    response = await httpx.post(
        "https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user",
        params={
            "recipient_email": "colleague@company.com",
            "message": "Hi! Your task is ready for review.",
            "content_type": "text"
        },
        headers={"Authorization": f"Bearer {token}"}
    )
    ```
    
    **Error Responses:**
    - **404**: Microsoft 365 not connected or recipient not found
    - **403**: Missing Chat.ReadWrite scope
    - **400**: Invalid email address
    - **500**: Failed to send message
    """
    try:
        # Validate email format
        if not recipient_email or "@" not in recipient_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid email address format"
            )
        
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        mcp = MCPWrapper(session, redis_client=None)
        
        # Step 1: Find the chat with this user
        logger.info(
            f"Looking for chat with user: {recipient_email}",
            extra={"request_id": request_id}
        )
        
        chats_list = await mcp.teams.list_chats(
            user_integration_id=integration.id,
            top=50
        )
        
        # Find chat with the recipient
        target_chat_id = None
        recipient_email_lower = recipient_email.lower()
        
        for chat in chats_list:
            # Check if this is a 1:1 chat (chatType = "oneOnOne")
            if chat.get("chatType") == "oneOnOne":
                # Check members for matching email
                members = chat.get("members", [])
                for member in members:
                    user_principal = member.get("email", "").lower()
                    if user_principal == recipient_email_lower:
                        target_chat_id = chat.get("id")
                        logger.info(
                            f"Found existing chat with {recipient_email}: {target_chat_id}",
                            extra={"request_id": request_id}
                        )
                        break
            
            if target_chat_id:
                break
        
        # Step 2: If chat not found, create a new chat
        if not target_chat_id:
            logger.info(
                f"No existing chat found with {recipient_email}, creating new chat",
                extra={"request_id": request_id}
            )
            
            # Create a new 1:1 chat
            # We need to get the user ID first from their email
            try:
                # Get user by email
                user_info = await mcp.execute_graph_call(
                    user_integration_id=integration.id,
                    method="GET",
                    endpoint=f"/users/{recipient_email}",
                    required_scopes=["User.Read.All"],
                    operation="teams.get_user_by_email"
                )
                
                recipient_user_id = user_info.get("id")
                
                if not recipient_user_id:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"User with email {recipient_email} not found in your organization"
                    )
                
                # Create new chat
                create_chat_payload = {
                    "chatType": "oneOnOne",
                    "members": [
                        {
                            "@odata.type": "#microsoft.graph.aadUserConversationMember",
                            "roles": ["owner"],
                            "user@odata.bind": f"https://graph.microsoft.com/v1.0/users('{recipient_user_id}')"
                        }
                    ]
                }
                
                new_chat = await mcp.execute_graph_call(
                    user_integration_id=integration.id,
                    method="POST",
                    endpoint="/chats",
                    required_scopes=["Chat.ReadWrite"],
                    operation="teams.create_chat",
                    json_data=create_chat_payload
                )
                
                target_chat_id = new_chat.get("id")
                logger.info(
                    f"Created new chat with {recipient_email}: {target_chat_id}",
                    extra={"request_id": request_id}
                )
                
            except Exception as user_lookup_error:
                logger.error(
                    f"Failed to find or create chat with {recipient_email}: {user_lookup_error}",
                    extra={"request_id": request_id}
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Could not find user with email {recipient_email}. They may not be in your organization."
                )
        
        # Ensure we have a valid chat ID
        if not target_chat_id:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to find or create chat"
            )
        
        # Step 3: Send message to the chat
        result = await mcp.teams.send_chat_message(
            user_integration_id=integration.id,
            chat_id=target_chat_id,
            message=message,
            content_type=content_type
        )
        
        logger.info(
            f"Message sent successfully to {recipient_email}",
            extra={
                "request_id": request_id,
                "user_id": current_user.id,
                "chat_id": target_chat_id,
                "recipient_email": recipient_email,
                "message_id": result.get("id")
            }
        )
        
        return {
            "success": True,
            "message": "Message sent successfully",
            "message_id": result.get("id"),
            "chat_id": target_chat_id,
            "recipient_email": recipient_email,
            "created_datetime": result.get("createdDateTime")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to send message to {recipient_email}: {e}",
            extra={
                "request_id": request_id,
                "recipient_email": recipient_email,
                "error": str(e)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send message: {str(e)}"
        )


@router.post(
    "/teams/chats/{chat_id}/messages",
    summary="Send chat message by chat ID",
    description="Send message to a specific chat (if you already have the chat ID)"
)
@limiter.limit("30 per minute")
async def send_chat_message(
    request: Request,
    chat_id: str,
    message: str = Query(..., description="Message content"),
    content_type: str = Query("text", description="Content type (text or html)"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id)
) -> Dict[str, Any]:
    """
    Send message to a Teams chat (1:1 or group chat).
    
    Requires: Chat.ReadWrite scope
    
    **Request Parameters:**
    - **chat_id** (path): The chat ID from /teams/chats endpoint
    - **message** (query): Message text or HTML content
    - **content_type** (query): "text" (default) or "html"
    
    **Response:**
    ```json
    {
        "success": true,
        "message": "Message sent successfully",
        "message_id": "1234567890",
        "chat_id": "19:abc...",
        "created_datetime": "2024-01-15T10:30:00Z"
    }
    ```
    
    **Example Usage:**
    
    Text Message:
    ```bash
    POST /api/v1/connect/microsoft/teams/chats/{chat_id}/messages
         ?message=Hello%20there!
         &content_type=text
    ```
    
    HTML Message:
    ```bash
    POST /api/v1/connect/microsoft/teams/chats/{chat_id}/messages
         ?message=<strong>Important:</strong>%20Task%20completed!
         &content_type=html
    ```
    
    **Error Responses:**
    - **404**: Microsoft 365 not connected
    - **403**: Missing Chat.ReadWrite scope
    - **400**: Invalid chat_id
    - **500**: Failed to send message
    """
    try:
        # Get user's Microsoft integration
        integration_manager = IntegrationManager(session)
        integration = await integration_manager.get_user_integration(
            current_user.id,
            "microsoft_365"
        )
        
        if not integration:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Microsoft 365 not connected. Please connect first."
            )
        
        # Initialize MCP wrapper
        # redis_client=None means MCPWrapper creates its own
        mcp = MCPWrapper(session, redis_client=None)
        
        # Send chat message
        result = await mcp.teams.send_chat_message(
            user_integration_id=integration.id,
            chat_id=chat_id,
            message=message,
            content_type=content_type
        )
        
        logger.info(
            f"Chat message sent successfully to chat {chat_id}",
            extra={
                "request_id": request_id,
                "user_id": current_user.id,
                "chat_id": chat_id,
                "message_id": result.get("id")
            }
        )
        
        return {
            "success": True,
            "message": "Message sent successfully",
            "message_id": result.get("id"),
            "chat_id": chat_id,
            "created_datetime": result.get("createdDateTime")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to send chat message: {e}",
            extra={
                "request_id": request_id,
                "chat_id": chat_id,
                "error": str(e)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send chat message: {str(e)}"
        )

