# BeezOps AI Widget - Backend Deployment Guide

This guide covers backend configuration for the BeezOps AI Widget deployed on Digital Ocean.

## Environment Variables

Add the following to your `.env` file on Digital Ocean:

```bash
# Enable CORS for production (required for Netlify frontend)
ENABLE_CORS=true

# CORS allowed origins (comma-separated, no spaces)
# Add your Netlify domain and any custom domains
CORS_ORIGINS=https://your-netlify-site.netlify.app,https://your-custom-domain.com

# Gemini API Configuration
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
FILE_SEARCH_STORE_NAME=fileSearchStores/your-store-id-here
```

## CORS Configuration

The backend uses `ENABLE_CORS` environment variable to control CORS middleware:

- **Development**: Set `ENABLE_CORS=true` with localhost origins
- **Production**: Set `ENABLE_CORS=true` with your Netlify domain(s)

### Example CORS_ORIGINS

```bash
# Single domain
CORS_ORIGINS=https://beezops.netlify.app

# Multiple domains (comma-separated, no spaces)
CORS_ORIGINS=https://beezops.netlify.app,https://www.beezops.com,https://beezops.com
```

## Knowledge Base Setup

### 1. Create File Search Store

```bash
cd /path/to/synteraiq-engine
python scripts/kb_bootstrap.py --folder ./kb_docs
```

The script will:
- Create a File Search store
- Upload all documents from `kb_docs/` folder
- Return the store name (e.g., `fileSearchStores/beezopskb-xxxxx`)

### 2. Update Environment Variable

Add the returned store name to your `.env`:

```bash
FILE_SEARCH_STORE_NAME=fileSearchStores/beezopskb-xxxxx
```

### 3. Restart Service

```bash
# Systemd
sudo systemctl restart synteraiq-engine

# PM2
pm2 restart synteraiq-engine

# Docker
docker-compose restart
```

## API Endpoints

The widget uses the following endpoints:

### Assistant Chat Endpoint

```
POST /api/v1/assistant/chat
```

**Request:**
```json
{
  "message": "What services do you offer?",
  "session_id": "optional-session-id"
}
```

**Response:**
```json
{
  "session_id": "session-id",
  "text": "AI response text",
  "citations": [
    {
      "title": "Document Title",
      "snippet": "Relevant text snippet",
      "source": "source-identifier"
    }
  ]
}
```

**Rate Limiting**: 30 requests per minute per IP

## Testing

### 1. Test CORS

```bash
curl -X OPTIONS https://your-domain.com/api/v1/assistant/chat \
  -H "Origin: https://your-netlify-site.netlify.app" \
  -H "Access-Control-Request-Method: POST" \
  -v
```

Should return `Access-Control-Allow-Origin` header.

### 2. Test Endpoint

```bash
curl -X POST https://your-domain.com/api/v1/assistant/chat \
  -H "Content-Type: application/json" \
  -H "Origin: https://your-netlify-site.netlify.app" \
  -d '{"message": "Hello", "session_id": "test-123"}'
```

### 3. Check Logs

```bash
# View recent logs
tail -f logs/synteraiq-engine.log

# Or if using systemd
journalctl -u synteraiq-engine -f
```

## Troubleshooting

### CORS Errors

**Symptoms**: Browser console shows CORS errors

**Solutions**:
1. Verify `ENABLE_CORS=true` is set
2. Check `CORS_ORIGINS` includes exact Netlify domain (with `https://`)
3. Ensure no trailing slashes in origins
4. Restart backend service
5. Check backend logs for CORS middleware initialization

### Rate Limit Errors (429)

**Symptoms**: "High demand" messages or 429 errors

**Solutions**:
1. Free tier Gemini API: 5 requests/minute
2. Upgrade to paid tier for production
3. Implement client-side rate limiting
4. Monitor quota usage at https://ai.dev/usage

### Knowledge Base Not Working

**Symptoms**: Responses don't use KB context

**Solutions**:
1. Verify `FILE_SEARCH_STORE_NAME` format: `fileSearchStores/xxxxx`
2. Check store exists: Re-run bootstrap script
3. Verify files uploaded: Check bootstrap script output
4. Check backend logs for File Search errors
5. Verify Gemini API key has File Search access

### Microphone Permission Issues

**Note**: This is a frontend issue, but backend must be HTTPS

**Solutions**:
1. Ensure backend is served over HTTPS
2. Frontend must also be HTTPS (Netlify provides this)
3. Browser requires secure context for microphone access

## Monitoring

### Key Metrics to Monitor

1. **API Response Times**: Should be < 2s for chat
2. **Error Rates**: Monitor 429, 500 errors
3. **Gemini API Quota**: Track usage at https://ai.dev/usage
4. **CORS Errors**: Monitor browser console errors
5. **File Search Errors**: Check logs for retrieval failures

### Log Locations

- Application logs: `logs/synteraiq-engine.log`
- System logs: `journalctl -u synteraiq-engine` (if systemd)
- PM2 logs: `pm2 logs synteraiq-engine`

## Security Checklist

- [ ] `ENABLE_CORS=true` set (required for production)
- [ ] `CORS_ORIGINS` contains only your domains (no wildcards)
- [ ] All domains use HTTPS
- [ ] `GEMINI_API_KEY` is secure (not in code)
- [ ] Backend served over HTTPS
- [ ] Rate limiting enabled (30/min default)
- [ ] Input validation on all endpoints
- [ ] Error messages don't expose sensitive info

## Production Checklist

- [ ] Environment variables configured
- [ ] CORS enabled and configured
- [ ] File Search Store created
- [ ] Knowledge base documents uploaded
- [ ] Backend accessible via HTTPS
- [ ] API endpoints tested
- [ ] CORS tested from Netlify domain
- [ ] Rate limiting verified
- [ ] Logging configured
- [ ] Monitoring set up


