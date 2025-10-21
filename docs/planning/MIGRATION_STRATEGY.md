# Migration Strategy: Account-Level Entities → Playbook Model

## 🎯 The Problem

**Current State**: Entities exist at account level (no playbook concept)
```sql
-- Current structure
proposals
├── id UUID
├── account_id UUID  ← Account level
├── workspace_id UUID (might be NULL)
├── title VARCHAR
└── ...

-- Similar for:
- approvals
- projects
- aop_projects
- documents
- workflows
etc.
```

**Target State**: Entities belong to playbook instances
```sql
-- New structure
proposals
├── id UUID
├── playbook_instance_id UUID  ← NEW! Which playbook instance?
├── workspace_id UUID (NOT NULL)
├── account_id UUID (keep for performance)
├── title VARCHAR
└── ...
```

---

## 🔄 Migration Strategy

### Step 1: Create Default Playbook Instances

**For each workspace, create a default "CapEx" playbook instance**

```sql
-- For each workspace, install CapEx playbook
INSERT INTO playbook_instances (
    id,
    playbook_id,
    workspace_id,
    name,
    status,
    config,
    installed_by,
    installed_at
)
SELECT
    gen_random_uuid(),
    (SELECT id FROM playbooks WHERE slug = 'capex' LIMIT 1),  -- CapEx playbook
    w.id,                                    -- workspace_id
    w.name || ' CapEx',                     -- name
    'active',                                -- status
    '{}'::jsonb,                             -- default config
    w.created_by,                            -- installed_by
    now()                                    -- installed_at
FROM workspaces w;
```

**Result**: Every workspace now has a CapEx playbook instance

---

### Step 2: Add playbook_instance_id Column (Nullable First)

```sql
-- Add column as nullable first (for safety)
ALTER TABLE proposals
ADD COLUMN playbook_instance_id UUID
REFERENCES playbook_instances(id);

-- Add index
CREATE INDEX idx_proposals_playbook_instance
ON proposals(playbook_instance_id);

-- Repeat for all entities:
ALTER TABLE approvals ADD COLUMN playbook_instance_id UUID REFERENCES playbook_instances(id);
ALTER TABLE projects ADD COLUMN playbook_instance_id UUID REFERENCES playbook_instances(id);
ALTER TABLE aop_projects ADD COLUMN playbook_instance_id UUID REFERENCES playbook_instances(id);
ALTER TABLE documents ADD COLUMN playbook_instance_id UUID REFERENCES playbook_instances(id);
ALTER TABLE workflow_runs ADD COLUMN playbook_instance_id UUID REFERENCES playbook_instances(id);
-- etc.
```

---

### Step 3: Migrate Existing Data

#### Option A: Based on workspace_id (If workspace_id exists)

```sql
-- Link proposals to their workspace's CapEx playbook instance
UPDATE proposals p
SET playbook_instance_id = pi.id
FROM playbook_instances pi
WHERE pi.workspace_id = p.workspace_id
  AND pi.playbook_id = (SELECT id FROM playbooks WHERE slug = 'capex');

-- Verify
SELECT COUNT(*) FROM proposals WHERE playbook_instance_id IS NULL;
-- Should be 0 if all proposals had workspace_id
```

---

#### Option B: If workspace_id is NULL (Account-level data)

**Problem**: Proposal exists at account level, no workspace assigned

**Solution 1**: Assign to default workspace
```sql
-- Get or create default workspace for each account
INSERT INTO workspaces (id, account_id, name, slug, is_default)
SELECT gen_random_uuid(), a.id, 'Default', 'default', true
FROM accounts a
WHERE NOT EXISTS (
    SELECT 1 FROM workspaces w WHERE w.account_id = a.id AND w.is_default = true
)
ON CONFLICT DO NOTHING;

-- Update proposals to default workspace
UPDATE proposals p
SET
    workspace_id = (
        SELECT id FROM workspaces
        WHERE account_id = p.account_id AND is_default = true
    ),
    playbook_instance_id = (
        SELECT pi.id FROM playbook_instances pi
        JOIN workspaces w ON w.id = pi.workspace_id
        WHERE w.account_id = p.account_id
          AND w.is_default = true
          AND pi.playbook_id = (SELECT id FROM playbooks WHERE slug = 'capex')
    )
WHERE workspace_id IS NULL;
```

