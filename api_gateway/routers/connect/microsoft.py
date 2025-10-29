"""
Connect IQ - Microsoft 365 Router

API endpoints for Microsoft 365 integration (Outlook, OneDrive, Teams, Calendar).
"""

from typing import List, Dict, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.connect.microsoft_contracts import (
    EmailMessageSummary,
    SendEmailRequest,
    ListMessagesRequest,
)
from api_gateway.contracts.v1.connect.oauth_contracts import OAuthCallbackResponse
from api_gateway.dependencies.auth import get_current_user
from api_gateway.dependencies.database import get_async_session
from api_gateway.dependencies.request_id import get_request_id
from api_gateway.middleware.rate_limit import limiter

from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
from core_platform.services.connect_iq.core.token_manager import TokenManager
from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper
from core_platform.services.connect_iq.mcp.oauth_handler import (
    MicrosoftOAuthHandler,
    OAuthStateError,
    OAuthTokenError
)
from core_platform.services.redis.base_redis_client import get_redis_client
from core_platform.entities.core.user import User
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/connect/microsoft",
    tags=["Connect IQ - Microsoft 365"]
)


# ============================================================================
# OAuth Callback
# ============================================================================

@router.get(
    "/callback",
    response_model=OAuthCallbackResponse,
    summary="Microsoft OAuth callback",
    description="Handle OAuth callback from Microsoft and complete integration setup"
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
        
        # Store tokens
        redis_client = await get_redis_client()
        token_manager = TokenManager(session, redis_client)
        
        await token_manager.store_tokens(
            user_integration_id=integration.id,
            account_id=account_id,
            access_token=token_response["access_token"],
            refresh_token=token_response.get("refresh_token"),
            expires_in=token_response.get("expires_in", 3600),
            scopes=scopes
        )
        
        # Commit transaction
        await session.commit()
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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
        redis_client = await get_redis_client()
        mcp = MCPWrapper(session, redis_client)
        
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

