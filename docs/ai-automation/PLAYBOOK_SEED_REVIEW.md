# Playbook Seed Review & Improvements

**Date:** October 27, 2025
**Current Implementation:** ✅ Working, needs enhancements

---

## 📊 Current Implementation Analysis

### Endpoint
**File:** `api_gateway/routers/core/playbook.py`

**Endpoint:** `POST /core/playbooks/seed`

**Current Code:**
```python
@router.post("/seed", response_model=PlaybookSeedResponse)
async def seed_native_playbooks(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Seed native playbooks for the account (idempotent)
    Safe to call multiple times.
    Permissions: admin.playbook.seed (system admin only)
    """
```

### Service Layer
**File:** `core_platform/services/playbook_service.py`

**Method:** `seed_native_playbooks(account_id, user_id)`

**Native Playbook Definitions:**
```python
def _get_native_playbook_definitions(self):
    return [
        {
            "code": "capex",
            "name": "CapExIQ",
            "domain": "finance",
            "version": "1.0.0",
            "description": "AI CapEx Assistant...",
            "manifest": self._get_capex_manifest()
        }
    ]
```

---

## ✅ What's Good

### 1. **Idempotent Design**
- ✅ Safe to call multiple times
- ✅ Creates if missing, updates if version changed, skips if up-to-date
- ✅ Returns summary (created/updated/skipped counts)

### 2. **Proper Structure**
- ✅ Service layer handles business logic
- ✅ Repository layer handles data access
- ✅ Mapper transforms to API contracts
- ✅ Audit logging in place

### 3. **Versioning Support**
- ✅ Tracks version for each playbook
- ✅ Updates when version bumps
- ✅ Skips if already up-to-date

