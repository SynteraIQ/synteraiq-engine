# Teams Chat Messaging API

Send 1:1 Teams messages to users by their email address.

## Overview

This API allows you to send Microsoft Teams messages to users once they have connected their Microsoft 365 account. Simply provide the recipient's email address - the system automatically handles chat lookup and creation.

## Prerequisites

1. **Microsoft 365 Integration Connected**
   - User must have connected their Microsoft 365 account via Connect IQ
   - Required scopes: `Chat.ReadWrite`, `User.Read.All`

2. **Authentication**
   - Valid JWT token in `Authorization: Bearer {token}` header

## Quick Start

### Send a Simple Message

```bash
curl -X POST "https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -d "recipient_email=colleague@company.com" \
  -d "message=Hi! Your report is ready." \
  -d "content_type=text"
```

### Send HTML Formatted Message

```bash
curl -X POST "https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  --data-urlencode "recipient_email=jane@company.com" \
  --data-urlencode "message=<strong>Alert:</strong> Task <em>completed</em>!" \
  -d "content_type=html"
```

## API Endpoint

### `POST /api/v1/connect/microsoft/teams/messages/send-to-user`

Send a 1:1 Teams message to a user by their email address.

**How it works:**
1. Searches user's existing chats for a conversation with the recipient
2. If found, sends the message to that chat
3. If not found, creates a new 1:1 chat and sends the message
4. Returns message details including message ID

#### Request Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `recipient_email` | string | ✅ Yes | Recipient's email address (must be in same organization) |
| `message` | string | ✅ Yes | Message content (text or HTML) |
| `content_type` | string | No | `"text"` (default) or `"html"` |

#### Response

**Success (200 OK):**

```json
{
  "success": true,
  "message": "Message sent successfully",
  "message_id": "1730472837382",
  "chat_id": "19:8ea0e38b-efb3-4757-924a-5f94061cf8c3_2e9e5b67-f87e-4b62-b8a7-8c3d1e9f4a3b@unq.gbl.spaces",
  "recipient_email": "colleague@company.com",
  "created_datetime": "2024-01-15T14:30:45.123Z"
}
```

**Error Responses:**

| Status Code | Description |
|-------------|-------------|
| `400 Bad Request` | Invalid email address format |
| `404 Not Found` | Microsoft 365 not connected OR recipient not in organization |
| `403 Forbidden` | Missing required scopes (Chat.ReadWrite) |
| `500 Internal Server Error` | Failed to send message |

#### Error Response Format

```json
{
  "detail": "Could not find user with email john@external.com. They may not be in your organization."
}
```

## Code Examples

### Python (httpx)

```python
import httpx

async def send_teams_message(
    recipient_email: str,
    message: str,
    auth_token: str,
    content_type: str = "text"
):
    """Send Teams message to a user by email"""
    
    url = "https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user"
    
    response = await httpx.post(
        url,
        params={
            "recipient_email": recipient_email,
            "message": message,
            "content_type": content_type
        },
        headers={"Authorization": f"Bearer {auth_token}"}
    )
    
    response.raise_for_status()
    return response.json()

# Usage
result = await send_teams_message(
    recipient_email="jane.doe@company.com",
    message="Hi Jane! The quarterly report is ready for review.",
    auth_token="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
)

print(f"Message sent! ID: {result['message_id']}")
```

### Python (requests - sync)

```python
import requests

def send_teams_message_sync(recipient_email, message, auth_token):
    """Send Teams message (synchronous)"""
    
    url = "https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user"
    
    response = requests.post(
        url,
        params={
            "recipient_email": recipient_email,
            "message": message,
            "content_type": "text"
        },
        headers={"Authorization": f"Bearer {auth_token}"}
    )
    
    response.raise_for_status()
    return response.json()
```

### JavaScript/TypeScript (Fetch)

```typescript
interface TeamsMessageResponse {
  success: boolean;
  message: string;
  message_id: string;
  chat_id: string;
  recipient_email: string;
  created_datetime: string;
}

async function sendTeamsMessage(
  recipientEmail: string,
  message: string,
  authToken: string,
  contentType: 'text' | 'html' = 'text'
): Promise<TeamsMessageResponse> {
  const url = new URL(
    'https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user'
  );
  
  url.searchParams.append('recipient_email', recipientEmail);
  url.searchParams.append('message', message);
  url.searchParams.append('content_type', contentType);
  
  const response = await fetch(url.toString(), {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${authToken}`
    }
  });
  
  if (!response.ok) {
    throw new Error(`Failed to send message: ${response.statusText}`);
  }
  
  return await response.json();
}

