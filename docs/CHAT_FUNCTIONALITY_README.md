# Chat Functionality for SynteraIQ Engine

## Overview

This document describes the comprehensive chat functionality that has been added to the SynteraIQ Engine, providing enterprise-grade chat capabilities similar to the capex-enterprise-agent but integrated with the multi-agent architecture of SynteraIQ.

## Features

### 🚀 **Core Chat Features**
- **Channel Management**: Create, join, and manage chat channels
- **Direct Messaging**: Private conversations between users
- **Real-time Messaging**: WebSocket-based real-time communication
- **Message Reactions**: Emoji reactions on messages
- **User Status**: Online/offline status tracking
- **Message History**: Persistent message storage and retrieval

### 🤖 **AI Integration**
- **AI-Powered Responses**: Integration with SynteraIQ's agent system
- **Conversation Sessions**: Persistent AI conversation sessions
- **Multi-Assistant Support**: CapEx, OpEx, and general assistants
- **Streaming Responses**: Real-time AI response streaming
- **Context Awareness**: Maintains conversation context across sessions

### 🔧 **Advanced Features**
- **Search Functionality**: Search through messages
- **Activity Tracking**: Recent activity monitoring
- **Message Editing**: Edit and delete messages
- **Read Receipts**: Track message read status
- **Metadata Storage**: AI model information and processing metrics

## Architecture

### Database Schema

```sql
-- Core chat tables
chat_channels          -- Chat channels
chat_channel_members   -- Channel membership
chat_messages         -- Channel messages
chat_message_reactions -- Message reactions
direct_messages       -- Private messages
user_statuses         -- User online status

-- AI conversation tables
conversation_sessions -- AI conversation sessions
conversation_messages -- AI conversation messages
```

### Service Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Chat Router                              │
├─────────────────────────────────────────────────────────────┤
│  Channel Management  │  Message Handling  │  AI Integration │
├─────────────────────────────────────────────────────────────┤
│                    Chat Service                             │
├─────────────────────────────────────────────────────────────┤
│  Multi-Agent System  │  Assistant Service  │  Database      │
└─────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Channel Management

```http
POST   /chat/channels                    # Create channel
GET    /chat/channels                    # List channels
POST   /chat/channels/{id}/join          # Join channel
DELETE /chat/channels/{id}/leave         # Leave channel
```

### Message Handling

```http
POST   /chat/channels/{id}/messages      # Send channel message
GET    /chat/channels/{id}/messages      # Get channel messages
PUT    /chat/messages/{id}               # Edit message
DELETE /chat/messages/{id}               # Delete message
```

### Direct Messaging

```http
POST   /chat/direct-messages             # Send direct message
GET    /chat/direct-messages/{user_id}   # Get direct messages
GET    /chat/direct-messages/unread/count # Get unread count
```

### User Status

```http
POST   /chat/status                      # Update user status
GET    /chat/status/online               # Get online users
GET    /chat/status/{user_id}            # Get user status
```

### AI Conversations

```http
POST   /chat/conversations               # Create AI session
POST   /chat/conversations/{id}/messages # Send AI message
GET    /chat/conversations/{id}/messages # Get AI messages
DELETE /chat/conversations/{id}          # Close AI session
```

### Reactions

```http
POST   /chat/messages/{id}/reactions     # Add reaction
DELETE /chat/messages/{id}/reactions/{emoji} # Remove reaction
```

### Search & Activity

```http
GET    /chat/search                      # Search messages
GET    /chat/activity/recent             # Recent activity
```

### WebSocket

```http
WS     /chat/ws/{user_id}               # Real-time chat
```

## Usage Examples

### Creating a Channel

```python
import requests

# Create a new channel
response = requests.post("/chat/channels", json={
    "name": "capex-discussions",
    "description": "CapEx related discussions",
    "is_private": False
})
```

### Sending a Message

```python
# Send a channel message
response = requests.post("/chat/channels/1/messages", json={
    "content": "Hello everyone!",
    "message_type": "text"
})
```

### AI Conversation

```python
# Create AI conversation session
session = requests.post("/chat/conversations", json={
    "assistant_type": "capex",
    "context_data": {"project_type": "infrastructure"}
})

# Send message to AI
response = requests.post(f"/chat/conversations/{session['session_id']}/messages", json={
    "content": "I need help with a CapEx request for IT infrastructure",
    "message_type": "user"
})
```

### WebSocket Connection

```javascript
// Connect to WebSocket
const ws = new WebSocket(`ws://localhost:8000/chat/ws/${userId}`);

// Subscribe to channel
ws.send(JSON.stringify({
    type: "subscribe_channel",
    channel_id: 1
}));

