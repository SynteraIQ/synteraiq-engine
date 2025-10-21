# Playbook Versioning & Updates

## 🎯 The Problem

```
User has UCR v1.0.0 (published, being used)
└── 50 active UCR requests

Developer wants to add a new field or change workflow
→ How do we update without breaking existing data?
```

---

## 📊 Solution: Versioning Strategy

### Database Schema

```sql
CREATE TABLE playbooks (
    id UUID PRIMARY KEY,
    account_id UUID,
    slug VARCHAR(100),
    name VARCHAR(255),

    -- Versioning
    version VARCHAR(20),  -- '1.0.0', '1.1.0', '2.0.0'
    is_latest BOOLEAN DEFAULT true,

    -- Lifecycle
    status VARCHAR(50),  -- 'draft', 'published', 'deprecated', 'archived'

    manifest JSONB,

    -- Relationships
    parent_version_id UUID REFERENCES playbooks(id),  -- Points to previous version

    created_at TIMESTAMP,
    published_at TIMESTAMP,
    deprecated_at TIMESTAMP
);

-- Unique: Only one latest version per account+slug
CREATE UNIQUE INDEX idx_playbooks_latest
ON playbooks(account_id, slug, is_latest)
WHERE is_latest = true AND status != 'archived';
```

---

## 🔄 Version Update Flow

### Scenario 1: Minor Update (Add Field)

**Current State:**
```
UCR v1.0.0 (published, is_latest=true)
└── ucr_requests table with 3 fields
```

**User wants to add "priority" field**

**Step 1: Create Draft of New Version**
```sql
-- Create v1.1.0 as draft (copy from v1.0.0)
INSERT INTO playbooks (
    id,
    slug,
    version,
    is_latest,  -- false (v1.0.0 is still latest)
    status,
    manifest,
    parent_version_id
)
SELECT
    gen_random_uuid(),
    slug,
    '1.1.0',  -- New version
    false,    -- Not latest yet
    'draft',  -- Draft first
    manifest,
    id        -- Parent is v1.0.0
FROM playbooks
WHERE slug = 'ucr' AND version = '1.0.0';
```

**Step 2: Modify Manifest (Add Field)**
```sql
UPDATE playbooks
SET manifest = jsonb_set(
    manifest,
    '{forms,0,fields}',
    manifest->'forms'->0->'fields' ||
    '[{"name": "priority", "type": "select", "options": ["high", "medium", "low"], "default": "medium"}]'::jsonb
)
WHERE slug = 'ucr' AND version = '1.1.0';
```

**Step 3: Publish v1.1.0**
```sql
BEGIN;

-- Add column to existing table (migration)
ALTER TABLE ucr_requests
ADD COLUMN priority VARCHAR(20) DEFAULT 'medium';

-- Mark v1.1.0 as published and latest
UPDATE playbooks
SET
    status = 'published',
    is_latest = true,
    published_at = now()
WHERE slug = 'ucr' AND version = '1.1.0';

-- Mark v1.0.0 as not latest (but keep published)
UPDATE playbooks
SET is_latest = false
WHERE slug = 'ucr' AND version = '1.0.0';

COMMIT;
```

**Result:**
```
✅ v1.0.0 (published, not latest) - Old data still works
✅ v1.1.0 (published, is_latest) - New data uses new field
✅ ucr_requests table has priority column with default
✅ Existing 50 requests now have priority = 'medium'
✅ New requests can set priority
```

---

### Scenario 2: Breaking Change (Remove Field)

**Current State:**
```
UCR v1.0.0
└── Has "estimated_load" field (but rarely used)
```

**User wants to remove "estimated_load"**

