# Chat API Documentation

## Base URL
`http://localhost:5002/chat`

## Authentication
All endpoints require Bearer token authentication except WebSocket and test endpoints.

## Endpoints

### Channel Management

#### Create Channel
```
POST /channels
Body: {
  "name": "string",
  "description": "string",
  "is_private": false
}
```

#### Get Channels
```
GET /channels
Response: Array of channels with member count
```

#### Join Channel
```
POST /channels/{channel_id}/join
```

#### Leave Channel
```
DELETE /channels/{channel_id}/leave
```

### Messages

#### Send Channel Message
```
POST /channels/{channel_id}/messages
Body: {
  "content": "string",
  "message_type": "text"
}
```

#### Get Channel Messages
```
GET /channels/{channel_id}/messages?limit=50&offset=0
```

#### Edit Message
```
PUT /messages/{message_id}
Body: {
  "content": "updated content"
}
```

#### Delete Message
```
DELETE /messages/{message_id}
```

### Direct Messages

#### Send Direct Message
```
POST /direct-messages
Body: {
  "receiver_id": "user_id",
  "content": "Hello",
  "message_type": "text"
}
```

#### Get Direct Messages
```
GET /direct-messages/{user_id}?limit=50&offset=0
```

#### Get Unread Count
```
GET /direct-messages/unread/count
```

### User Status

#### Update Status
```
POST /status
Body: {
  "status": "online|offline|away|busy"
}
```

#### Get Online Users
```
GET /status/online
```

#### Get User Status
```
GET /status/{user_id}
```

### Reactions

#### Add Reaction
```
POST /messages/{message_id}/reactions
Body: {
  "emoji": "👍"
}
```

#### Remove Reaction
```
DELETE /messages/{message_id}/reactions/{emoji}
```

### AI Conversations

#### Create Session
```
POST /conversations
Body: {
  "assistant_type": "general|capex|opex",
  "context_data": {}
}
```

#### Send Message to AI
```
POST /conversations/{session_id}/messages
Body: {
  "content": "Tell me about CapEx proposals"
}
```

#### Get Conversation History
```
GET /conversations/{session_id}/messages
```

#### Close Session
```
DELETE /conversations/{session_id}
```

### Search

#### Search Messages
```
GET /search?query=keyword&limit=20
```

### Activity

#### Get Recent Activity
```
GET /activity/recent?limit=10
```

### WebSocket

#### Connect
```
ws://localhost:5002/chat/ws/{user_id}
```

#### Message Types
- `subscribe_channel`: Subscribe to channel updates
- `unsubscribe_channel`: Unsubscribe from channel
- `ping`: Keep connection alive

#### Event Types (Received)
- `channel_message`: New message in channel
- `direct_message`: New direct message
- `user_status_update`: User status changed

## Example Usage

### JavaScript/TypeScript WebSocket Client
```typescript
const ws = new WebSocket('ws://localhost:5002/chat/ws/user123');

ws.onopen = () => {
  // Subscribe to a channel
  ws.send(JSON.stringify({
    type: 'subscribe_channel',
    channel_id: 1
  }));
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  
  switch(data.type) {
    case 'channel_message':
      console.log('New message:', data.message);
      break;
    case 'user_status_update':
      console.log('User status:', data.user_id, data.status);
      break;
  }
};
```

### Send Message with Fetch
```typescript
async function sendMessage(channelId: number, content: string) {
  const response = await fetch(`/chat/channels/${channelId}/messages`, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ content, message_type: 'text' })
  });
  
  return response.json();
}
```