**Solution 2**: Keep account-level, link to special "account-level" playbook instance
```sql
-- Create account-level playbook instances (workspace_id can be NULL)
INSERT INTO playbook_instances (
    id,
    playbook_id,
    account_id,
    workspace_id,  -- NULL for account-level
    name,
    status
)
SELECT
    gen_random_uuid(),
    (SELECT id FROM playbooks WHERE slug = 'capex'),
    a.id,
    NULL,  -- Account-level, no specific workspace
    a.name || ' CapEx (Account-level)',
    'active'
FROM accounts a;

-- Link account-level proposals to account-level playbook instance
UPDATE proposals p
SET playbook_instance_id = (
    SELECT id FROM playbook_instances
    WHERE account_id = p.account_id
      AND workspace_id IS NULL
      AND playbook_id = (SELECT id FROM playbooks WHERE slug = 'capex')
)
WHERE workspace_id IS NULL;
```

---

### Step 4: Make playbook_instance_id NOT NULL

```sql
-- Verify all data migrated
SELECT
    'proposals' as table_name,
    COUNT(*) as total,
    COUNT(playbook_instance_id) as migrated,
    COUNT(*) - COUNT(playbook_instance_id) as remaining
FROM proposals
UNION ALL
SELECT
    'approvals',
    COUNT(*),
    COUNT(playbook_instance_id),
    COUNT(*) - COUNT(playbook_instance_id)
FROM approvals;
-- etc.

-- If all migrated (remaining = 0), make NOT NULL
ALTER TABLE proposals
ALTER COLUMN playbook_instance_id SET NOT NULL;

-- Repeat for all tables
ALTER TABLE approvals ALTER COLUMN playbook_instance_id SET NOT NULL;
ALTER TABLE projects ALTER COLUMN playbook_instance_id SET NOT NULL;
-- etc.
```

---

### Step 5: Update Application Code

**Before** (account-level):
```python
# Old code
class ProposalService:
    async def create_proposal(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        data: dict
    ):
        proposal = Proposal(
            account_id=account_id,
            workspace_id=workspace_id,
            **data
        )
        await self.repo.save(proposal)
```

**After** (playbook-aware):
```python
# New code
class ProposalService:
    async def create_proposal(
        self,
        playbook_instance_id: UUID,
        data: dict
    ):
        # Get playbook instance to get workspace_id and account_id
        instance = await self.playbook_instance_repo.get(playbook_instance_id)

        proposal = Proposal(
            playbook_instance_id=playbook_instance_id,
            workspace_id=instance.workspace_id,
            account_id=instance.account_id,
            **data
        )
        await self.repo.save(proposal)
```

---

## 📊 Complete Migration Script

