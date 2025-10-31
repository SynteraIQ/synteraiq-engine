# Teams 1:1 Messaging - Quick Start Guide

Send Microsoft Teams messages to users by email address in 3 simple steps.

## 🚀 Quick Example

```bash
curl -X POST "https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -d "recipient_email=colleague@company.com" \
  -d "message=Hi! Your task is ready." \
  -d "content_type=text"
```

**Response:**
```json
{
  "success": true,
  "message": "Message sent successfully",
  "message_id": "1730472837382",
  "chat_id": "19:abc123...",
  "recipient_email": "colleague@company.com",
  "created_datetime": "2024-10-31T14:30:45.123Z"
}
```

## 📋 How It Works

1. **You provide:** Recipient's email address + message
2. **System automatically:** Finds existing chat OR creates new chat
3. **Message sent:** Returns message ID and chat details

## 🔑 Prerequisites

1. User connected Microsoft 365 via Connect IQ
2. Required scopes: `Chat.ReadWrite`, `User.Read.All`
3. Valid JWT authentication token

## 💻 Code Examples

### Python

```python
import httpx

async def send_teams_msg(recipient: str, msg: str, token: str):
    response = await httpx.post(
        "https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user",
        params={
            "recipient_email": recipient,
            "message": msg,
            "content_type": "text"
        },
        headers={"Authorization": f"Bearer {token}"}
    )
    return response.json()

# Usage
result = await send_teams_msg(
    "jane@company.com",
    "Meeting in 15 minutes!",
    "your-token"
)
print(f"Sent! Message ID: {result['message_id']}")
```

### JavaScript

```javascript
async function sendTeamsMessage(recipientEmail, message, token) {
  const url = new URL(
    'https://api.synteraiq.com/api/v1/connect/microsoft/teams/messages/send-to-user'
  );
  url.searchParams.append('recipient_email', recipientEmail);
  url.searchParams.append('message', message);
  url.searchParams.append('content_type', 'text');

  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}` }
  });

  return await response.json();
}

// Usage
const result = await sendTeamsMessage(
  'colleague@company.com',
  'Task completed!',
  'your-token'
);
console.log('Message ID:', result.message_id);
```

## 🎨 HTML Formatting

Send rich formatted messages:

```python
html_msg = """
<h2>🎉 Task Completed</h2>
<p><strong>Task:</strong> Database Migration</p>
<p><strong>Status:</strong> ✅ Success</p>
<p><a href="https://app.com/task/123">View Details</a></p>
"""

await send_teams_msg(
    "manager@company.com",
    html_msg,
    token,
    content_type="html"  # Important!
)
```

## 📊 API Reference

### Endpoint
```
POST /api/v1/connect/microsoft/teams/messages/send-to-user
```

### Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `recipient_email` | string | ✅ | User's email (same org) |
| `message` | string | ✅ | Message content |
| `content_type` | string | No | `text` or `html` (default: `text`) |

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `success` | boolean | Always `true` on success |
| `message` | string | Status message |
| `message_id` | string | Teams message ID |
| `chat_id` | string | Chat ID (for future reference) |
| `recipient_email` | string | Confirmed recipient |
| `created_datetime` | string | ISO timestamp |

## ⚠️ Error Handling

```python
try:
    result = await send_teams_msg(recipient, msg, token)
    print(f"✅ Sent: {result['message_id']}")
except httpx.HTTPStatusError as e:
    if e.response.status_code == 404:
        print("❌ User not connected to Microsoft 365")
    elif e.response.status_code == 400:
        print("❌ Invalid email address")
    else:
        print(f"❌ Error: {e.response.text}")
```

## 🔒 Security Notes

- Recipient must be in same Microsoft 365 organization
- Tokens auto-refresh (no manual handling needed)
- All messages are audit-logged
- Rate limit: 30 requests/minute

## 💡 Use Cases

1. **Automated Notifications**
   ```python
   await send_teams_msg(user.email, f"Your order #{order_id} shipped!", token)
   ```

2. **Task Assignments**
   ```python
   await send_teams_msg(
       assignee.email,
       f"<strong>New Task:</strong> {task.title}<br>Due: {task.due_date}",
       token,
       content_type="html"
   )
   ```

3. **Alerts**
   ```python
   await send_teams_msg(
       admin.email,
       f"🚨 System Alert: High CPU usage on server-{server_id}",
       token
   )
   ```

## 🆘 Troubleshooting

| Error | Cause | Solution |
|-------|-------|----------|
| 404 Not Found | MS 365 not connected | User needs to connect via `/connect/microsoft_365/connect` |
| 404 User not found | Email not in org | Verify email address and organization |
| 403 Forbidden | Missing scopes | Reconnect with `Chat.ReadWrite` scope |
| 400 Bad Request | Invalid email | Check email format |

## 📚 Full Documentation

For detailed documentation, see [TEAMS_CHAT_API.md](./TEAMS_CHAT_API.md)

## 🔗 Related Endpoints

- `GET /api/v1/connect/microsoft/teams/chats` - List user's chats
- `POST /api/v1/connect/microsoft/teams/chats/{chat_id}/messages` - Send to specific chat
- `GET /api/v1/connect/microsoft/teams` - List user's teams
- `POST /api/v1/connect/microsoft/teams/{team_id}/channels/{channel_id}/messages` - Send to channel

---

**Need Help?** Check the [full API documentation](./TEAMS_CHAT_API.md) or contact support@synteraiq.com


