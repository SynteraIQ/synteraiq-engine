# Feature Flags - Developer Guide

## 📋 Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Quick Start](#quick-start)
4. [Using Feature Flags in Code](#using-feature-flags-in-code)
5. [Adding New Feature Flags](#adding-new-feature-flags)
6. [Admin UI](#admin-ui)
7. [API Endpoints](#api-endpoints)
8. [Configuration](#configuration)
9. [Troubleshooting](#troubleshooting)

---

## Overview

The SynteraIQ feature flag system provides runtime control over features without requiring code deployments. It supports:

- ✅ **Global defaults** via environment variables
- ✅ **Database overrides** at global, account, and workspace levels
- ✅ **Redis caching** for performance (5-minute TTL)
- ✅ **Admin UI** for managing flags
- ✅ **Audit logging** for compliance
- ✅ **FastAPI integration** via dependencies

### Flag Hierarchy (highest priority first)

```
Workspace-level (DB) > Account-level (DB) > Global (DB) > Environment Variable
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Admin UI (Next.js)                      │
│  /syntera/admin/feature-flags                                │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                 FastAPI API Gateway                          │
│  • Public: GET /api/v1/core/feature-flags                   │
│  • Admin: POST /api/v1/admin/feature-flags                  │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│              FeatureFlagService                              │
│  1. Check Redis cache                                        │
│  2. Check PostgreSQL database                                │
│  3. Fallback to environment variable                         │
└───────────────────────────┬─────────────────────────────────┘
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
   ┌────────┐        ┌──────────┐        ┌──────────┐
   │ Redis  │        │PostgreSQL│        │   .env   │
   │ Cache  │        │    DB    │        │   Vars   │
   └────────┘        └──────────┘        └──────────┘
```

### Key Components

| Component | Location | Purpose |
|-----------|----------|---------|
| `FeatureFlagName` | `core_platform/configuration/feature_flags.py` | Enum of all available flags |
| `FeatureFlagService` | `core_platform/services/feature_flag_service.py` | Service layer for flag lookups |
| `FeatureFlagRepository` | `core_platform/repositories/configuration/feature_flag_repository.py` | Database access layer |
| `FeatureFlag` entity | `core_platform/entities/configuration/feature_flag.py` | SQLAlchemy model |
| Admin API | `api_gateway/routers/admin/feature_flags.py` | Admin CRUD endpoints |
| Public API | `api_gateway/routers/core/feature_flags.py` | Read-only public endpoints |
| Admin UI | `apps/admin/app/[slug]/admin/feature-flags/` | Next.js admin interface |

---

## Quick Start

### 1. Check if a Feature is Enabled

```python
from core_platform.configuration.feature_flags import FeatureFlagName, is_feature_enabled

# Simple check (uses environment variable only)
if is_feature_enabled(FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS):
    await send_email(...)
```

### 2. Check with Database Support (Async)

```python
from core_platform.services.feature_flag_service import check_feature_flag
from core_platform.configuration.feature_flags import FeatureFlagName

# Async check with database lookups
if await check_feature_flag(
    FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS,
    workspace_id=workspace_id,
    account_id=account_id,
    session=session
):
    await send_email(...)
```

### 3. Use in FastAPI Routes

```python
from fastapi import APIRouter, Depends
from api_gateway.dependencies.feature_flags import RequireFeatureFlag
from core_platform.configuration.feature_flags import FeatureFlagName

router = APIRouter()

@router.post("/query")
async def query_knowledge(
    _: bool = Depends(RequireFeatureFlag(FeatureFlagName.ENABLE_RAG_QUERY))
):
    """This endpoint requires RAG query to be enabled"""
    # Raises 403 Forbidden if disabled
    return {"message": "Query executed"}
```

---

## Using Feature Flags in Code

### Pattern 1: Synchronous Check (Environment Variables Only)

**Use when:** You don't need database overrides and want the simplest approach.

```python
from core_platform.configuration.feature_flags import FeatureFlagName, is_feature_enabled

def some_function():
    if is_feature_enabled(FeatureFlagName.ENABLE_AI_AUTOFILL):
        # AI autofill logic
        return enhanced_result()
    else:
        # Basic logic
        return basic_result()
```

### Pattern 2: Async Check with Database Support

**Use when:** You need workspace/account-level overrides.

```python
from core_platform.services.feature_flag_service import FeatureFlagService
from core_platform.configuration.feature_flags import FeatureFlagName

async def process_data(session, workspace_id):
    service = FeatureFlagService(session=session)
    
    if await service.is_enabled(
        FeatureFlagName.ENABLE_ADVANCED_ANALYTICS,
        workspace_id=workspace_id
    ):
        return await advanced_analytics()
    else:
        return await basic_analytics()
```

### Pattern 3: FastAPI Dependency (Require Flag)

**Use when:** An entire endpoint should be disabled if flag is off.

```python
from fastapi import Depends
from api_gateway.dependencies.feature_flags import RequireFeatureFlag
from core_platform.configuration.feature_flags import FeatureFlagName

@router.post("/export")
async def export_data(
    _: bool = Depends(RequireFeatureFlag(FeatureFlagName.ENABLE_DATA_EXPORT))
):
    """Returns 403 if data export is disabled"""
    return await export()
```

### Pattern 4: FastAPI Dependency (Check Flag)

**Use when:** You want to conditionally enable features within an endpoint.

```python
from fastapi import Depends
from api_gateway.dependencies.feature_flags import get_feature_flag_service
from core_platform.services.feature_flag_service import FeatureFlagService
from core_platform.configuration.feature_flags import FeatureFlagName

@router.get("/items")
async def get_items(
    service: FeatureFlagService = Depends(get_feature_flag_service)
):
    items = await get_basic_items()
    
    if await service.is_enabled(FeatureFlagName.ENABLE_ADVANCED_ANALYTICS):
        items = await enrich_with_analytics(items)
    
    return items
```

---

## Adding New Feature Flags

### Step 1: Add to Enum

Edit `core_platform/configuration/feature_flags.py`:

```python
class FeatureFlagName(str, Enum):
    """Defines all available feature flags in the application."""
    
    # ... existing flags ...
    
    # Add your new flag
    ENABLE_MY_NEW_FEATURE = "enable_my_new_feature"
```

### Step 2: Set Default Value

In the same file, in `FeatureFlagConfig._load_from_environment()`:

```python
def _load_from_environment(self):
    """Load feature flag states from environment variables."""
    for flag_name_enum in FeatureFlagName:
        env_var_name = f"FEATURE_FLAG_{flag_name_enum.value.upper()}"
        
        # Default to True for most features, False for sensitive/new ones
        default_value = True
        if flag_name_enum in [
            FeatureFlagName.ENABLE_TWO_FACTOR_AUTH,
            FeatureFlagName.ENABLE_MY_NEW_FEATURE,  # Add here if default should be False
        ]:
            default_value = False
        
        # ... rest of the method
```

### Step 3: (Optional) Set Environment Variable

Add to `.env`:

```bash
FEATURE_FLAG_ENABLE_MY_NEW_FEATURE=true
```

### Step 4: Update Frontend UI (Optional)

If you want the flag to appear in the admin UI with a proper description, update:

`apps/admin/app/[slug]/admin/feature-flags/views/FeatureFlagsManagementView.tsx`

```typescript
const FLAG_DESCRIPTIONS: Record<string, FlagMetadata> = {
  // ... existing flags ...
  
  enable_my_new_feature: {
    category: 'advanced',
    description: 'Enables the new feature XYZ',
  },
}
```

### Step 5: Use the Flag

```python
from core_platform.configuration.feature_flags import FeatureFlagName, is_feature_enabled

if is_feature_enabled(FeatureFlagName.ENABLE_MY_NEW_FEATURE):
    # New feature code
    pass
```

---

## Admin UI

### Accessing the Admin UI

1. Navigate to: `http://localhost:3000/{account-slug}/admin/feature-flags`
2. Login with admin credentials
3. You'll see all feature flags organized by category

### Managing Flags

**Enable/Disable a Flag:**
1. Click the toggle switch on any flag card
2. Confirm the change in the dialog
3. Optionally add a reason for the change
4. Changes take effect immediately (cached for up to 5 minutes)

**View Change History:**
- Scroll down to see the "Change History" section
- Shows who changed what and when
- Includes reasons for changes if provided

**Clear Cache:**
- Click the "Clear Cache" button to immediately invalidate all cached flags
- Useful after making changes that need to take effect right away

### Flag Categories

| Category | Examples |
|----------|----------|
| **Notifications** | Email, Slack, SMS |
| **AI Features** | RAG Query, AI Autofill, Insights |
| **IQ Modules** | Knowledge IQ, Capex IQ, Field IQ |
| **Workflow Features** | Multi-level Approvals, Auto-approvals |
| **Security & Compliance** | 2FA, SSO, Audit Logging |
| **Platform Capabilities** | API Access, Data Export, Analytics |

---

## API Endpoints

### Public Endpoints (No Auth Required)

#### Get All Feature Flags

```bash
GET /api/v1/core/feature-flags
```

**Response:**
```json
{
  "enable_email_notifications": false,
  "enable_slack_notifications": true,
  "enable_rag_query": true,
  ...
}
```

#### Get Flag Configuration with Metadata

```bash
GET /api/v1/core/feature-flags/config
```

**Response:**
```json
{
  "flags": {
    "enable_email_notifications": false,
    ...
  },
  "metadata": {
    "source": "environment_variables",
    "prefix": "FEATURE_FLAG_"
  },
  "categories": {
    "notifications": [...],
    "ai_features": [...]
  }
}
```

#### Check Specific Flag

```bash
GET /api/v1/core/feature-flags/check/enable_email_notifications
```

**Response:**
```json
{
  "flag_name": "enable_email_notifications",
  "enabled": false
}
```

### Admin Endpoints (Auth Required)

#### Set/Update Feature Flag

```bash
POST /api/v1/admin/feature-flags
Content-Type: application/json
Authorization: Bearer <token>

{
  "flag_name": "enable_email_notifications",
  "enabled": false,
  "description": "Email notification system",
  "reason": "Disabling for maintenance"
}
```

**Scopes:**
- **Global:** No `workspace_id` or `account_id`
- **Account-level:** Set `account_id` only
- **Workspace-level:** Set both `workspace_id` and `account_id`

#### Get Database Flags

```bash
GET /api/v1/admin/feature-flags?include_global=true
Authorization: Bearer <token>
```

#### Delete Flag Override

```bash
DELETE /api/v1/admin/feature-flags/enable_email_notifications?reason=Reverting
Authorization: Bearer <token>
```

#### Clear Cache

```bash
POST /api/v1/admin/feature-flags/cache/invalidate
Authorization: Bearer <token>
```

---

## Configuration

### Environment Variables

All feature flags can be controlled via environment variables:

```bash
# Pattern: FEATURE_FLAG_{FLAG_NAME_UPPERCASE}
FEATURE_FLAG_ENABLE_EMAIL_NOTIFICATIONS=true
FEATURE_FLAG_ENABLE_RAG_QUERY=true
FEATURE_FLAG_ENABLE_TWO_FACTOR_AUTH=false
```

### Redis Caching

- **Cache Key Format:** `feature_flag:{flag_name}:{workspace_id}:{account_id}`
- **TTL:** 5 minutes (300 seconds)
- **Configuration:** Set `REDIS_URL` in `.env` (defaults to `redis://localhost:6379/0`)

### Database Schema

**Table: `feature_flags`**

```sql
CREATE TABLE feature_flags (
    id UUID PRIMARY KEY,
    flag_name VARCHAR(100) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    description VARCHAR(500),
    workspace_id UUID REFERENCES workspaces(id),
    account_id UUID REFERENCES accounts(id),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE,
    created_by UUID REFERENCES users(id),
    updated_by UUID REFERENCES users(id)
);
```

---

## Troubleshooting

### Issue: Flag changes not taking effect

**Symptoms:** Toggling a flag in the UI doesn't change behavior

**Solutions:**
1. **Check Redis cache:** Wait 5 minutes or click "Clear Cache" in admin UI
2. **Verify database session:** Ensure `FeatureFlagService` has a database session
3. **Check logs:** Look for `[CACHE HIT]`, `[DB RESULT]`, or `[ENV FALLBACK]` in logs
4. **Restart server:** Sometimes the server needs a restart to pick up changes

```bash
# Clear Redis cache manually
redis-cli FLUSHDB

# Check what's in the database
psql -d synteraiq_engine -c "SELECT flag_name, enabled FROM feature_flags;"
```

### Issue: Feature flag not found error

**Symptoms:** `ValueError: Unknown feature flag`

**Solutions:**
1. Ensure the flag is added to `FeatureFlagName` enum
2. Check spelling and case (use snake_case: `enable_my_feature`)
3. Restart the server after adding new flags

### Issue: 403 Forbidden when accessing admin endpoints

**Symptoms:** Cannot manage flags via API

**Solutions:**
1. Ensure you're authenticated
2. Check if you have admin permissions
3. Verify the JWT token is valid

### Issue: Database not being checked

**Symptoms:** Logs show `[ENV FALLBACK]` for everything

**Solutions:**
1. Check that `get_feature_flag_service()` dependency injects a database session
2. Verify database connection in `.env`: `DATABASE_URL`
3. Ensure migrations are up to date: `alembic upgrade head`

### Debug Commands

```bash
# Check API response
curl -s http://localhost:8000/api/v1/core/feature-flags | python3 -m json.tool

# Check database
psql -d synteraiq_engine -c "SELECT * FROM feature_flags;"

# Check Redis cache
redis-cli KEYS "feature_flag:*"

# Tail logs with feature flag info
tail -f /tmp/api_gateway.log | grep -E "(CACHE|DB|ENV)"
```

---

## Best Practices

### ✅ DO

- **Use descriptive flag names** that clearly indicate what they control
- **Set reasonable defaults** in the code (True for stable features, False for new/experimental)
- **Document flags** with clear descriptions in the admin UI
- **Provide reasons** when changing flags via admin UI (for audit trail)
- **Test both states** of the flag (enabled and disabled)
- **Clean up old flags** when features are fully rolled out or removed

### ❌ DON'T

- **Don't use feature flags for secrets** (use environment variables or secrets management)
- **Don't create too many flags** (causes flag fatigue and confusion)
- **Don't forget to check permissions** when accessing admin endpoints
- **Don't rely on instant updates** (remember the 5-minute cache)
- **Don't hardcode flag names** (use the `FeatureFlagName` enum)

---

## Examples

### Example 1: Gradual Rollout

```python
# Enable for specific workspace only
async def process_request(session, workspace_id):
    service = FeatureFlagService(session=session)
    
    # Check workspace-specific override
    if await service.is_enabled(
        FeatureFlagName.ENABLE_AI_INSIGHTS,
        workspace_id=workspace_id
    ):
        return await ai_powered_insights()
    else:
        return await basic_insights()
```

**Admin Action:**
1. Set global flag to `False`
2. Create workspace-level override for test workspace: `True`
3. Test with pilot users
4. Gradually enable for more workspaces
5. Finally, set global flag to `True` and remove workspace overrides

### Example 2: Emergency Kill Switch

```python
from core_platform.configuration.feature_flags import FeatureFlagName, is_feature_enabled

async def expensive_operation():
    # Quick check without database (faster)
    if not is_feature_enabled(FeatureFlagName.ENABLE_ADVANCED_ANALYTICS):
        return {"error": "Feature temporarily disabled"}
    
    # Proceed with expensive operation
    return await perform_analytics()
```

**Emergency Action:**
1. Set environment variable: `FEATURE_FLAG_ENABLE_ADVANCED_ANALYTICS=false`
2. Restart service or wait for cache to expire
3. Feature is immediately disabled for all users

### Example 3: A/B Testing

```python
async def get_recommendations(session, account_id):
    service = FeatureFlagService(session=session)
    
    # Check account-level flag for A/B testing
    use_ml_model = await service.is_enabled(
        FeatureFlagName.ENABLE_AI_RECOMMENDATIONS,
        account_id=account_id
    )
    
    if use_ml_model:
        return await ml_recommendations()  # Group A
    else:
        return await rule_based_recommendations()  # Group B
```

**Setup:**
1. Set global flag to `False` (control group)
2. Enable for 50% of accounts via database overrides
3. Compare metrics between groups
4. Roll out to 100% if successful

---

## Performance Considerations

- **Cache hit rate:** ~95% (5-minute TTL means most requests hit Redis)
- **Database queries:** Only on cache miss (~5% of requests)
- **Environment variable lookups:** Only on database miss (very rare)
- **Overhead:** < 1ms for cache hits, < 10ms for database lookups

---

## Security Notes

- Admin endpoints require authentication
- Flag changes are logged with user ID and reason
- Audit logs are immutable
- Database overrides require appropriate permissions
- Environment variables are only readable by the application

---

## Migration Guide

If you have existing feature toggles in code:

### Before:
```python
if settings.ENABLE_EMAIL_NOTIFICATIONS:
    send_email()
```

### After:
```python
from core_platform.configuration.feature_flags import FeatureFlagName, is_feature_enabled

if is_feature_enabled(FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS):
    send_email()
```

---

## Support

For questions or issues:
1. Check this guide and troubleshooting section
2. Review the logs: `/tmp/api_gateway.log`
3. Contact the platform team

---

**Last Updated:** October 14, 2025
**Version:** 1.0.0