**Option A: Soft Deprecation (Recommended)**
```sql
-- Create v2.0.0
-- Remove from form, but keep column in DB
UPDATE playbooks
SET manifest = jsonb_set(
    manifest,
    '{forms,0,fields}',
    -- Filter out estimated_load field
    (SELECT jsonb_agg(field)
     FROM jsonb_array_elements(manifest->'forms'->0->'fields') field
     WHERE field->>'name' != 'estimated_load')
)
WHERE slug = 'ucr' AND version = '2.0.0';

-- Don't drop column! Just hide from form
-- ALTER TABLE ucr_requests DROP COLUMN estimated_load;  ❌ Don't do this!
```

**Benefits:**
- ✅ Old data intact
- ✅ Can rollback if needed
- ✅ Analytics queries still work

**Option B: Hard Migration (Risky)**
```sql
-- Only if absolutely necessary
ALTER TABLE ucr_requests DROP COLUMN estimated_load;
```

---

### Scenario 3: Major Refactor (Change Workflow)

**Current State:**
```
UCR v1.0.0
└── Workflow: Review → Approve → Install
```

**User wants: Review → Manager Approval → Director Approval → Install**

**Step 1: Create v2.0.0 Draft**
```sql
-- Copy v1.0.0 to v2.0.0
INSERT INTO playbooks (...)
SELECT ...
WHERE slug = 'ucr' AND version = '1.0.0';
```

**Step 2: Update Workflow in Manifest**
```json
{
  "workflows": [{
    "id": "ucr_approval_v2",
    "steps": [
      {"name": "Technical Review"},
      {"name": "Manager Approval"},  // NEW
      {"name": "Director Approval"},  // NEW
      {"name": "Schedule Installation"}
    ]
  }]
}
```

**Step 3: Publish v2.0.0**
```sql
-- Mark v2.0.0 as latest
UPDATE playbooks
SET status = 'published', is_latest = true
WHERE slug = 'ucr' AND version = '2.0.0';

-- Mark v1.0.0 as deprecated
UPDATE playbooks
SET status = 'deprecated'
WHERE slug = 'ucr' AND version = '1.0.0';
```

**Step 4: Handle In-Flight Workflows**
```python
# Existing requests in v1.0.0 workflow
old_requests = get_requests(workflow_version='v1.0.0')

# Option 1: Let them complete with old workflow
# (Recommended)

# Option 2: Migrate to new workflow
for request in old_requests:
    if request.current_step == 'Review':
        # Map to new workflow
        request.current_step = 'Technical Review'
        request.workflow_version = 'v2.0.0'
```

---

## 🎯 Querying by Version

### Always Use Latest Version (Default)

```sql
-- Get latest playbook
SELECT * FROM playbooks
WHERE slug = 'ucr'
  AND is_latest = true
  AND status = 'published';
```

### Get Specific Version

```sql
-- Get v1.0.0 specifically
SELECT * FROM playbooks
WHERE slug = 'ucr' AND version = '1.0.0';
```

### Get Version History

```sql
-- Get all versions of UCR playbook
SELECT version, status, is_latest, published_at
FROM playbooks
WHERE slug = 'ucr'
ORDER BY published_at DESC;

-- Result:
-- v2.0.0 | published   | true  | 2025-11-01
-- v1.1.0 | deprecated  | false | 2025-10-15
-- v1.0.0 | deprecated  | false | 2025-10-01
```

---

## 📋 Entity Tables Track Version

### Option 1: Implicit (Use is_latest)

```sql
-- Entities just reference playbook slug
CREATE TABLE ucr_requests (
    id UUID,
    playbook_slug VARCHAR(50),  -- 'ucr' (always uses latest)
    ...
);

-- When querying:
-- Get playbook definition (latest version)
playbook = get_playbook(slug='ucr', is_latest=true)
```

**Benefits:**
- ✅ Simple
- ✅ Always uses latest
- ⚠️ Can't track which version entity was created with

---

### Option 2: Explicit Version Tracking (Recommended)

