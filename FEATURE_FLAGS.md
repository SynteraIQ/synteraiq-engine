# Feature Flags System

## 📚 Documentation

### For Developers
- **[Developer Guide](FEATURE_FLAGS_DEVELOPER_GUIDE.md)** - Complete guide with examples, architecture, and best practices
- **[Quick Reference](FEATURE_FLAGS_QUICK_REFERENCE.md)** - Cheat sheet for quick lookups

### For Testing
- **[Test Script](test_feature_flags.sh)** - Automated end-to-end testing

## 🚀 Quick Start

### Check a Feature Flag
```python
from core_platform.configuration.feature_flags import FeatureFlagName
from core_platform.services.feature_flag_service import check_feature_flag

# With database override support
if await check_feature_flag(
    FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS,
    session=session
):
    await send_email()
```

### Manage Flags via Admin UI
Navigate to: `http://localhost:3000/{account-slug}/admin/feature-flags`

## 🎯 Key Features

- ✅ **Environment Variables** - Default values via `FEATURE_FLAG_*` env vars
- ✅ **Database Overrides** - Runtime control at global/account/workspace level
- ✅ **Redis Caching** - 5-minute TTL for performance
- ✅ **Admin UI** - Beautiful interface for non-technical users
- ✅ **No Restart Required** - Changes take effect immediately
- ✅ **Audit Logging** - Complete change history

## 📊 System Status

| Component | Status |
|-----------|--------|
| Backend Infrastructure | ✅ Complete |
| Database Persistence | ✅ Complete |
| Redis Caching | ✅ Complete |
| Admin API | ✅ Complete |
| Admin UI | ✅ Complete |
| Documentation | ✅ Complete |

## 🎓 How It Works

```
Priority Order (highest to lowest):
1. Workspace-level (Database)
2. Account-level (Database)
3. Global (Database)
4. Environment Variable
```

When you toggle a flag in the Admin UI:
1. Database is updated immediately
2. Redis cache is invalidated
3. Next request checks database
4. New value takes effect (no restart needed)

## 📝 Available Flags (20 total)

Currently implemented in code:
- `ENABLE_EMAIL_NOTIFICATIONS` ✅ (OTP & email service)

Ready to use (add checks as needed):
- `ENABLE_SLACK_NOTIFICATIONS`
- `ENABLE_SMS_NOTIFICATIONS`
- `ENABLE_RAG_QUERY`
- `ENABLE_AI_AUTOFILL`
- `ENABLE_AI_INSIGHTS`
- `ENABLE_VECTOR_SEARCH`
- `ENABLE_KNOWLEDGE_IQ`
- `ENABLE_CAPEX_IQ`
- `ENABLE_FIELD_IQ`
- `ENABLE_MULTI_LEVEL_APPROVALS`
- `ENABLE_AUTO_APPROVALS`
- `ENABLE_WORKFLOW_TEMPLATES`
- `ENABLE_TWO_FACTOR_AUTH`
- `ENABLE_SSO_INTEGRATION`
- `ENABLE_AUDIT_LOGGING`
- `ENABLE_API_ACCESS`
- `ENABLE_DATA_EXPORT`
- `ENABLE_CUSTOM_WORKFLOWS`
- `ENABLE_ADVANCED_ANALYTICS`

---

**See the [Developer Guide](FEATURE_FLAGS_DEVELOPER_GUIDE.md) for detailed documentation.**

