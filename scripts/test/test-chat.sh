#!/bin/bash

# Test Chat API Endpoints

echo "🧪 Testing Chat API Endpoints..."
echo "================================"

API_URL="http://localhost:5002"

# Test the chat test endpoint
echo -e "\n1. Testing chat test endpoint..."
curl -X POST $API_URL/chat/test \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello from test"}' | jq

# Get a test token
echo -e "\n2. Getting test token..."
TOKEN_RESPONSE=$(curl -s -X POST $API_URL/auth/test-token?email=test@example.com)
TOKEN=$(echo $TOKEN_RESPONSE | jq -r '.token')

if [ "$TOKEN" = "null" ] || [ -z "$TOKEN" ]; then
    echo "❌ Failed to get auth token"
    exit 1
fi

echo "✅ Got token: ${TOKEN:0:20}..."

# Create a channel
echo -e "\n3. Creating a test channel..."
CHANNEL_RESPONSE=$(curl -s -X POST $API_URL/chat/channels \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "test-channel-'$(date +%s)'",
    "description": "Test channel created by script"
  }')

CHANNEL_ID=$(echo $CHANNEL_RESPONSE | jq -r '.id')

if [ "$CHANNEL_ID" = "null" ] || [ -z "$CHANNEL_ID" ]; then
    echo "❌ Failed to create channel"
    echo "Response: $CHANNEL_RESPONSE"
    exit 1
fi

echo "✅ Created channel with ID: $CHANNEL_ID"

# Send a message
echo -e "\n4. Sending a message to the channel..."
MESSAGE_RESPONSE=$(curl -s -X POST $API_URL/chat/channels/$CHANNEL_ID/messages \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "Hello from test script!",
    "message_type": "text"
  }')

MESSAGE_ID=$(echo $MESSAGE_RESPONSE | jq -r '.id')

if [ "$MESSAGE_ID" = "null" ] || [ -z "$MESSAGE_ID" ]; then
    echo "❌ Failed to send message"
    echo "Response: $MESSAGE_RESPONSE"
else
    echo "✅ Sent message with ID: $MESSAGE_ID"
fi

# Get channels
echo -e "\n5. Getting list of channels..."
curl -s -X GET $API_URL/chat/channels \
  -H "Authorization: Bearer $TOKEN" | jq

# Test AI conversation
echo -e "\n6. Testing AI conversation..."
SESSION_RESPONSE=$(curl -s -X POST $API_URL/chat/conversations \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "assistant_type": "general"
  }')

SESSION_ID=$(echo $SESSION_RESPONSE | jq -r '.session_id')

if [ "$SESSION_ID" != "null" ] && [ -n "$SESSION_ID" ]; then
    echo "✅ Created AI session: $SESSION_ID"
    
    # Send message to AI
    echo -e "\n7. Sending message to AI..."
    AI_RESPONSE=$(curl -s -X POST $API_URL/chat/conversations/$SESSION_ID/messages \
      -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json" \
      -d '{
        "content": "Hello AI, can you help me with a CapEx proposal?"
      }')
    
    echo "AI Response:"
    echo $AI_RESPONSE | jq
fi

echo -e "\n✅ Chat API tests completed!"