```sql
-- Track which version was used
CREATE TABLE ucr_requests (
    id UUID,
    playbook_slug VARCHAR(50),
    playbook_version VARCHAR(20),  -- '1.0.0', '1.1.0', etc.
    created_with_manifest JSONB,   -- Optional: snapshot of manifest
    ...
);

-- When creating entity:
INSERT INTO ucr_requests (
    playbook_slug,
    playbook_version,
    created_with_manifest
)
SELECT
    'ucr',
    p.version,
    p.manifest
FROM playbooks p
WHERE p.slug = 'ucr' AND p.is_latest = true;
```

**Benefits:**
- ✅ Know which version created each entity
- ✅ Can query old vs new entities
- ✅ Audit trail

---

## 🎨 UI: Version Management

### Playbook Detail Page

```
┌─────────────────────────────────────────┐
│ UCR Playbook                            │
├─────────────────────────────────────────┤
│ Current Version: v2.0.0 ✅              │
│ Status: Published                       │
│                                         │
│ Version History:                        │
│ ┌─────────────────────────────────┐   │
│ │ v2.0.0 (Current)                │   │
│ │ Published: Nov 1, 2025          │   │
│ │ Changes: New approval steps     │   │
│ │ [View] [Rollback]               │   │
│ ├─────────────────────────────────┤   │
│ │ v1.1.0 (Deprecated)             │   │
│ │ Published: Oct 15, 2025         │   │
│ │ Changes: Added priority field   │   │
│ │ [View]                          │   │
│ ├─────────────────────────────────┤   │
│ │ v1.0.0 (Deprecated)             │   │
│ │ Published: Oct 1, 2025          │   │
│ │ Changes: Initial version        │   │
│ │ [View]                          │   │
│ └─────────────────────────────────┘   │
│                                         │
│ [Create New Version]                   │
└─────────────────────────────────────────┘
```

---

### Update Workflow

```
┌─────────────────────────────────────────┐
│ Update UCR Playbook                     │
├─────────────────────────────────────────┤
│ Current: v1.0.0                         │
│                                         │
│ New Version: [1.1.0 ▼]                 │
│ ○ 1.0.1 (Patch - bug fixes)           │
│ ● 1.1.0 (Minor - new features)        │
│ ○ 2.0.0 (Major - breaking changes)    │
│                                         │
│ Change Type:                            │
│ ☑ Add field to form                   │
│ ☐ Remove field (breaking)             │
│ ☐ Modify workflow                      │
│ ☐ Update AI agent                     │
│                                         │
│ Migration Plan:                         │
│ ✅ Add priority column (safe)          │
│ ✅ Set default value = 'medium'        │
│ ✅ Existing data preserved              │
│                                         │
│ [Create Draft] [Cancel]                │
└─────────────────────────────────────────┘
```

---

## 🔄 Rollback Strategy

### If v2.0.0 has issues, rollback to v1.1.0

```sql
BEGIN;

-- Mark v2.0.0 as archived
UPDATE playbooks
SET
    status = 'archived',
    is_latest = false
WHERE slug = 'ucr' AND version = '2.0.0';

-- Mark v1.1.0 as latest again
UPDATE playbooks
SET
    status = 'published',
    is_latest = true
WHERE slug = 'ucr' AND version = '1.1.0';

COMMIT;
```

**Result:** System uses v1.1.0 again immediately!

---

## ✅ Summary

### Versioning Strategy:
- ✅ Each version = separate playbook record
- ✅ Only one `is_latest = true` per slug
- ✅ Old versions kept (deprecated, not deleted)
- ✅ Entities track which version they used

### Update Process:
1. Create draft of new version
2. Modify manifest
3. Publish → Migrate DB schema if needed
4. Mark as latest
5. Old version stays (deprecated)

### Migration Types:
- **Additive** (safe): Add field, add workflow step
- **Modify** (careful): Change workflow, update AI
- **Breaking** (risky): Remove field, change schema

### Rollback:
- Just mark old version as `is_latest = true` again
- Instant rollback!

---

**Perfect versioning model!** 🎯

