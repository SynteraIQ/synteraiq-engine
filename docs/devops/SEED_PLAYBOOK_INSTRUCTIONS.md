# How to Seed Playbooks - Step by Step

**Date:** January 2025
**Status:** Ready to Execute ✅

---

## 🎯 Objective

Seed native playbooks (CapEx Intelligence, Knowledge Assistant) for your account.

---

## 🔄 Automatic Seeding for OAuth Users

**OAuth Signups (Microsoft/Google):**
- ✅ Playbooks are automatically seeded on account creation
- ✅ Playbooks are verified/seeded on every signin (idempotent - safe)
- ✅ No manual intervention required

**Regular Signups (email/password):**
- ❌ Playbooks are NOT automatically seeded
- ✅ Manual seeding required (see methods below)

**Note:** Seeding is idempotent - calling it multiple times won't create duplicates. It will create missing playbooks or update existing ones if the version changes.

---

## 📋 Prerequisites

1. ✅ Backend running on `http://localhost:8000`
2. ✅ Frontend running on `http://localhost:3000`
3. ✅ Logged in as admin user
4. ✅ Have `admin.playbook.seed` permission

---

## 🚀 Method 1: Via API (Recommended for Testing)

### Step 1: Get Your Auth Token

Open browser console on `http://localhost:3000` and run:
```javascript
localStorage.getItem('auth_token')
```

Copy the token value.

### Step 2: Call Seed Endpoint

**Using curl:**
```bash
curl -X POST http://localhost:8000/api/v1/core/playbooks/seed \
  -H "Authorization: Bearer YOUR_TOKEN_HERE" \
  -H "Content-Type: application/json"
```

**Using httpie (if installed):**
```bash
http POST http://localhost:8000/api/v1/core/playbooks/seed \
  Authorization:"Bearer YOUR_TOKEN_HERE"
```

**Using Postman/Insomnia:**
```
POST http://localhost:8000/api/v1/core/playbooks/seed
Headers:
  Authorization: Bearer YOUR_TOKEN_HERE
Body: (none)
```

### Step 3: Verify Response

**Success Response:**
```json
{
  "success": true,
  "data": {
    "created": [
      {
        "code": "capex-iq",
        "version": "1.0.0"
      }
    ],
    "updated": [],
    "skipped": [],
    "summary": {
      "created_count": 1,
      "updated_count": 0,
      "skipped_count": 0
    }
  },
  "message": "Seeding completed: 1 created, 0 updated, 0 skipped"
}
```

### Step 4: Get Playbook UUID

**Call list endpoint:**
```bash
curl http://localhost:8000/api/v1/core/playbooks \
  -H "Authorization: Bearer YOUR_TOKEN_HERE"
```

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",  ← COPY THIS UUID
      "code": "capex-iq",
      "name": "CapEx Intelligence",
      "version": "1.0.0",
      "status": "active",
      "domain": "finance",
      "is_custom": false
    }
  ]
}
```

**Copy the UUID** - you'll need it for AOP upload!

---

## 🚀 Method 2: Via Admin UI (If Available)

### Step 1: Navigate to Playbooks Admin
```
http://localhost:3000/beezops/playbooks
```
(Exact URL depends on your admin UI structure)

### Step 2: Click "Seed Native Playbooks" Button
(If available in admin UI)

### Step 3: Verify Creation
- Should see "CapEx Intelligence" in list
- Status: Active
- Version: 1.0.0

---

## 🚀 Method 3: Direct Database (Fallback)

If API is not working, you can insert directly:

```sql
INSERT INTO playbooks (
    id,
    account_id,
    workspace_id,
    department_id,
    code,
    name,
    version,
    domain,
    description,
    is_custom,
    status,
    manifest,
    created_by,
    updated_by,
    created_at,
    updated_at
) VALUES (
    gen_random_uuid(),                    -- Auto-generate UUID
    '<YOUR_ACCOUNT_ID>',                  -- Replace with your account UUID
    NULL,                                 -- Account-level (no workspace)
    NULL,                                 -- Not department-specific
    'capex-iq',                           -- Code
    'CapEx Intelligence',                 -- Name
    '1.0.0',                              -- Version
    'finance',                            -- Domain
    'AI-powered capital expenditure proposal management',  -- Description
    false,                                -- is_custom (native)
    'active',                             -- Status
    '{}'::jsonb,                          -- Empty manifest (or full JSON)
    '<YOUR_USER_ID>',                     -- Created by
    '<YOUR_USER_ID>',                     -- Updated by
    NOW(),                                -- Created at
    NOW()                                 -- Updated at
)
RETURNING id;  -- Get the UUID
```

---

## ✅ Verification Steps

### 1. Check Database
```sql
SELECT id, code, name, version, status, account_id, is_custom
FROM playbooks
WHERE code = 'capex-iq';
```

**Expected:**
- ✅ 1 row returned
- ✅ code = 'capex-iq'
- ✅ status = 'active'
- ✅ is_custom = false
- ✅ account_id matches your account

### 2. Check Frontend
1. Refresh `http://localhost:3000/beezops`
2. Left nav should now show "AI PLAYBOOKS" section
3. Should see "CapEx" (or "CapExIQ") in the list