### 4. **RBAC Protected**
- ✅ Requires `admin.playbook.seed` permission
- ✅ System admin only
- ✅ Account-scoped (can't seed for other accounts)

---

## 🔧 Improvements Needed

### 1. **Hardcoded Code Mismatch** ⚠️

**Issue:**
```python
"code": "capex"  # Service uses "capex"
```

But our URLs and navigation use:
```
/finance/capex → "capex-iq" or "capex"?
```

**Impact:**
- Frontend might lookup by "capex-iq"
- Backend seeds "capex"
- Mismatch causes 404

**Recommendation:**
```python
"code": "capex-iq",  # Match URL structure
"slug": "capex",     # Add slug for routing
```

---

### 2. **Manifest is Too Simple** ⚠️

**Current Manifest:**
```json
{
  "forms": [...],        // Basic form config
  "workflows": [...],    // Single workflow
  "agents": [...]        // Single agent
}
```

**Missing Critical Fields:**
- ❌ No reference to workflow definitions in DB
- ❌ No approval matrix configuration
- ❌ No business role definitions
- ❌ No navigation/routing config
- ❌ No UI customization

**Recommendation:**
```json
{
  "navigation": {
    "route_base": "finance/capex",
    "icon": "briefcase",
    "tabs": [
      {"id": "proposals", "label": "Proposals", "route": "proposals"},
      {"id": "aop", "label": "AOP Upload", "route": "aop"},
      ...
    ]
  },
  "workflows": {
    "standard_approval": {
      "workflow_definition_code": "capex_standard_approval",
      "version": "1.0.0"
    },
    "internal_crossutil": {
      "workflow_definition_code": "capex_internal_crossutil",
      "version": "1.0.0"
    }
  },
  "business_roles": [
    {"code": "HOD", "name": "Head of Department", "scope": "department"},
    {"code": "GM", "name": "General Manager", "scope": "department"},
    {"code": "SPG", "name": "Strategic Planning Group", "scope": "account"}
  ],
  "approval_matrix": {
    "default_chain": "standard_3_tier"
  },
  "entities": [
    "capex_proposal",
    "aop_project",
    "cross_utilization_request"
  ]
}
```

---

### 3. **No Auto-Seed on Account Creation** ⚠️

**Issue:**
- Admin must manually call `/seed` endpoint
- Risk of forgetting to seed
- Orphan entities if playbooks not seeded

**Recommendation:**
Auto-seed native playbooks when account is created:

```python
# In AccountService.create_account_complete()
async def create_account_complete(...):
    # ... create account, workspace, user ...

    # Auto-seed native playbooks
    playbook_service = PlaybookService(session)
    await playbook_service.seed_native_playbooks(
        account_id=account.id,
        user_id=user.id
    )
```

---

### 4. **Missing Playbook Types** ⚠️

**Current:**
- Only seeds "CapExIQ"
- Hardcoded in service

**Missing:**
- HiringIQ
- ProcurementIQ
- FieldIQ
- KnowledgeIQ

**Recommendation:**
Add all native playbooks:

```python
def _get_native_playbook_definitions(self):
    return [
        {
            "code": "capex-iq",
            "name": "CapEx Intelligence",
            "domain": "finance",
            "version": "1.0.0",
            "description": "Capital expenditure proposal management",
            "manifest": self._get_capex_manifest()
        },
        {
            "code": "hiring-iq",
            "name": "Hiring Intelligence",
            "domain": "hr",
            "version": "1.0.0",
            "description": "Recruitment and hiring workflow automation",
            "manifest": self._get_hiring_manifest()
        },
        # Add more as needed
    ]
```

---

### 5. **No Workflow Definition Linking** ⚠️

**Issue:**
- Playbook manifest doesn't reference actual workflow_definitions
- Manual linking required
- Prone to errors

**Recommendation:**
Link playbooks to workflow definitions:

```python
# In manifest
"workflows": [
    {
        "code": "capex_standard_approval",
        "version": "1.0.0",
        "is_default": true,
        "triggers": ["proposal.submitted"]
    },
    {
        "code": "capex_internal_crossutil",
        "version": "1.0.0",
        "triggers": ["proposal.submitted:insufficient_budget:internal"]
    }
]

# In service, link to actual definitions
for workflow_config in manifest["workflows"]:
    workflow_def = await workflow_repo.get_by_code(
        code=workflow_config["code"],
        version=workflow_config["version"]
    )
    # Associate with playbook
```

---

### 6. **No Validation** ⚠️

**Issue:**
- Manifest structure not validated
- Could have malformed JSON
- No schema enforcement

**Recommendation:**
Add Pydantic schema for manifest:

```python
from pydantic import BaseModel, Field

class PlaybookManifest(BaseModel):
    navigation: Dict[str, Any]
    workflows: List[Dict[str, Any]]
    business_roles: List[Dict[str, Any]]
    approval_matrix: Dict[str, Any]
    entities: List[str]

    class Config:
        extra = "allow"  # Allow custom fields

# In seed function
for pb_data in native_playbooks:
    # Validate manifest
    manifest = PlaybookManifest(**pb_data["manifest"])
```

---

## 🎯 Proposed Improvements (Priority Order)

### Priority 1: Critical (Do Now)

#### 1.1 Fix Code Mismatch
```python
"code": "capex-iq",  # Match navigation structure
```

#### 1.2 Auto-Seed on Account Creation
```python
# In AccountService
await playbook_service.seed_native_playbooks(account_id, user_id)
```

#### 1.3 Enhanced Manifest
Include routing, workflow references, business roles

---

### Priority 2: Important (Do This Week)

#### 2.1 Add All Native Playbooks
- HiringIQ
- ProcurementIQ
- FieldIQ

#### 2.2 Link Workflow Definitions
- Reference workflow_definitions table
- Auto-create associations

#### 2.3 Manifest Validation
- Pydantic schema
- Validate on seed

---

### Priority 3: Nice to Have (Future)

#### 3.1 Playbook Templates
- Export playbooks as templates
- Import from marketplace
- Share across accounts

#### 3.2 Version Migration
- Auto-migrate entities when playbook upgrades
- Rollback support
- Changelog

#### 3.3 Playbook Analytics
- Usage metrics
- Performance tracking
- Adoption rate

---

## 📋 Immediate Action Items

### For Today's Testing:

**Option A: Quick Fix (5 minutes)**
1. Change code from "capex" → "capex-iq"
2. Add route_base to manifest
3. Test seeding

**Option B: Keep Current (Test Now)**
1. Use code "capex" as-is
2. Frontend looks up by code
3. Fix mismatch later

**Option C: Auto-Seed (10 minutes)**
1. Integrate into account creation
2. Every new account gets playbooks
3. No manual seeding needed

---

## 🎯 Recommendation

**For immediate testing, I recommend Option A:**

1. **Update code to "capex-iq"** (consistency)
2. **Add enhanced manifest** (navigation, workflows)
3. **Keep manual seed for now** (controlled testing)
4. **Auto-seed in next sprint** (production ready)

This gives you:
- ✅ Consistency with navigation
- ✅ Better manifest structure
- ✅ Controlled testing
- ✅ Easy to enhance later

---

## 🔧 Proposed Code Changes

### Change 1: Fix Code
```python
{
    "code": "capex-iq",  # Changed from "capex"
    "name": "CapEx Intelligence",
    "domain": "finance",
    "version": "1.0.0",
    "description": "...",
    "manifest": {...}
}
```

### Change 2: Enhanced Manifest
```python
def _get_capex_manifest(self) -> Dict[str, Any]:
    return {
        "navigation": {
            "route_base": "finance/capex",
            "icon": "briefcase",
            "slug": "capex"
        },
        "workflows": [
            "capex_standard_approval",
            "capex_internal_crossutil",
            "capex_external_crossutil"
        ],
        "business_roles": [
            {"code": "HOD", "name": "Head of Department"},
            {"code": "GM", "name": "General Manager"},
            {"code": "SPG", "name": "Strategic Planning Group"}
        ],
        "entities": [
            "capex_proposal",
            "aop_project",
            "cross_utilization_request"
        ]
    }
```

---

**Shall I implement Option A (Quick Fix) now?** 🚀

