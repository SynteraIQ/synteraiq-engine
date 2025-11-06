# Apply Foreign Key Constraints Migration

**Migration:** `20251104_add_workflow_foreign_keys.py`
**Status:** Ready to apply
**Risk:** Low (idempotent, backward compatible)
**Downtime:** None required

---

## What This Migration Does

Adds foreign key constraints to prevent orphaned workflow records:

1. **`capex_proposals.workflow_run_id → workflow_runs.id`**
   - ON DELETE SET NULL
   - If workflow_run is deleted, proposal's FK is set to NULL

2. **`workflow_runs.workflow_definition_id → workflow_definitions.id`**
   - ON DELETE RESTRICT
   - Cannot delete workflow_definition if runs exist

3. **`lock_timeout` column on `capex_proposals`**
   - For auto-recovery of stuck proposals
   - Already added in previous migration, but checked again for safety

4. **Index on `workflow_run_id`**
   - Improves query performance for workflow lookups

---

## Safety Features

✅ **Idempotent:** Can be run multiple times safely
✅ **Checks exist:** Verifies constraints don't already exist
✅ **Non-blocking:** No downtime required
✅ **Backward compatible:** No breaking changes
✅ **Reversible:** Clean downgrade path

---

## Prerequisites

1. Database backup (recommended for production)
2. Active database connection
3. Alembic up to date

---

## Application Steps

### 1. Check Current Migration Status

```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine

# Check current migration
alembic current

# See pending migrations
alembic heads
```

### 2. Dry Run (Optional)

```bash
# Generate SQL without applying
alembic upgrade head --sql

# Review the SQL that will be executed
```

### 3. Apply Migration

```bash
# Apply the migration
alembic upgrade head

# Verify migration applied
alembic current
```

### 4. Verify Constraints

```sql
-- Check foreign keys exist
SELECT
    tc.constraint_name,
    tc.table_name,
    kcu.column_name,
    ccu.table_name AS foreign_table_name,
    ccu.column_name AS foreign_column_name,
    rc.delete_rule
FROM information_schema.table_constraints AS tc
JOIN information_schema.key_column_usage AS kcu
    ON tc.constraint_name = kcu.constraint_name
JOIN information_schema.constraint_column_usage AS ccu
    ON ccu.constraint_name = tc.constraint_name
JOIN information_schema.referential_constraints AS rc
    ON tc.constraint_name = rc.constraint_name
WHERE tc.constraint_type = 'FOREIGN KEY'
    AND (
        tc.constraint_name = 'fk_capex_proposals_workflow_run'
        OR tc.constraint_name = 'fk_workflow_runs_definition'
    );

-- Expected output:
-- fk_capex_proposals_workflow_run | capex_proposals | workflow_run_id | workflow_runs | id | SET NULL
-- fk_workflow_runs_definition | workflow_runs | workflow_definition_id | workflow_definitions | id | RESTRICT
```

### 5. Verify Index

```sql
-- Check index exists
SELECT
    indexname,
    tablename,
    indexdef
FROM pg_indexes
WHERE indexname = 'idx_capex_proposals_workflow_run_id';

-- Expected output:
-- idx_capex_proposals_workflow_run_id | capex_proposals | CREATE INDEX...
```

### 6. Verify lock_timeout Column

```sql
-- Check column exists
SELECT
    column_name,
    data_type,
    is_nullable
FROM information_schema.columns
WHERE table_name = 'capex_proposals'
    AND column_name = 'lock_timeout';

-- Expected output:
-- lock_timeout | timestamp without time zone | YES
```

---

## What Happens After Migration

### Benefits

1. **Data Integrity:** Cannot create orphaned records
2. **Referential Integrity:** Database enforces relationships
3. **Query Performance:** Index speeds up workflow lookups
4. **Auto-Recovery:** lock_timeout enables stuck proposal recovery

### Behavior Changes

None! The migration is purely additive and doesn't change existing behavior.

### Existing Data

All existing data remains unchanged. The constraints only affect future operations.

---

## Rollback (If Needed)

```bash
# Rollback to previous migration
alembic downgrade -1

# Verify rollback
alembic current
```

**Note:** Rollback is safe and removes all constraints/columns added by this migration.

---

## Testing After Migration

### Test 1: Foreign Key Enforcement

```python
# Try to create proposal with invalid workflow_run_id
# Should fail with FK violation

from core_platform.entities.finance.capex import CapExProposal
from uuid import uuid4

proposal = CapExProposal(
    id=uuid4(),
    workflow_run_id=uuid4(),  # Non-existent workflow_run
    # ... other fields
)

session.add(proposal)
# This should raise: ForeignKeyViolation
```

### Test 2: Cascade Behavior

```sql
-- Delete a workflow_run
DELETE FROM workflow_runs WHERE id = '<some_id>';

-- Verify proposal's FK was set to NULL
SELECT workflow_run_id FROM capex_proposals WHERE workflow_run_id IS NULL;
```

### Test 3: Query Performance

```sql
-- Test index is being used
EXPLAIN ANALYZE
SELECT * FROM capex_proposals WHERE workflow_run_id = '<some_id>';

-- Should show "Index Scan using idx_capex_proposals_workflow_run_id"
```

---

## Troubleshooting

### Issue: "relation does not exist"

**Cause:** Tables not created yet
**Solution:** Run all pending migrations first

```bash
alembic upgrade head
```

### Issue: "constraint already exists"

**Cause:** Migration already applied
**Solution:** This is fine! The migration is idempotent. It will skip existing constraints.

### Issue: "violates foreign key constraint"

**Cause:** Existing data has invalid references
**Solution:** Clean up orphaned records before migration

```sql
-- Find orphaned proposals
SELECT id, workflow_run_id
FROM capex_proposals p
WHERE workflow_run_id IS NOT NULL
    AND NOT EXISTS (
        SELECT 1 FROM workflow_runs wr WHERE wr.id = p.workflow_run_id
    );

-- Set them to NULL
UPDATE capex_proposals
SET workflow_run_id = NULL
WHERE workflow_run_id IS NOT NULL
    AND NOT EXISTS (
        SELECT 1 FROM workflow_runs wr WHERE wr.id = workflow_run_id
    );
```

---

## Production Checklist

- [ ] Database backup completed
- [ ] Migration reviewed by team
- [ ] Dry run executed and reviewed
- [ ] Off-peak time scheduled (optional, no downtime needed)
- [ ] Migration applied: `alembic upgrade head`
- [ ] Constraints verified (SQL queries above)
- [ ] Index verified
- [ ] Existing workflows tested
- [ ] New workflow submission tested
- [ ] Monitoring checked (no errors)

---

## Monitoring After Migration

Watch for:

1. **FK Violations:** Should not occur in normal operation
2. **Query Performance:** Should improve for workflow lookups
3. **Workflow Submission:** Should work normally
4. **Cascade Deletes:** SET NULL should work correctly

---

## Success Criteria

✅ Migration applied successfully
✅ All constraints exist
✅ Index exists
✅ No FK violations
✅ Workflow submission works
✅ Existing workflows unaffected

---

## Support

If issues occur:

1. Check migration logs
2. Verify constraints exist
3. Check for orphaned records
4. Rollback if needed: `alembic downgrade -1`
5. Contact team for assistance

---

**Status:** Ready for production ✅

