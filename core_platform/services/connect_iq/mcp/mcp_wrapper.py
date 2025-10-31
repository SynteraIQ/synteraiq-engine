"""
Microsoft Cloud Platform (MCP) Wrapper

Unified gateway for Microsoft 365 integration.

Provides centralized access to Microsoft Graph API with:
- Automatic token management
- Scope validation
- Error handling
- Audit logging
- Service facades (Outlook, OneDrive, Teams, Calendar)
"""

from typing import Optional, Dict, Any, List, TYPE_CHECKING
from uuid import UUID
import time

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.connect_iq.core.token_manager import TokenManager
from core_platform.services.connect_iq.core.audit_logger import AuditLogger

if TYPE_CHECKING:
    from core_platform.services.connect_iq.core.scope_validator import ScopeValidator, ScopeValidationError
from core_platform.services.connect_iq.mcp.graph_client import (
    GraphClient,
    GraphAPIError,
    GraphAPIUnauthorizedError
)
from core_platform.services.connect_iq.mcp.oauth_handler import MicrosoftOAuthHandler, OAuthTokenError
from core_platform.repositories.integrations.user_integration import UserIntegrationRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class MCPWrapperError(Exception):
    """Base exception for MCP Wrapper errors"""
    pass


class MCPWrapper:
    """
    Microsoft Cloud Platform Wrapper - Unified Microsoft 365 Integration Gateway.
    
    Central hub for all Microsoft 365 integrations. Provides:
    - Unified interface to Outlook, OneDrive, Teams, Calendar
    - Automatic token retrieval and refresh
    - Scope-based access control
    - Comprehensive audit logging
    - Error handling and retries
    
    Usage:
        mcp = MCPWrapper(session, redis_client)
        
        # Execute Graph API call
        result = await mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint="/me/sendMail",
            required_scopes=["Mail.Send"],
            json_data={"message": {...}}
        )
    """
    
    def __init__(
        self,
        session: AsyncSession,
        redis_client=None
    ):
        """
        Initialize MCP Wrapper.
        
        Args:
            session: Database session
            redis_client: Redis client for token caching
        """
        # Import here to avoid circular dependency
        from core_platform.services.connect_iq.core.scope_validator import ScopeValidator
        
        self.session = session
        
        # Initialize components
        self.token_manager = TokenManager(session, redis_client)
        self.scope_validator = ScopeValidator(session)
        self.audit_logger = AuditLogger(session)
        self.graph_client = GraphClient()
        self.oauth_handler = MicrosoftOAuthHandler()
        
        # Repository
        self.user_integration_repo = UserIntegrationRepository(session)
        
        # Service facades will be initialized lazily
        self._outlook = None
        self._onedrive = None
        self._teams = None
        self._calendar = None
    
    @property
    def outlook(self):
        """Get Outlook service (lazy initialization)"""
        if self._outlook is None:
            from core_platform.services.connect_iq.mcp.services.outlook_service import OutlookService
            self._outlook = OutlookService(self)
        return self._outlook
    
    @property
    def onedrive(self):
        """Get OneDrive service (lazy initialization)"""
        if self._onedrive is None:
            from core_platform.services.connect_iq.mcp.services.onedrive_service import OneDriveService
            self._onedrive = OneDriveService(self)
        return self._onedrive
    
    @property
    def teams(self):
        """Get Teams service (lazy initialization)"""
        if self._teams is None:
            from core_platform.services.connect_iq.mcp.services.teams_service import TeamsService
            self._teams = TeamsService(self)
        return self._teams
    
    @property
    def calendar(self):
        """Get Calendar service (lazy initialization)"""
        if self._calendar is None:
            # Will be implemented in STEP 12
            raise NotImplementedError("Calendar service not yet implemented")
        return self._calendar
    
    async def execute_graph_call(
        self,
        user_integration_id: UUID,
        method: str,
        endpoint: str,
        required_scopes: List[str],
        operation: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Execute Microsoft Graph API call with full orchestration.
        
        This method handles:
        1. Scope validation
        2. Token retrieval (from Redis or refresh)
        3. Graph API call
        4. Token refresh on 401 errors
        5. Audit logging
        
        Args:
            user_integration_id: User integration ID
            method: HTTP method (GET, POST, PUT, DELETE, PATCH)
            endpoint: Graph API endpoint (e.g., "/me/messages")
            required_scopes: List of required scopes
            operation: Operation name for audit (e.g., "outlook.send_message")
            params: Optional query parameters
            json_data: Optional JSON request body
            headers: Optional additional headers
            
        Returns:
            Graph API response data
            
        Raises:
            ScopeValidationError: If user doesn't have required scopes
            GraphAPIError: If API call fails
            MCPWrapperError: If token management fails
        """
        # Import here to avoid circular dependency
        from core_platform.services.connect_iq.core.scope_validator import ScopeValidationError
        
        start_time = time.time()
        
        # Get user integration for account_id
        user_integration = await self.user_integration_repo.get_by_id(user_integration_id)
        if not user_integration:
            raise MCPWrapperError(f"User integration not found: {user_integration_id}")
        
        account_id = user_integration.account_id
        
        # Determine operation name for audit
        if not operation:
            operation = f"{method.lower()}:{endpoint}"
        
        try:
            # 1. Validate scopes
            await self.scope_validator.validate_scopes(
                user_integration_id,
                required_scopes
            )
            
            # 2. Get access token (from Redis or refresh)
            access_token = await self._get_or_refresh_token(user_integration_id)
            
            if not access_token:
                raise MCPWrapperError(
                    f"Unable to get access token for integration {user_integration_id}"
                )
            
            # 3. Make Graph API call
            try:
                response_data = await self.graph_client.request(
                    method=method,
                    endpoint=endpoint,
                    access_token=access_token,
                    params=params,
                    json_data=json_data,
                    headers=headers
                )
                
                # Calculate response time
                response_time_ms = int((time.time() - start_time) * 1000)
                
                # 4. Log successful call
                await self.audit_logger.log_success(
                    user_integration_id=user_integration_id,
                    account_id=account_id,
                    operation=operation,
                    http_method=method,
                    endpoint=endpoint,
                    status_code=200,  # Success
                    response_time_ms=response_time_ms,
                    request_metadata={
                        "scopes_required": required_scopes,
                        "has_params": params is not None,
                        "has_json": json_data is not None,
                    }
                )
                
                return response_data
                
            except GraphAPIUnauthorizedError:
                # Token expired - try refreshing and retry once
                logger.info(f"Access token expired, refreshing for integration {user_integration_id}")
                
                access_token = await self._refresh_token(user_integration_id)
                
                if not access_token:
                    raise MCPWrapperError("Failed to refresh access token")
                
                # Retry the call with new token
                response_data = await self.graph_client.request(
                    method=method,
                    endpoint=endpoint,
                    access_token=access_token,
                    params=params,
                    json_data=json_data,
                    headers=headers
                )
                
                # Calculate response time
                response_time_ms = int((time.time() - start_time) * 1000)
                
                # Log successful retry
                await self.audit_logger.log_success(
                    user_integration_id=user_integration_id,
                    account_id=account_id,
                    operation=operation,
                    http_method=method,
                    endpoint=endpoint,
                    status_code=200,
                    response_time_ms=response_time_ms,
                    request_metadata={
                        "scopes_required": required_scopes,
                        "token_refreshed": True,
                    }
                )
                
                return response_data
                
        except ScopeValidationError as e:
            # Scope validation failed
            response_time_ms = int((time.time() - start_time) * 1000)
            
            await self.audit_logger.log_error(
                user_integration_id=user_integration_id,
                account_id=account_id,
                operation=operation,
                http_method=method,
                endpoint=endpoint,
                status_code=403,
                error_message=str(e),
                response_time_ms=response_time_ms,
                request_metadata={
                    "scopes_required": required_scopes,
                    "missing_scopes": e.missing_scopes,
                }
            )
            
            raise
            
        except GraphAPIError as e:
            # Graph API error
            response_time_ms = int((time.time() - start_time) * 1000)
            
            # Extract status code from error if available
            status_code = getattr(e, 'status_code', None)
            
            await self.audit_logger.log_error(
                user_integration_id=user_integration_id,
                account_id=account_id,
                operation=operation,
                http_method=method,
                endpoint=endpoint,
                status_code=status_code,
                error_message=str(e),
                response_time_ms=response_time_ms,
                request_metadata={
                    "scopes_required": required_scopes,
                }
            )
            
            raise
            
        except Exception as e:
            # Unexpected error
            response_time_ms = int((time.time() - start_time) * 1000)
            
            await self.audit_logger.log_error(
                user_integration_id=user_integration_id,
                account_id=account_id,
                operation=operation,
                http_method=method,
                endpoint=endpoint,
                status_code=None,
                error_message=str(e),
                response_time_ms=response_time_ms,
                request_metadata={
                    "scopes_required": required_scopes,
                    "error_type": type(e).__name__,
                }
            )
            
            raise MCPWrapperError(f"Unexpected error during Graph API call: {e}")
    
    async def _get_or_refresh_token(
        self,
        user_integration_id: UUID
    ) -> Optional[str]:
        """
        Get access token from Redis or refresh if needed.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            Access token or None
        """
        # Try to get from Redis first
        access_token = await self.token_manager.get_access_token(user_integration_id)
        
        if access_token:
            return access_token
        
        # Not in Redis - refresh from refresh token
        logger.info(f"Access token not in cache, refreshing for integration {user_integration_id}")
        return await self._refresh_token(user_integration_id)
    
    async def _refresh_token(
        self,
        user_integration_id: UUID
    ) -> Optional[str]:
        """
        Refresh access token using refresh token.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            New access token or None
        """
        # Get refresh token from PostgreSQL
        refresh_token = await self.token_manager.get_refresh_token(user_integration_id)
        
        if not refresh_token:
            logger.error(f"No refresh token found for integration {user_integration_id}")
            return None
        
        try:
            # Refresh token via OAuth handler
            token_response = await self.oauth_handler.refresh_access_token(refresh_token)
            
            # Get user integration for account_id
            user_integration = await self.user_integration_repo.get_by_id(user_integration_id)
            if not user_integration:
                logger.error(f"User integration not found: {user_integration_id}")
                return None
            
            # Store new tokens
            await self.token_manager.store_tokens(
                user_integration_id=user_integration_id,
                account_id=user_integration.account_id,
                access_token=token_response["access_token"],
                refresh_token=token_response.get("refresh_token"),
                expires_in=token_response.get("expires_in", 3600),
                scopes=token_response.get("scope", "").split() if token_response.get("scope") else None
            )
            
            logger.info(f"Successfully refreshed token for integration {user_integration_id}")
            
            return token_response["access_token"]
            
        except OAuthTokenError as e:
            logger.error(f"Failed to refresh token: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error refreshing token: {e}")
            return None