```sql
-- =====================================================
-- MIGRATION SCRIPT: Account-level → Playbook Model
-- =====================================================

BEGIN;

-- Step 1: Ensure CapEx playbook exists
INSERT INTO playbooks (id, account_id, name, slug, type, manifest)
VALUES (
    'capex-playbook-id',
    NULL,  -- Native playbook
    'CapEx Management',
    'capex',
    'native',
    '{"forms": [...], "workflows": [...]}'::jsonb
)
ON CONFLICT (slug) DO NOTHING;

-- Step 2: Create CapEx playbook instance for each workspace
INSERT INTO playbook_instances (
    id,
    playbook_id,
    workspace_id,
    name,
    status,
    config,
    installed_by,
    installed_at
)
SELECT
    gen_random_uuid(),
    'capex-playbook-id',
    w.id,
    w.name || ' CapEx',
    'active',
    '{}'::jsonb,
    w.created_by,
    now()
FROM workspaces w
WHERE NOT EXISTS (
    SELECT 1 FROM playbook_instances pi
    WHERE pi.workspace_id = w.id
      AND pi.playbook_id = 'capex-playbook-id'
);

-- Step 3: Handle account-level data (workspace_id IS NULL)
-- Option: Create default workspace for each account
INSERT INTO workspaces (id, account_id, name, slug, is_default, type)
SELECT
    gen_random_uuid(),
    a.id,
    'Default Workspace',
    'default',
    true,
    'default'
FROM accounts a
WHERE NOT EXISTS (
    SELECT 1 FROM workspaces w
    WHERE w.account_id = a.id AND w.is_default = true
);

-- Create playbook instance for default workspaces
INSERT INTO playbook_instances (
    id,
    playbook_id,
    workspace_id,
    name,
    status,
    config
)
SELECT
    gen_random_uuid(),
    'capex-playbook-id',
    w.id,
    'Default CapEx',
    'active',
    '{}'::jsonb
FROM workspaces w
WHERE w.is_default = true
  AND NOT EXISTS (
      SELECT 1 FROM playbook_instances pi
      WHERE pi.workspace_id = w.id
        AND pi.playbook_id = 'capex-playbook-id'
  );

-- Step 4: Add playbook_instance_id columns
ALTER TABLE proposals ADD COLUMN IF NOT EXISTS playbook_instance_id UUID;
ALTER TABLE approvals ADD COLUMN IF NOT EXISTS playbook_instance_id UUID;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS playbook_instance_id UUID;
ALTER TABLE aop_projects ADD COLUMN IF NOT EXISTS playbook_instance_id UUID;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS playbook_instance_id UUID;
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS playbook_instance_id UUID;

-- Step 5: Migrate data - Proposals with workspace_id
UPDATE proposals p
SET playbook_instance_id = pi.id
FROM playbook_instances pi
WHERE pi.workspace_id = p.workspace_id
  AND pi.playbook_id = 'capex-playbook-id'
  AND p.playbook_instance_id IS NULL
  AND p.workspace_id IS NOT NULL;

-- Step 6: Migrate data - Proposals without workspace_id (account-level)
UPDATE proposals p
SET
    workspace_id = w.id,
    playbook_instance_id = pi.id
FROM workspaces w
JOIN playbook_instances pi ON pi.workspace_id = w.id
WHERE w.account_id = p.account_id
  AND w.is_default = true
  AND pi.playbook_id = 'capex-playbook-id'
  AND p.workspace_id IS NULL;

-- Repeat for other entities...

-- Step 7: Add foreign key constraints
ALTER TABLE proposals
ADD CONSTRAINT fk_proposals_playbook_instance
FOREIGN KEY (playbook_instance_id)
REFERENCES playbook_instances(id);

-- Step 8: Add indexes
CREATE INDEX idx_proposals_playbook_instance ON proposals(playbook_instance_id);
CREATE INDEX idx_approvals_playbook_instance ON approvals(playbook_instance_id);
CREATE INDEX idx_projects_playbook_instance ON projects(playbook_instance_id);

-- Step 9: Verify migration
DO $$
DECLARE
    unmigrated_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO unmigrated_count
    FROM proposals
    WHERE playbook_instance_id IS NULL;

    IF unmigrated_count > 0 THEN
        RAISE EXCEPTION 'Migration incomplete: % proposals without playbook_instance_id', unmigrated_count;
    END IF;

    RAISE NOTICE 'Migration successful: All proposals migrated';
END $$;

-- Step 10: Make NOT NULL (after verification)
ALTER TABLE proposals ALTER COLUMN playbook_instance_id SET NOT NULL;
ALTER TABLE approvals ALTER COLUMN playbook_instance_id SET NOT NULL;
ALTER TABLE projects ALTER COLUMN playbook_instance_id SET NOT NULL;

COMMIT;
```

---

## 🎯 Rollback Plan

```sql
-- If migration fails, rollback:
BEGIN;

-- Remove NOT NULL constraint
ALTER TABLE proposals ALTER COLUMN playbook_instance_id DROP NOT NULL;
ALTER TABLE approvals ALTER COLUMN playbook_instance_id DROP NOT NULL;

-- Remove foreign key
ALTER TABLE proposals DROP CONSTRAINT IF EXISTS fk_proposals_playbook_instance;

-- Clear migrated data
UPDATE proposals SET playbook_instance_id = NULL;
UPDATE approvals SET playbook_instance_id = NULL;

-- Drop column
ALTER TABLE proposals DROP COLUMN IF EXISTS playbook_instance_id;
ALTER TABLE approvals DROP COLUMN IF EXISTS playbook_instance_id;

-- Remove playbook instances
DELETE FROM playbook_instances WHERE playbook_id = 'capex-playbook-id';

COMMIT;
```

---

## 📊 Migration Checklist

### Pre-Migration
- [ ] Backup database
- [ ] Test migration script on staging
- [ ] Verify all workspaces have CapEx playbook instance
- [ ] Identify account-level data (workspace_id IS NULL)
- [ ] Decide strategy for account-level data

### Migration
- [ ] Run migration script
- [ ] Verify all data migrated (no NULL playbook_instance_id)
- [ ] Check data integrity (counts match)
- [ ] Test application with new schema

### Post-Migration
- [ ] Deploy updated application code
- [ ] Monitor for errors
- [ ] Verify user workflows work
- [ ] Update documentation

---

## 🎯 Summary

**Migration Flow**:
1. Create CapEx playbook (native)
2. Create playbook instance for each workspace
3. Handle account-level data (create default workspace or account-level instance)
4. Add playbook_instance_id column (nullable)
5. Migrate data (UPDATE statements)
6. Verify migration complete
7. Make playbook_instance_id NOT NULL
8. Update application code
9. Deploy

**Result**:
- ✅ All existing proposals linked to CapEx playbook instances
- ✅ Backward compatible (account_id, workspace_id still exist)
- ✅ Ready for new playbooks (PO Tracker, UCR, etc.)

**Timeline**: 1-2 days for migration + testing

---

Perfect! 🎯

