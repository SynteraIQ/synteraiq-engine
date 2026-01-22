# Postman Collection Setup Guide

## Import Collection

1. Open Postman
2. Click **Import** button
3. Select `BeezOps_AI_Widget.postman_collection.json`
4. Collection will appear in your workspace

## Environment Setup

### Create Environment

1. Click **Environments** in left sidebar
2. Click **+** to create new environment
3. Name it: `BeezOps Local` or `BeezOps Production`

### Set Variables

Add the following variables:

| Variable | Initial Value | Current Value | Description |
|----------|--------------|---------------|-------------|
| `base_url` | `http://localhost:8000` | `https://your-domain.com` | Backend API base URL |
| `session_id` | (empty) | (auto-set) | Session ID (auto-populated from responses) |

### For Production

Update `base_url` to your Digital Ocean domain:
```
base_url = https://your-digital-ocean-domain.com
```

## Collection Structure

### Assistant Chat Endpoints

1. **Send Chat Message (Basic)**
   - Tests basic chat without session ID
   - Auto-stores session_id for next request

2. **Send Chat Message (With Session)**
   - Tests conversation continuity
   - Uses stored session_id

3. **Send Chat Message (Knowledge Base Query)**
   - Tests KB grounding
   - Should return citations if KB has relevant content

4. **Send Chat Message (Error - Empty Message)**
   - Tests validation (should return 400)

5. **Send Chat Message (Error - Message Too Long)**
   - Tests validation (should return 400 for >2000 chars)

### Public Chat Endpoints

1. **Send Public Chat Message (Basic)**
   - Tests public endpoint
   - No authentication required

2. **Send Public Chat Message (With Session)**
   - Tests with session and page context

3. **Stream Chat Message (SSE)**
   - Tests streaming response
   - Requires Accept: text/event-stream header

## Running Tests

### Quick Test

1. Select `BeezOps Local` or `BeezOps Production` environment
2. Open **Assistant Chat** → **Send Chat Message (Basic)**
3. Click **Send**
4. Check response:
   - Status: 200
   - Body contains: `session_id`, `text`, `citations`

### Test Conversation Flow

1. Run **Send Chat Message (Basic)**
   - Note the `session_id` in response
2. Run **Send Chat Message (With Session)**
   - Uses the session_id from step 1
   - Should maintain conversation context

### Test Knowledge Base

1. Run **Send Chat Message (Knowledge Base Query)**
2. Check `citations` array in response
3. Should contain relevant KB documents if available

### Test Error Handling

1. Run **Send Chat Message (Error - Empty Message)**
   - Should return 400 with error message
2. Run **Send Chat Message (Error - Message Too Long)**
   - Should return 400 with error message

## Expected Responses

### Success Response (200)

```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "text": "BeezOps offers comprehensive financial services...",
  "citations": [
    {
      "title": "Services Overview",
      "snippet": "BeezOps provides...",
      "source": "services.pdf"
    }
  ]
}
```

### Error Response (400)

```json
{
  "detail": {
    "message": "Message cannot be empty",
    "code": "EMPTY_MESSAGE"
  }
}
```

### Rate Limit Response (429)

```json
{
  "detail": "Rate limit exceeded: 30 per 1 minute"
}
```

## Troubleshooting

### Connection Refused

**Issue**: Cannot connect to backend

**Solutions**:
- Verify `base_url` is correct
- Check backend is running
- Verify firewall/network allows connection

### CORS Errors

**Issue**: CORS errors in Postman (unlikely, but possible)

**Solutions**:
- Postman usually doesn't have CORS issues
- If testing from browser, ensure CORS is configured
- Check `ENABLE_CORS=true` and `CORS_ORIGINS` on backend

### 401/403 Errors

**Issue**: Authentication errors

**Solutions**:
- Assistant and Public endpoints don't require auth
- If you see auth errors, check router configuration

### 500 Errors

**Issue**: Internal server errors

**Solutions**:
- Check backend logs
- Verify Gemini API key is set
- Check File Search Store is configured
- Verify all environment variables are set

### Empty Citations

**Issue**: No citations in response

**Solutions**:
- Verify `FILE_SEARCH_STORE_NAME` is set correctly
- Check knowledge base has documents uploaded
- Verify store exists and files are associated
- Check backend logs for File Search errors

## Rate Limiting

- **Assistant Chat**: 30 requests per minute
- **Public Chat**: 20 requests per minute

If you hit rate limits:
- Wait 1 minute before retrying
- Or use different IP addresses
- Or upgrade Gemini API tier

## Tips

1. **Use Environment Variables**: Switch between local and production easily
2. **Auto-save Session ID**: Tests automatically save session_id for continuity
3. **Check Test Results**: Each request has automated tests
4. **View Response Time**: Check Postman's response time indicator
5. **Export Collection**: Share with team members

## Example Test Scenarios

### Scenario 1: New User Conversation

1. Send: "What services do you offer?"
2. Send: "Tell me more about IUL"
3. Send: "How do I get started?"

### Scenario 2: Knowledge Base Query

1. Send: "What is down-market protection?"
2. Check citations array for KB sources
3. Verify response uses KB context

### Scenario 3: Error Handling

1. Send empty message → Should get 400
2. Send very long message → Should get 400
3. Send rapid requests → Should get 429 (rate limit)