// Listen for messages
ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    console.log("Received:", data);
};
```

## AI Integration

### Assistant Types

The chat system supports multiple AI assistants:

- **CapEx Assistant**: Specialized for capital expenditure requests
- **OpEx Assistant**: Specialized for operational expense requests  
- **General Assistant**: General-purpose assistance

### AI Response Format

```json
{
    "content": "I can help you with your CapEx request...",
    "confidence_score": 85,
    "processing_time_ms": 1200,
    "metadata": {
        "assistant_type": "capex",
        "model": "gpt-4o"
    },
    "suggested_actions": [
        "create_proposal",
        "check_budget",
        "validate_request"
    ],
    "follow_up_questions": [
        "What is your budget range?",
        "When do you need this by?"
    ]
}
```

## Database Setup

Run the SQL script to create chat tables:

```bash
psql -d your_database -f scripts/db/create_chat_tables.sql
```

## Configuration

### Environment Variables

```bash
# Chat configuration
CHAT_ENABLED=true
CHAT_MAX_MESSAGE_LENGTH=1000
CHAT_MAX_CHANNELS_PER_USER=50
CHAT_MESSAGE_RETENTION_DAYS=365

# AI configuration
OPENAI_API_KEY=your_openai_key
AI_MODEL=gpt-4o
AI_MAX_TOKENS=2000
```

### Dependencies

Add to `requirements.txt`:

```
fastapi[websockets]
websockets
```

## Security Features

- **Authentication**: JWT-based authentication
- **Authorization**: Role-based access control
- **Input Validation**: Comprehensive input sanitization
- **Rate Limiting**: Message rate limiting
- **SQL Injection Protection**: Parameterized queries

## Performance Considerations

- **Database Indexing**: Optimized indexes for message queries
- **Connection Pooling**: Efficient database connection management
- **Caching**: Redis caching for frequently accessed data
- **Message Pagination**: Efficient message retrieval
- **WebSocket Management**: Connection pooling and cleanup

## Monitoring & Logging

### Log Levels

```python
# Chat service logging
logger.info("User joined channel")
logger.warning("Rate limit exceeded")
logger.error("Database connection failed")
```

### Metrics

- Message count per channel
- AI response times
- User activity levels
- WebSocket connection count

## Testing

### Unit Tests

```python
# Test channel creation
def test_create_channel():
    response = client.post("/chat/channels", json={
        "name": "test-channel",
        "description": "Test channel"
    })
    assert response.status_code == 200
```

### Integration Tests

```python
# Test AI conversation
def test_ai_conversation():
    session = create_conversation_session("capex")
    response = send_ai_message(session.id, "Help with CapEx")
    assert response["content"] is not None
```

## Migration from capex-enterprise-agent

### Key Differences

| Feature | capex-enterprise-agent | SynteraIQ Engine |
|---------|----------------------|------------------|
| **Architecture** | Single ReAct Agent | Multi-Agent System |
| **AI Integration** | LangChain Tools | Specialized Agents |
| **Conversation** | Session-based | Persistent Sessions |
| **Scalability** | Limited | High (Parallel Processing) |
| **Extensibility** | Tool-based | Agent-based |

### Migration Steps

1. **Database Migration**: Run chat table creation script
2. **API Updates**: Update client code to use new endpoints
3. **AI Integration**: Configure assistant types
4. **Testing**: Verify functionality with new system

## Troubleshooting

### Common Issues

1. **WebSocket Connection Failed**
   - Check authentication
   - Verify user_id parameter
   - Check CORS configuration

2. **AI Responses Not Working**
   - Verify OpenAI API key
   - Check assistant configuration
   - Review error logs

3. **Database Connection Issues**
   - Verify database credentials
   - Check table existence
   - Review connection pool settings

### Debug Endpoints

```http
POST /chat/test                    # Test chat functionality
POST /chat/message                 # Test AI message processing
POST /chat/message/stream          # Test streaming responses
```

## Future Enhancements

### Planned Features

- **File Sharing**: Upload and share files in chat
- **Voice Messages**: Audio message support
- **Video Calls**: Integrated video calling
- **Advanced Search**: Full-text search with filters
- **Message Threading**: Reply threads in channels
- **Bots Integration**: Custom chatbot support
- **Analytics Dashboard**: Chat analytics and insights

### Performance Improvements

- **Message Caching**: Redis-based message caching
- **Database Sharding**: Horizontal database scaling
- **CDN Integration**: Static content delivery
- **Load Balancing**: Multiple server instances

## Support

For issues and questions:

1. Check the troubleshooting section
2. Review application logs
3. Test with debug endpoints
4. Contact the development team

## License

This chat functionality is part of the SynteraIQ Engine and follows the same licensing terms. 