// Usage
const result = await sendTeamsMessage(
  'colleague@company.com',
  'Meeting starts in 15 minutes!',
  'your-jwt-token'
);

console.log('Message sent:', result.message_id);
```

### cURL Examples

**Simple text message:**

```bash
curl -X POST \
  'https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user?recipient_email=john@company.com&message=Hello!&content_type=text' \
  -H 'Authorization: Bearer YOUR_TOKEN'
```

**HTML formatted message:**

```bash
curl -X POST \
  'https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user' \
  -H 'Authorization: Bearer YOUR_TOKEN' \
  --data-urlencode 'recipient_email=jane@company.com' \
  --data-urlencode 'message=<h2>🎉 Congratulations!</h2><p>Your task is <strong>complete</strong>.</p>' \
  -d 'content_type=html'
```

## HTML Message Examples

### Basic Formatting

```python
html_message = """
<strong>Important Update</strong><br>
Your <em>task #1234</em> has been approved.
"""

await send_teams_message(
    recipient_email="manager@company.com",
    message=html_message,
    content_type="html",
    auth_token=token
)
```

### Rich Notification

```python
html_notification = """
<h2>🚀 Deployment Complete</h2>
<p><strong>Service:</strong> API Gateway v2.1.0</p>
<p><strong>Status:</strong> ✅ Successful</p>
<p><strong>Duration:</strong> 3m 42s</p>
<hr>
<p>View logs: <a href="https://logs.synteraiq.com/deploy/123">Click here</a></p>
"""

await send_teams_message(
    recipient_email="devops@company.com",
    message=html_notification,
    content_type="html",
    auth_token=token
)
```

### Task Notification with List

```python
task_update = """
<h3>📋 Task Update: Database Migration</h3>
<ul>
    <li>✅ Backup completed</li>
    <li>✅ Schema updated</li>
    <li>⏳ Data migration in progress</li>
    <li>⬜ Verification pending</li>
</ul>
<p><em>Estimated completion: 2:30 PM</em></p>
"""
```

## Use Cases

### 1. Automated Notifications

```python
async def notify_task_completion(user_email: str, task_id: int):
    """Notify user when their task is complete"""
    
    message = f"""
    <h3>✅ Task Completed</h3>
    <p><strong>Task ID:</strong> #{task_id}</p>
    <p>Your task has been successfully completed and is ready for review.</p>
    <p><a href="https://app.synteraiq.com/tasks/{task_id}">View Task</a></p>
    """
    
    await send_teams_message(
        recipient_email=user_email,
        message=message,
        content_type="html",
        auth_token=get_system_token()
    )
```

### 2. Alert System

```python
async def send_security_alert(admin_email: str, alert_type: str, details: dict):
    """Send security alerts to administrators"""
    
    message = f"""
    <h2>🚨 Security Alert: {alert_type}</h2>
    <p><strong>Time:</strong> {details['timestamp']}</p>
    <p><strong>Source IP:</strong> {details['ip_address']}</p>
    <p><strong>User:</strong> {details['username']}</p>
    <hr>
    <p>{details['description']}</p>
    """
    
    await send_teams_message(
        recipient_email=admin_email,
        message=message,
        content_type="html",
        auth_token=get_admin_token()
    )
```

### 3. Team Collaboration

```python
async def request_approval(approver_email: str, request_data: dict):
    """Request approval from team member"""
    
    message = f"""
    <h3>🔔 Approval Request</h3>
    <p><strong>Requester:</strong> {request_data['requester']}</p>
    <p><strong>Type:</strong> {request_data['type']}</p>
    <p><strong>Amount:</strong> ${request_data['amount']}</p>
    <hr>
    <p>{request_data['justification']}</p>
    <p>
        <a href="https://app.synteraiq.com/approve/{request_data['id']}">
            Approve Request →
        </a>
    </p>
    """
    
    await send_teams_message(
        recipient_email=approver_email,
        message=message,
        content_type="html",
        auth_token=get_token()
    )
```

## Integration with Backend Services

### FastAPI Service Example

```python
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper
from core_platform.services.connect_iq.core.integration_manager import IntegrationManager

app = FastAPI()

