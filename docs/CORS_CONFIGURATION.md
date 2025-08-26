# CORS Configuration Guide

## Overview

This application supports flexible CORS (Cross-Origin Resource Sharing) configuration to work in different deployment scenarios.

## Default Behavior

**By default, CORS middleware is DISABLED** in the application, assuming that nginx or another reverse proxy handles CORS headers at the infrastructure level.

## Configuration

### Environment Variable

```bash
ENABLE_CORS_MIDDLEWARE=true|false  # Default: false
```

### When to Enable/Disable

| Environment | ENABLE_CORS_MIDDLEWARE | Reason |
|------------|------------------------|--------|
| Local Development | `true` | No nginx proxy, app handles CORS |
| Docker Development | `true` | Direct container access |
| Staging (with nginx) | `false` (default) | nginx handles CORS |
| Production (with nginx) | `false` (default) | nginx handles CORS |

## Configuration Examples

### Local Development (.env)
```bash
# Enable CORS in app for local development
ENABLE_CORS_MIDDLEWARE=true
CORS_ALLOW_ORIGINS=["http://localhost:3000","http://localhost:3001"]
TRUSTED_HOSTS=["localhost","127.0.0.1"]
```

### Production with nginx (.env.production)
```bash
# CORS handled by nginx - app middleware disabled by default
# ENABLE_CORS_MIDDLEWARE=false  # Don't need to set, false is default
# No need to set CORS_ALLOW_ORIGINS since nginx handles it
```

### Staging (.env.staging)
```bash
# Default is false - nginx handles CORS
# Only set if you need app-level CORS for testing
# ENABLE_CORS_MIDDLEWARE=true  # Uncomment only if needed
```

## nginx Configuration Example

If nginx handles CORS, configure it like this:

```nginx
server {
    listen 80;
    server_name api.example.com;

    location / {
        # CORS headers
        add_header 'Access-Control-Allow-Origin' 'https://app.example.com' always;
        add_header 'Access-Control-Allow-Methods' 'GET, POST, PUT, DELETE, OPTIONS' always;
        add_header 'Access-Control-Allow-Headers' 'Authorization, Content-Type' always;
        add_header 'Access-Control-Allow-Credentials' 'true' always;

        # Handle preflight requests
        if ($request_method = 'OPTIONS') {
            add_header 'Access-Control-Max-Age' 1728000;
            add_header 'Content-Type' 'text/plain charset=UTF-8';
            add_header 'Content-Length' 0;
            return 204;
        }

        proxy_pass http://localhost:8000;
    }
}
```

## Troubleshooting

### Double CORS Headers

**Problem**: Both nginx and app add CORS headers, causing errors.

**Solution**: Set `ENABLE_CORS_MIDDLEWARE=false` to let only nginx handle CORS.

### CORS Errors in Local Development

**Problem**: CORS errors when running locally without nginx.

**Solution**: Set `ENABLE_CORS_MIDDLEWARE=true` in your `.env` file.

### CORS Errors in Production

**Problem**: CORS errors even with nginx configured.

**Check**:
1. Ensure `ENABLE_CORS_MIDDLEWARE=false` (default)
2. Verify nginx CORS configuration is correct
3. Check nginx is actually handling the requests

## Why This Approach?

1. **Performance**: nginx handles CORS more efficiently than application middleware
2. **Single Source of Truth**: Avoids configuration conflicts between layers
3. **Flexibility**: Can still enable app-level CORS when needed (development, testing)
4. **Production-First**: Defaults assume production deployment with proper infrastructure