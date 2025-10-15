# Feature Flags - Quick Reference Card

## 🚀 Quick Start

### Check a Flag (Simple - Env Vars Only)
```python
from core_platform.configuration.feature_flags import FeatureFlagName, is_feature_enabled

if is_feature_enabled(FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS):
    await send_email()
```

### Check a Flag (With Database Support)
```python
from core_platform.services.feature_flag_service import check_feature_flag
from core_platform.configuration.feature_flags import FeatureFlagName

if await check_feature_flag(
    FeatureFlagName.ENABLE_RAG_QUERY,
    workspace_id=workspace_id,
    session=session
):
    await query_knowledge_base()
```

### FastAPI - Require Flag
```python
from fastapi import Depends
from api_gateway.dependencies.feature_flags import RequireFeatureFlag

@router.post("/export")
async def export_data(
    _: bool = Depends(RequireFeatureFlag(FeatureFlagName.ENABLE_DATA_EXPORT))
):
    return await export()  # Raises 403 if disabled
```

### FastAPI - Check Flag in Endpoint
```python
from fastapi import Depends
from api_gateway.dependencies.feature_flags import get_feature_flag_service

@router.get("/items")
async def get_items(
    service: FeatureFlagService = Depends(get_feature_flag_service)
):
    if await service.is_enabled(FeatureFlagName.ENABLE_ADVANCED_ANALYTICS):
        return await enhanced_items()
    return await basic_items()
```

---

## 📝 Adding a New Flag

### 1. Add to Enum
`core_platform/configuration/feature_flags.py`
```python
class FeatureFlagName(str, Enum):
    ENABLE_MY_FEATURE = "enable_my_feature"
```

### 2. (Optional) Set Default in Code
```python
# In _load_from_environment() method
if flag_name_enum in [
    FeatureFlagName.ENABLE_MY_FEATURE,  # Add here for default=False
]:
    default_value = False
```

### 3. (Optional) Set Environment Variable
`.env`
```bash
FEATURE_FLAG_ENABLE_MY_FEATURE=true
```

---

## 🌐 API Endpoints

### Public (No Auth)
```bash
# Get all flags
GET /api/v1/core/feature-flags

# Get config with metadata
GET /api/v1/core/feature-flags/config

# Check specific flag
GET /api/v1/core/feature-flags/check/{flag_name}
```

### Admin (Auth Required)
```bash
# Set/update flag
POST /api/v1/admin/feature-flags
Body: {"flag_name": "enable_email_notifications", "enabled": false}

# Get database flags
GET /api/v1/admin/feature-flags

# Delete override
DELETE /api/v1/admin/feature-flags/{flag_name}

# Clear cache
POST /api/v1/admin/feature-flags/cache/invalidate
```

---

## 🎯 Admin UI

**URL:** `http://localhost:3000/{account-slug}/admin/feature-flags`

**Actions:**
- Toggle switches to enable/disable
- Click "Clear Cache" to force refresh
- View "Change History" for audit trail

---

## 🔧 Troubleshooting

### Changes not taking effect?
```bash
# 1. Clear Redis cache
redis-cli FLUSHDB

# 2. Restart API gateway
ps aux | grep run_api_gateway | awk '{print $2}' | xargs kill
cd /path/to/synteraiq-engine && source venv/bin/activate && python run_api_gateway.py &

# 3. Check database
psql -d synteraiq_engine -c "SELECT flag_name, enabled FROM feature_flags;"

# 4. Check API
curl -s http://localhost:8000/api/v1/core/feature-flags | jq
```

### Check what's happening
```bash
# View logs with feature flag info
tail -f /tmp/api_gateway.log | grep -E "(CACHE|DB|ENV|enable_)"

# Check Redis keys
redis-cli KEYS "feature_flag:*"
```

---

## 📊 Flag Hierarchy

```
Priority (highest to lowest):
1. Workspace-level (Database)
2. Account-level (Database)
3. Global (Database)
4. Environment Variable
```

---

## ⚙️ Configuration

### Environment Variables
```bash
# Pattern: FEATURE_FLAG_{NAME_UPPERCASE}
FEATURE_FLAG_ENABLE_EMAIL_NOTIFICATIONS=true
FEATURE_FLAG_ENABLE_RAG_QUERY=true
```

### Redis
- **URL:** `REDIS_URL` (default: `redis://localhost:6379/0`)
- **TTL:** 5 minutes
- **Key Format:** `feature_flag:{name}:{workspace_id}:{account_id}`

### Database
- **Table:** `feature_flags`
- **Migrations:** `alembic upgrade head`

---

## 📚 Available Flags

| Category | Flags |
|----------|-------|
| **Notifications** | `ENABLE_EMAIL_NOTIFICATIONS`, `ENABLE_SLACK_NOTIFICATIONS`, `ENABLE_SMS_NOTIFICATIONS` |
| **AI Features** | `ENABLE_RAG_QUERY`, `ENABLE_AI_AUTOFILL`, `ENABLE_AI_INSIGHTS`, `ENABLE_VECTOR_SEARCH` |
| **IQ Modules** | `ENABLE_KNOWLEDGE_IQ`, `ENABLE_CAPEX_IQ`, `ENABLE_FIELD_IQ` |
| **Workflows** | `ENABLE_MULTI_LEVEL_APPROVALS`, `ENABLE_AUTO_APPROVALS`, `ENABLE_WORKFLOW_TEMPLATES` |
| **Security** | `ENABLE_TWO_FACTOR_AUTH`, `ENABLE_SSO_INTEGRATION`, `ENABLE_AUDIT_LOGGING` |
| **Platform** | `ENABLE_API_ACCESS`, `ENABLE_DATA_EXPORT`, `ENABLE_CUSTOM_WORKFLOWS`, `ENABLE_ADVANCED_ANALYTICS` |

---

## 🔑 Key Files

| File | Purpose |
|------|---------|
| `core_platform/configuration/feature_flags.py` | Flag enum & config |
| `core_platform/services/feature_flag_service.py` | Service layer |
| `api_gateway/dependencies/feature_flags.py` | FastAPI dependencies |
| `api_gateway/routers/admin/feature_flags.py` | Admin API |
| `apps/admin/app/[slug]/admin/feature-flags/` | Admin UI |

---

## 💡 Pro Tips

- **Use the enum** - Don't hardcode flag names as strings
- **Add reasons** - When changing flags via UI (for audit trail)
- **Wait 5 minutes** - Or clear cache for immediate effect
- **Test both states** - Always test feature enabled AND disabled
- **Clean up** - Remove flags when features are fully rolled out

---

## 📞 Common Commands

```bash
# Check all flags via API
curl -s http://localhost:8000/api/v1/core/feature-flags | python3 -m json.tool

# Check specific flag
curl -s http://localhost:8000/api/v1/core/feature-flags/check/enable_email_notifications | jq

# View database flags
psql -d synteraiq_engine -c "SELECT flag_name, enabled, workspace_id, account_id FROM feature_flags;"

# Clear Redis cache
redis-cli FLUSHDB

# Check Redis keys
redis-cli KEYS "*"

# Watch logs
tail -f /tmp/api_gateway.log | grep "feature"
```

---

**See:** [FEATURE_FLAGS_DEVELOPER_GUIDE.md](FEATURE_FLAGS_DEVELOPER_GUIDE.md) for detailed documentation.

