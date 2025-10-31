"""
Teams Service - Microsoft Teams Integration

Provides Teams collaboration operations via Microsoft Graph API:
- List teams and channels
- Send channel messages
- List channel messages
- Get team members
- Create channels
"""

from typing import Optional, Dict, Any, List, TYPE_CHECKING
from uuid import UUID

from core_platform.utils.logging import get_logger

if TYPE_CHECKING:
    from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper

logger = get_logger(__name__)


class TeamsService:
    """
    Microsoft Teams collaboration service.
    
    Provides access to user's Teams via Microsoft Graph API.
    All operations require appropriate Chat.* or Team.* scopes.
    
    Scopes:
    - Chat.Read: Read Teams messages
    - Chat.ReadWrite: Read and send Teams messages
    - Team.ReadBasic.All: Read basic team info
    - ChannelMessage.Send: Send messages to channels
    """
    
    def __init__(self, mcp: 'MCPWrapper'):
        """
        Initialize Teams service.
        
        Args:
            mcp: MCP Wrapper instance for Graph API calls
        """
        self.mcp = mcp
    
    async def list_teams(
        self,
        user_integration_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        List teams user is a member of.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            List of teams:
            [
                {
                    "id": "...",
                    "displayName": "...",
                    "description": "...",
                    "webUrl": "..."
                }
            ]
            
        Example:
            >>> teams = await teams_service.list_teams(
            ...     user_integration_id=uuid
            ... )
            >>> for team in teams:
            ...     print(team["displayName"])
        """
        endpoint = "/me/joinedTeams"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Team.ReadBasic.All"],
            operation="teams.list_teams"
        )
        
        teams_list = result.get("value", [])
        
        logger.info(
            f"Listed {len(teams_list)} teams for integration {user_integration_id}"
        )
        
        return teams_list
    
    async def list_channels(
        self,
        user_integration_id: UUID,
        team_id: str
    ) -> List[Dict[str, Any]]:
        """
        List channels in a team.
        
        Args:
            user_integration_id: User integration ID
            team_id: Team ID
            
        Returns:
            List of channels
        """
        endpoint = f"/teams/{team_id}/channels"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Team.ReadBasic.All"],
            operation="teams.list_channels"
        )
        
        channels_list = result.get("value", [])
        
        logger.info(
            f"Listed {len(channels_list)} channels for team {team_id} "
            f"for integration {user_integration_id}"
        )
        
        return channels_list
    
    async def list_channel_messages(
        self,
        user_integration_id: UUID,
        team_id: str,
        channel_id: str,
        top: int = 50
    ) -> List[Dict[str, Any]]:
        """
        List messages in a channel.
        
        Args:
            user_integration_id: User integration ID
            team_id: Team ID
            channel_id: Channel ID
            top: Number of messages to return
            
        Returns:
            List of channel messages
        """
        endpoint = f"/teams/{team_id}/channels/{channel_id}/messages"
        
        params = {
            "$top": min(top, 50)  # Max 50 for messages
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["ChannelMessage.Read.All"],
            operation="teams.list_messages",
            params=params
        )
        
        messages_list = result.get("value", [])
        
        logger.info(
            f"Listed {len(messages_list)} messages from channel {channel_id} "
            f"for integration {user_integration_id}"
        )
        
        return messages_list
    
    async def send_channel_message(
        self,
        user_integration_id: UUID,
        team_id: str,
        channel_id: str,
        message: str,
        content_type: str = "text"
    ) -> Dict[str, Any]:
        """
        Send message to a Teams channel.
        
        Args:
            user_integration_id: User integration ID
            team_id: Team ID
            channel_id: Channel ID
            message: Message content
            content_type: Content type (text or html)
            
        Returns:
            Sent message details
            
        Example:
            >>> await teams_service.send_channel_message(
            ...     user_integration_id=uuid,
            ...     team_id="team-123",
            ...     channel_id="channel-456",
            ...     message="Hello from SynteraIQ!",
            ...     content_type="text"
            ... )
        """
        endpoint = f"/teams/{team_id}/channels/{channel_id}/messages"
        
        payload = {
            "body": {
                "content": message,
                "contentType": content_type
            }
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["ChannelMessage.Send"],
            operation="teams.send_message",
            json_data=payload
        )
        
        logger.info(
            f"Sent message to channel {channel_id} in team {team_id} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def reply_to_message(
        self,
        user_integration_id: UUID,
        team_id: str,
        channel_id: str,
        message_id: str,
        reply_message: str,
        content_type: str = "text"
    ) -> Dict[str, Any]:
        """
        Reply to a channel message.
        
        Args:
            user_integration_id: User integration ID
            team_id: Team ID
            channel_id: Channel ID
            message_id: Message ID to reply to
            reply_message: Reply content
            content_type: Content type (text or html)
            
        Returns:
            Reply message details
        """
        endpoint = f"/teams/{team_id}/channels/{channel_id}/messages/{message_id}/replies"
        
        payload = {
            "body": {
                "content": reply_message,
                "contentType": content_type
            }
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["ChannelMessage.Send"],
            operation="teams.reply_to_message",
            json_data=payload
        )
        
        logger.info(
            f"Replied to message {message_id} in channel {channel_id} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def get_team_members(
        self,
        user_integration_id: UUID,
        team_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get members of a team.
        
        Args:
            user_integration_id: User integration ID
            team_id: Team ID
            
        Returns:
            List of team members
        """
        endpoint = f"/teams/{team_id}/members"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["TeamMember.Read.All"],
            operation="teams.get_members"
        )
        
        members_list = result.get("value", [])
        
        logger.info(
            f"Listed {len(members_list)} members for team {team_id} "
            f"for integration {user_integration_id}"
        )
        
        return members_list
    
    async def create_channel(
        self,
        user_integration_id: UUID,
        team_id: str,
        channel_name: str,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create a new channel in a team.
        
        Args:
            user_integration_id: User integration ID
            team_id: Team ID
            channel_name: Channel name
            description: Optional channel description
            
        Returns:
            Created channel details
        """
        endpoint = f"/teams/{team_id}/channels"
        
        payload = {
            "displayName": channel_name,
            "membershipType": "standard"
        }
        
        if description:
            payload["description"] = description
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Channel.Create"],
            operation="teams.create_channel",
            json_data=payload
        )
        
        logger.info(
            f"Created channel '{channel_name}' in team {team_id} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def send_chat_message(
        self,
        user_integration_id: UUID,
        chat_id: str,
        message: str,
        content_type: str = "text"
    ) -> Dict[str, Any]:
        """
        Send message to a 1:1 or group chat.
        
        Args:
            user_integration_id: User integration ID
            chat_id: Chat ID
            message: Message content
            content_type: Content type (text or html)
            
        Returns:
            Sent message details
        """
        endpoint = f"/chats/{chat_id}/messages"
        
        payload = {
            "body": {
                "content": message,
                "contentType": content_type
            }
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Chat.ReadWrite"],
            operation="teams.send_chat_message",
            json_data=payload
        )
        
        logger.info(
            f"Sent chat message to chat {chat_id} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def list_chats(
        self,
        user_integration_id: UUID,
        top: int = 50
    ) -> List[Dict[str, Any]]:
        """
        List user's chats (1:1 and group chats).
        
        Args:
            user_integration_id: User integration ID
            top: Number of chats to return
            
        Returns:
            List of chats
        """
        endpoint = "/me/chats"
        
        params = {
            "$top": min(top, 50),
            "$expand": "members"
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Chat.Read"],
            operation="teams.list_chats",
            params=params
        )
        
        chats_list = result.get("value", [])
        
        logger.info(
            f"Listed {len(chats_list)} chats for integration {user_integration_id}"
        )
        
        return chats_list