### 3. Check Manifest
```sql
SELECT manifest FROM playbooks WHERE code = 'capex-iq';
```

**Should contain:**
- ✅ navigation config
- ✅ workflows list
- ✅ business_roles list
- ✅ entities list
- ✅ approval_matrix config

---

## 🧪 Test AOP Upload (After Seeding)

### Step 1: Navigate with Playbook Context
```
http://localhost:3000/beezops/finance/capex/aop?playbook_id=<UUID_FROM_SEED>
```

### Step 2: Upload AOP File
1. Select Excel/CSV file
2. Enter fiscal year
3. Click "Upload"

### Step 3: Verify Success
✅ Upload succeeds
✅ Projects created with playbook_id set
✅ No "playbook_id is required" error

---

## 🐛 Troubleshooting

### Error: "admin.playbook.seed permission denied"

**Cause:** User doesn't have admin permission

**Fix:**
```sql
-- Check user's roles
SELECT r.code, r.name
FROM user_roles ur
JOIN roles r ON ur.role_id = r.id
WHERE ur.user_id = '<YOUR_USER_ID>';

-- If not admin, assign system.admin role
INSERT INTO user_roles (user_id, role_id)
SELECT '<YOUR_USER_ID>', id
FROM roles
WHERE code = 'system.admin';
```

### Error: "Playbook already exists"

**Cause:** Already seeded

**Fix:**
- This is OK! Seeding is idempotent
- Check version - if same, it will skip
- If different, it will update

### Error: "Failed to create playbook"

**Cause:** Database constraint violation

**Fix:**
1. Check playbooks table exists:
   ```sql
   SELECT * FROM playbooks LIMIT 1;
   ```
2. Check foreign keys are valid (account_id)
3. Check unique constraint on code

---

## 📊 What Gets Created

When you seed, the following playbook is created:

```
CODE: capex-iq
NAME: CapEx Intelligence
VERSION: 1.0.0
DOMAIN: finance
STATUS: active
IS_CUSTOM: false

MANIFEST INCLUDES:
- 12 navigation tabs
- 3 workflow definitions
- 7 business roles
- 8 entities
- 5 approval thresholds
- 4 AI agent configs
- 5 feature flags
```

**Total Configuration:** ~160 lines of JSONB!

---

## 🎉 Success Criteria

**Seeding is successful when:**
1. ✅ API returns 200 with "created: 1"
2. ✅ Database has playbook with code 'capex-iq'
3. ✅ Frontend shows "AI PLAYBOOKS" in left nav
4. ✅ Can click "CapEx" to navigate
5. ✅ AOP upload works with playbook_id
6. ✅ Proposals can be created

---

**Ready to seed! Use Method 1 (API) for best results.** 🚀

Copy the UUID after seeding - you'll need it for testing!

