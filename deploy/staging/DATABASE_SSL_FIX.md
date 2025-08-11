# Database SSL Configuration Fix for Staging

## Problem

The staging environment was failing with this error:
```
ERROR: connect() got an unexpected keyword argument 'sslmode'
```

## Root Cause

The issue occurs because:

1. **Digital Ocean** provides managed PostgreSQL URLs with `sslmode=require` parameter
2. **asyncpg** (our async PostgreSQL driver) doesn't recognize the `sslmode` parameter
3. **psycopg2** uses `sslmode`, but **asyncpg** handles SSL differently

## Solution

### 1. Updated `core_platform/db/async_session.py`
- Automatically removes `sslmode` parameters from DATABASE_URL
- Enables SSL by default for remote connections (staging/production)
- Disables SSL only for localhost connections

### 2. Updated `deploy/staging/bootstrap_staging.sh`
- Removes `sslmode` parameters before creating the async engine
- Handles URL parsing properly

### 3. Created `deploy/staging/fix_database_url.py`
- Utility script to fix DATABASE_URL format
- Can be run independently to validate URL conversion

## How SSL Works Now

| Environment | SSL Behavior | Configuration |
|-------------|--------------|---------------|
| **Local** | Disabled | `ssl=False` (localhost/127.0.0.1) |
| **Staging** | Enabled | `ssl=True` (auto-detected remote connection) |
| **Production** | Enabled | `ssl=True` (auto-detected remote connection) |

## Environment Variables

You can override SSL behavior:

```bash
# Force disable SSL
DB_SSL_MODE=disable

# Force enable SSL
DB_SSL_MODE=require
```

## Deployment

For staging deployment on Digital Ocean:

1. **App Platform** will provide `DATABASE_URL` with `sslmode=require`
2. Our code automatically strips `sslmode` and enables SSL properly
3. No manual configuration needed

## Testing

To test the fix locally:

```bash
# Set a mock staging URL
export DATABASE_URL="postgresql://user:pass@host:5432/db?sslmode=require"

# Run the fix script
python3 deploy/staging/fix_database_url.py

# Check the output
echo $ASYNC_DATABASE_URL
```

## Verification

The fix is working when you see these logs:

```
✅ Removed sslmode parameter (asyncpg handles SSL automatically)
Async engine created for: postgresql+asyncpg://user:***@host:5432/db
```

No more `sslmode` connection errors! 🎉