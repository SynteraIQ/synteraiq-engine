"""
Outlook Service - Microsoft Outlook Integration

Provides email operations via Microsoft Graph API:
- List messages
- Send messages
- Get message details
- Delete messages
- Mark as read/unread
- Email attachments support
"""

from typing import Optional, Dict, Any, List, TYPE_CHECKING
from uuid import UUID

from core_platform.utils.logging import get_logger

if TYPE_CHECKING:
    from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper

logger = get_logger(__name__)


class OutlookService:
    """
    Microsoft Outlook email service.
    
    Provides access to user's Outlook emails via Microsoft Graph API.
    All operations require appropriate Mail.* scopes.
    
    Scopes:
    - Mail.Read: Read user's emails
    - Mail.Send: Send email as user
    - Mail.ReadWrite: Full email access
    """
    
    def __init__(self, mcp: 'MCPWrapper'):
        """
        Initialize Outlook service.
        
        Args:
            mcp: MCP Wrapper instance for Graph API calls
        """
        self.mcp = mcp
    
    async def list_messages(
        self,
        user_integration_id: UUID,
        folder: str = "inbox",
        filter_query: Optional[str] = None,
        top: int = 10,
        skip: int = 0,
        order_by: str = "receivedDateTime desc"
    ) -> Dict[str, Any]:
        """
        List user's email messages.
        
        Args:
            user_integration_id: User integration ID
            folder: Folder to list (inbox, sent, drafts, deletedItems)
            filter_query: OData filter query
            top: Number of messages to return (max 1000)
            skip: Number of messages to skip (pagination)
            order_by: Sort order
            
        Returns:
            Dict with messages list and pagination info:
            {
                "value": [{"id": "...", "subject": "...", ...}],
                "@odata.nextLink": "..." (if more results)
            }
            
        Example:
            >>> messages = await outlook.list_messages(
            ...     user_integration_id=uuid,
            ...     folder="inbox",
            ...     filter_query="isRead eq false",
            ...     top=20
            ... )
            >>> for msg in messages["value"]:
            ...     print(msg["subject"])
        """
        # Build endpoint
        endpoint = f"/me/mailFolders/{folder}/messages"
        
        # Build query parameters
        params = {
            "$top": min(top, 1000),  # Max 1000 per request
            "$skip": skip,
            "$orderby": order_by,
            "$select": "id,subject,from,toRecipients,receivedDateTime,bodyPreview,isRead,hasAttachments"
        }
        
        if filter_query:
            params["$filter"] = filter_query
        
        # Execute Graph API call
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Mail.Read"],
            operation="outlook.list_messages",
            params=params
        )
        
        logger.info(
            f"Listed {len(result.get('value', []))} messages from {folder} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def get_message(
        self,
        user_integration_id: UUID,
        message_id: str,
        include_body: bool = True
    ) -> Dict[str, Any]:
        """
        Get a specific email message.
        
        Args:
            user_integration_id: User integration ID
            message_id: Message ID
            include_body: Include full message body (default: True)
            
        Returns:
            Message details dictionary
        """
        endpoint = f"/me/messages/{message_id}"
        
        params = {}
        if not include_body:
            params["$select"] = "id,subject,from,toRecipients,receivedDateTime,bodyPreview,isRead"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Mail.Read"],
            operation="outlook.get_message",
            params=params
        )
        
        return result
    
    async def send_message(
        self,
        user_integration_id: UUID,
        to: List[str],
        subject: str,
        body: str,
        body_type: str = "HTML",
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        importance: str = "normal",
        save_to_sent_items: bool = True
    ) -> Dict[str, Any]:
        """
        Send an email message.
        
        Args:
            user_integration_id: User integration ID
            to: List of recipient email addresses
            subject: Email subject
            body: Email body content
            body_type: Body content type (HTML or Text)
            cc: Optional CC recipients
            bcc: Optional BCC recipients
            attachments: Optional attachments (not fully implemented yet)
            importance: Message importance (low, normal, high)
            save_to_sent_items: Save to sent items folder
            
        Returns:
            Empty dict on success (Graph API returns 202 Accepted)
            
        Example:
            >>> await outlook.send_message(
            ...     user_integration_id=uuid,
            ...     to=["recipient@example.com"],
            ...     subject="Test Email",
            ...     body="<p>Hello from SynteraIQ!</p>",
            ...     body_type="HTML"
            ... )
        """
        # Build recipient list
        to_recipients = [{"emailAddress": {"address": addr}} for addr in to]
        
        cc_recipients = []
        if cc:
            cc_recipients = [{"emailAddress": {"address": addr}} for addr in cc]
        
        bcc_recipients = []
        if bcc:
            bcc_recipients = [{"emailAddress": {"address": addr}} for addr in bcc]
        
        # Build message payload
        message = {
            "subject": subject,
            "body": {
                "contentType": body_type,
                "content": body
            },
            "toRecipients": to_recipients,
            "importance": importance
        }
        
        if cc_recipients:
            message["ccRecipients"] = cc_recipients
        
        if bcc_recipients:
            message["bccRecipients"] = bcc_recipients
        
        # TODO: Add attachment support
        # if attachments:
        #     message["attachments"] = attachments
        
        # Build request payload
        payload = {
            "message": message,
            "saveToSentItems": save_to_sent_items
        }
        
        # Execute Graph API call
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint="/me/sendMail",
            required_scopes=["Mail.Send"],
            operation="outlook.send_message",
            json_data=payload
        )
        
        logger.info(
            f"Sent email to {len(to)} recipients "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def delete_message(
        self,
        user_integration_id: UUID,
        message_id: str
    ) -> Dict[str, Any]:
        """
        Delete an email message.
        
        Args:
            user_integration_id: User integration ID
            message_id: Message ID to delete
            
        Returns:
            Empty dict on success
        """
        endpoint = f"/me/messages/{message_id}"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="DELETE",
            endpoint=endpoint,
            required_scopes=["Mail.ReadWrite"],
            operation="outlook.delete_message"
        )
        
        logger.info(f"Deleted message {message_id} for integration {user_integration_id}")
        
        return result
    
    async def mark_as_read(
        self,
        user_integration_id: UUID,
        message_id: str,
        is_read: bool = True
    ) -> Dict[str, Any]:
        """
        Mark message as read or unread.
        
        Args:
            user_integration_id: User integration ID
            message_id: Message ID
            is_read: True to mark as read, False for unread
            
        Returns:
            Empty dict on success
        """
        endpoint = f"/me/messages/{message_id}"
        
        payload = {
            "isRead": is_read
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="PATCH",
            endpoint=endpoint,
            required_scopes=["Mail.ReadWrite"],
            operation="outlook.mark_as_read",
            json_data=payload
        )
        
        logger.info(
            f"Marked message {message_id} as {'read' if is_read else 'unread'} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def move_message(
        self,
        user_integration_id: UUID,
        message_id: str,
        destination_folder: str
    ) -> Dict[str, Any]:
        """
        Move message to a different folder.
        
        Args:
            user_integration_id: User integration ID
            message_id: Message ID
            destination_folder: Destination folder ID or well-known name
                               (inbox, drafts, sentitems, deleteditems)
            
        Returns:
            Moved message details
        """
        endpoint = f"/me/messages/{message_id}/move"
        
        payload = {
            "destinationId": destination_folder
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Mail.ReadWrite"],
            operation="outlook.move_message",
            json_data=payload
        )
        
        logger.info(
            f"Moved message {message_id} to {destination_folder} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def reply_to_message(
        self,
        user_integration_id: UUID,
        message_id: str,
        comment: str,
        reply_all: bool = False
    ) -> Dict[str, Any]:
        """
        Reply to an email message.
        
        Args:
            user_integration_id: User integration ID
            message_id: Message ID to reply to
            comment: Reply message content
            reply_all: True to reply all, False for reply to sender only
            
        Returns:
            Empty dict on success
        """
        endpoint = f"/me/messages/{message_id}/{'replyAll' if reply_all else 'reply'}"
        
        payload = {
            "comment": comment
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Mail.Send"],
            operation="outlook.reply_to_message",
            json_data=payload
        )
        
        logger.info(
            f"Replied to message {message_id} ({'reply all' if reply_all else 'reply'}) "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def forward_message(
        self,
        user_integration_id: UUID,
        message_id: str,
        to: List[str],
        comment: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Forward an email message.
        
        Args:
            user_integration_id: User integration ID
            message_id: Message ID to forward
            to: List of recipient email addresses
            comment: Optional comment to add
            
        Returns:
            Empty dict on success
        """
        endpoint = f"/me/messages/{message_id}/forward"
        
        to_recipients = [{"emailAddress": {"address": addr}} for addr in to]
        
        payload = {
            "toRecipients": to_recipients
        }
        
        if comment:
            payload["comment"] = comment
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Mail.Send"],
            operation="outlook.forward_message",
            json_data=payload
        )
        
        logger.info(
            f"Forwarded message {message_id} to {len(to)} recipients "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def create_draft(
        self,
        user_integration_id: UUID,
        to: List[str],
        subject: str,
        body: str,
        body_type: str = "HTML",
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Create a draft email message.
        
        Args:
            user_integration_id: User integration ID
            to: List of recipient email addresses
            subject: Email subject
            body: Email body content
            body_type: Body content type (HTML or Text)
            cc: Optional CC recipients
            bcc: Optional BCC recipients
            
        Returns:
            Created draft message details
        """
        # Build recipient lists
        to_recipients = [{"emailAddress": {"address": addr}} for addr in to]
        
        cc_recipients = []
        if cc:
            cc_recipients = [{"emailAddress": {"address": addr}} for addr in cc]
        
        bcc_recipients = []
        if bcc:
            bcc_recipients = [{"emailAddress": {"address": addr}} for addr in bcc]
        
        # Build message payload
        message = {
            "subject": subject,
            "body": {
                "contentType": body_type,
                "content": body
            },
            "toRecipients": to_recipients
        }
        
        if cc_recipients:
            message["ccRecipients"] = cc_recipients
        
        if bcc_recipients:
            message["bccRecipients"] = bcc_recipients
        
        # Execute Graph API call
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint="/me/messages",
            required_scopes=["Mail.ReadWrite"],
            operation="outlook.create_draft",
            json_data=message
        )
        
        logger.info(
            f"Created draft email for integration {user_integration_id}"
        )
        
        return result
    
    async def send_draft(
        self,
        user_integration_id: UUID,
        message_id: str
    ) -> Dict[str, Any]:
        """
        Send a draft message.
        
        Args:
            user_integration_id: User integration ID
            message_id: Draft message ID
            
        Returns:
            Empty dict on success
        """
        endpoint = f"/me/messages/{message_id}/send"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Mail.Send"],
            operation="outlook.send_draft"
        )
        
        logger.info(f"Sent draft {message_id} for integration {user_integration_id}")
        
        return result
    
    async def get_folders(
        self,
        user_integration_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        Get user's mail folders.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            List of mail folders
        """
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint="/me/mailFolders",
            required_scopes=["Mail.Read"],
            operation="outlook.get_folders"
        )
        
        return result.get("value", [])
    
    async def search_messages(
        self,
        user_integration_id: UUID,
        search_query: str,
        top: int = 25
    ) -> Dict[str, Any]:
        """
        Search messages using KQL (Keyword Query Language).
        
        Args:
            user_integration_id: User integration ID
            search_query: Search query (e.g., "from:john@example.com subject:proposal")
            top: Number of results to return
            
        Returns:
            Search results with messages
            
        Example:
            >>> results = await outlook.search_messages(
            ...     user_integration_id=uuid,
            ...     search_query="from:finance@company.com hasAttachment:true"
            ... )
        """
        params = {
            "$search": f'"{search_query}"',
            "$top": min(top, 1000)
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint="/me/messages",
            required_scopes=["Mail.Read"],
            operation="outlook.search_messages",
            params=params
        )
        
        logger.info(
            f"Searched messages with query '{search_query}' "
            f"for integration {user_integration_id}"
        )
        
        return result