async def send_teams_notification(
    user_id: int,
    recipient_email: str,
    message: str,
    session: AsyncSession
):
    """
    Send Teams notification from backend service
    
    This function can be called from any backend service to send
    Teams messages on behalf of a user.
    """
    
    # Get user's Microsoft 365 integration
    integration_manager = IntegrationManager(session)
    integration = await integration_manager.get_user_integration(
        user_id,
        "microsoft_365"
    )
    
    if not integration:
        raise Exception(f"User {user_id} hasn't connected Microsoft 365")
    
    # Initialize MCP wrapper
    mcp = MCPWrapper(session, redis_client=None)
    
    # Find or create chat with recipient
    chats = await mcp.teams.list_chats(
        user_integration_id=integration.id,
        top=50
    )
    
    # Find existing chat
    chat_id = None
    for chat in chats:
        if chat.get("chatType") == "oneOnOne":
            for member in chat.get("members", []):
                if member.get("email", "").lower() == recipient_email.lower():
                    chat_id = chat.get("id")
                    break
    
    # If no chat exists, create one (simplified - see full implementation above)
    if not chat_id:
        # Create chat logic here
        pass
    
    # Send message
    result = await mcp.teams.send_chat_message(
        user_integration_id=integration.id,
        chat_id=chat_id,
        message=message,
        content_type="html"
    )
    
    return result
```

## Rate Limits

| Endpoint | Rate Limit |
|----------|------------|
| `/teams/messages/send-to-user` | 30 requests per minute |

## Required Scopes

When connecting Microsoft 365 integration, ensure these scopes are granted:

- ✅ `Chat.ReadWrite` - Send and read Teams messages
- ✅ `User.Read.All` - Look up users by email
- ✅ `Team.ReadBasic.All` - Access basic team info
- ✅ `offline_access` - Refresh tokens

## Troubleshooting

### Common Issues

**1. "Microsoft 365 not connected"**

**Solution:** User needs to connect their Microsoft 365 account first:
```bash
POST /api/v1/connect/microsoft_365/connect
```

**2. "Could not find user with email X"**

**Cause:** Recipient is not in the same organization or email is incorrect.

**Solution:** 
- Verify the email address is correct
- Ensure recipient is in the same Microsoft 365 tenant
- Check recipient's account is active

**3. "Missing Chat.ReadWrite scope"**

**Solution:** Reconnect Microsoft 365 with required scopes:
```python
required_scopes = [
    "Chat.ReadWrite",
    "User.Read.All",
    "Team.ReadBasic.All",
    "offline_access"
]
```

**4. Rate limit exceeded**

**Solution:** Implement retry logic with exponential backoff:
```python
import asyncio
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=10)
)
async def send_with_retry(recipient_email, message, token):
    return await send_teams_message(recipient_email, message, token)
```

## Best Practices

### 1. Error Handling

Always wrap API calls in try-except blocks:

```python
try:
    result = await send_teams_message(
        recipient_email="user@company.com",
        message="Hello!",
        auth_token=token
    )
    logger.info(f"Message sent: {result['message_id']}")
except httpx.HTTPStatusError as e:
    if e.response.status_code == 404:
        logger.warning(f"User not found: {recipient_email}")
    else:
        logger.error(f"Failed to send message: {e}")
except Exception as e:
    logger.error(f"Unexpected error: {e}")
```

### 2. Message Formatting

- Keep messages concise and actionable
- Use HTML for better readability
- Include relevant links
- Add emojis for visual clarity (✅ 🚨 📋 etc.)

### 3. Performance

- Cache integration status to avoid repeated lookups
- Batch notifications when possible
- Use async/await for concurrent sends

```python
# Send to multiple users concurrently
async def notify_team(team_emails: list[str], message: str, token: str):
    tasks = [
        send_teams_message(email, message, token)
        for email in team_emails
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return results
```

### 4. Security

- Never log message content (may contain sensitive data)
- Validate recipient emails before sending
- Use service accounts for system notifications
- Implement rate limiting on your side too

## Additional Endpoints

### List User's Chats

```bash
GET /api/v1/connect/microsoft/teams/chats?top=50
```

Returns list of user's chats with metadata including chat IDs and members.

### Send to Specific Chat ID

If you already have a chat ID:

```bash
POST /api/v1/connect/microsoft/teams/chats/{chat_id}/messages
  ?message=Hello
  &content_type=text
```

## Support

For issues or questions:
- Check logs for detailed error messages
- Verify Microsoft 365 integration status
- Contact: support@synteraiq.com

## Related Documentation

- [Connect IQ Overview](./README.md)
- [Microsoft Graph API - Chat Messages](https://learn.microsoft.com/en-us/graph/api/chat-post-messages)
- [OAuth Setup Guide](../../../docs/connect_iq/OAUTH_SETUP.md)


