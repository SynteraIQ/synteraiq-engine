# Budget Tracking Fix - Testing Guide

> **Date:** November 3, 2025
> **Fix:** Budget now properly tracked in both `budget_allocations` and `aop_project_years` tables
> **Status:** Ready for testing

---

## 🐛 Bug That Was Fixed

**Problem:** When creating a proposal as draft, budget was **NOT being reserved**.

**Root Causes:**
1. ❌ `aop_project_years` table missing budget tracking fields
2. ❌ Proposal service using wrong filter key (`project_id` instead of `aop_project_id`)
3. ⚠️ Budget updates needed in TWO places for full visibility

**Impact:**
- Available budget was not decreasing
- Over-allocation was possible
- AOP project budget display showed incorrect values

---

## ✅ What Was Fixed

### 1. Database Migration

**File:** `alembic/versions/20251103_150012_add_budget_tracking_to_aop_project_years.py`

**Changes:**
```sql
ALTER TABLE aop_project_years
ADD COLUMN allocated_amount DECIMAL(15, 2) DEFAULT 0,
ADD COLUMN reserved_amount DECIMAL(15, 2) DEFAULT 0;

-- Check constraints
CHECK (allocated_amount >= 0)
CHECK (reserved_amount >= 0)
CHECK (allocated_amount + reserved_amount + actuals_till_date <= planned)
```

### 2. Entity Updates

**File:** `core_platform/entities/finance/capex/aop_project.py`

**New Fields:**
- `allocated_amount` → Tracks draft proposal allocations
- `reserved_amount` → Tracks submitted proposal reservations
- `available_amount` property → Calculated: `planned - allocated - reserved - actuals`

### 3. Service Fix

**File:** `core_platform/services/finance/capex/proposal/proposal_service.py`

**Changes:**
- Now updates **TWO tables** when proposal created:
  - `budget_allocations.allocated_amount` (for cross-util)
  - `aop_project_years.allocated_amount` (for display)
- Fixed filter bug: `project_id` → `aop_project_id`
- Better logging with visual indicators (✅/⚠️/❌)

---

## 🚀 How to Apply the Fix

### Step 1: Run the Migration

```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine

# Check current migration status
alembic current

# Run the migration
alembic upgrade head

# Verify migration applied
alembic current
# Should show: 20251103_150012 (head)
```

### Step 2: Verify Database Changes

```sql
-- Check new columns exist
\d aop_project_years

-- Should see:
-- allocated_amount | numeric(15,2) | not null | 0
-- reserved_amount  | numeric(15,2) | not null | 0

-- Check constraints exist
SELECT conname FROM pg_constraint
WHERE conrelid = 'aop_project_years'::regclass
AND conname LIKE 'ck_aop_year%';

-- Should see:
-- ck_aop_year_non_negative_allocated
-- ck_aop_year_non_negative_reserved
-- ck_aop_year_budget_not_exceeded
```

### Step 3: Restart the API Server

```bash
# Stop current server
# Ctrl+C

# Start server
cd /Users/sudha/GMR/CapEX/synteraiq-engine
python run_api_gateway.py

# Or if using docker
docker-compose restart api
```

---

## 🧪 Testing the Fix

### Test Case 1: Create Draft Proposal

**Setup:**
1. Ensure you have an AOP project with budget (e.g., ₹50,00,000)
2. Note the current available budget

**Steps:**
1. Navigate to: CapEx → Proposals → Create New
2. Fill in details:
   - Name: "Test Budget Tracking"
   - Department: Engineering
   - Category: **Budgeted**
   - Link AOP Project: (select existing project)
   - Amount: **₹3,00,000** (₹3L)
3. Click **"Save as Draft"**

**Expected Results:**

✅ **Proposal Created:**
- Status = "draft"
- Proposal number generated
- Appears in proposals list

✅ **budget_allocations Table Updated:**
```sql
SELECT
  id,
  aop_project_id,
  fiscal_year,
  total_budget,
  allocated_amount,  -- Should be ₹3,00,000
  reserved,          -- Should be 0
  available_budget   -- Should be ₹47,00,000
FROM budget_allocations
WHERE aop_project_id = '<your-project-id>'
AND fiscal_year = 2025;
```

✅ **aop_project_years Table Updated:**
```sql
SELECT
  project_id,
  fiscal_year,
  planned,           -- Should be ₹50,00,000
  allocated_amount,  -- Should be ₹3,00,000 ✅
  reserved_amount,   -- Should be 0
  actuals_till_date  -- Should be 0
FROM aop_project_years
WHERE project_id = '<your-project-id>'
AND fiscal_year = 2025;

-- Available budget (calculated):
-- = planned - allocated - reserved - actuals
-- = 50,00,000 - 3,00,000 - 0 - 0
-- = 47,00,000 ✅
```

✅ **Server Logs Show:**
```
✅ Updated budget_allocations <id>: allocated_amount += 3.00 (new total: 3.00)
✅ Updated aop_project_years: project_id=<id>, fiscal_year=2025,
   allocated_amount += 3.00 (new total: 3.00), available: 47.00
```

✅ **UI Shows:**
- AOP project page shows:
  - Total Budget: ₹50.0 L
  - **Allocated: ₹3.0 L** (increased!)
  - **Available: ₹47.0 L** (decreased!)
  - Reserved: ₹0.0 L
  - Utilized: ₹0.0 L

---

### Test Case 2: Create Multiple Drafts

**Steps:**
1. Create Draft 1: ₹3L
2. Create Draft 2: ₹5L
3. Create Draft 3: ₹2L

**Expected Results:**

✅ **Allocations Accumulate:**
```sql
SELECT
  planned,           -- ₹50,00,000
  allocated_amount,  -- ₹10,00,000 (3L + 5L + 2L)
  reserved_amount,   -- 0
  actuals_till_date  -- 0
FROM aop_project_years
WHERE project_id = '<id>' AND fiscal_year = 2025;

-- Available = 50L - 10L = ₹40,00,000 ✅
```

---

### Test Case 3: Delete Draft

**Steps:**
1. Create draft: ₹3L
2. Note available budget (should be ₹47L)
3. Delete the draft proposal

**Expected Results:**

✅ **Budget Released:**
```sql
SELECT allocated_amount  -- Should be back to 0
FROM aop_project_years
WHERE project_id = '<id>' AND fiscal_year = 2025;
```

✅ **Available Budget Restored:**
- Available = ₹50,00,000 (back to original)

---

### Test Case 4: Over-Allocation Prevention

**Steps:**
1. AOP Project Budget: ₹50L
2. Create Draft 1: ₹48L (allocated = ₹48L, available = ₹2L)
3. Try to create Draft 2: ₹5L (would exceed budget)

**Expected Results:**

❌ **Should Fail with Error:**
- Database constraint violation:
  ```
  CHECK constraint "ck_aop_year_budget_not_exceeded" failed
  (allocated_amount + reserved_amount + actuals_till_date) <= planned
  ```

✅ **Or Service Validation:**
- Service should check available budget before creating proposal
- Return error: "Insufficient budget available"

---

## 🔍 Troubleshooting

### Issue: Migration Fails

**Symptoms:**
```
alembic.util.exc.CommandError: Target database is not up to date.
```

**Solution:**
```bash
# Check current version
alembic current

# If behind, upgrade
alembic upgrade head

# If migration conflicts, resolve manually
alembic history
```

---

### Issue: Budget Not Updating

**Check 1: Verify Logs**
```bash
# Look for these log messages:
✅ Updated budget_allocations <id>
✅ Updated aop_project_years: project_id=<id>
```

**Check 2: Verify budget_allocations Exists**
```sql
SELECT COUNT(*)
FROM budget_allocations
WHERE aop_project_id = '<your-project-id>'
AND fiscal_year = 2025;

-- Should return: 1
-- If 0, budget_allocation not created during AOP upload
```

**Check 3: Verify Filter Keys**
```python
# In proposal_service.py, line 199
# Should be:
filter_kwargs['aop_project_id'] = aop_project_id  # ✅ Correct

# NOT:
filter_kwargs['project_id'] = aop_project_id  # ❌ Wrong
```

---

### Issue: ⚠️ Warnings in Logs

**Symptom:**
```
⚠️ No budget_allocation found for proposal - cross-util tracking unavailable
```

**Meaning:**
- `budget_allocations` record doesn't exist
- `aop_project_years` will still be updated (partial fix)
- Cross-utilization won't work properly

**Solution:**
- Re-upload AOP (will auto-create budget_allocations)
- Or manually create budget_allocation record

---

## 📊 Verification Queries

### Check Proposal Created

```sql
SELECT
  id,
  proposal_no,
  name,
  amount,
  status,
  aop_project_id,
  created_at
FROM capex_proposals
WHERE status = 'draft'
ORDER BY created_at DESC
LIMIT 5;
```

### Check Budget Allocations

```sql
SELECT
  ba.id,
  ap.name as project_name,
  ba.fiscal_year,
  ba.total_budget / 100000 as total_budget_L,
  ba.allocated_amount / 100000 as allocated_L,
  ba.reserved / 100000 as reserved_L,
  ba.spent_amount / 100000 as spent_L,
  ba.available_budget / 100000 as available_L
FROM budget_allocations ba
JOIN aop_projects ap ON ba.aop_project_id = ap.id
WHERE ba.aop_project_id = '<project-id>'
AND ba.fiscal_year = 2025;
```

### Check AOP Project Years

```sql
SELECT
  apy.project_id,
  ap.name as project_name,
  apy.fiscal_year,
  apy.planned / 100000 as planned_L,
  apy.allocated_amount / 100000 as allocated_L,
  apy.reserved_amount / 100000 as reserved_L,
  apy.actuals_till_date / 100000 as actuals_L,
  (apy.planned - apy.allocated_amount - apy.reserved_amount - apy.actuals_till_date) / 100000 as available_L
FROM aop_project_years apy
JOIN aop_projects ap ON apy.project_id = ap.id
WHERE apy.project_id = '<project-id>'
AND apy.fiscal_year = 2025;
```

### Check Budget Movements (Audit Trail)

```sql
SELECT
  movement_type,
  amount / 100000 as amount_L,
  currency,
  reason,
  performed_at,
  context->>'status' as proposal_status,
  context->>'proposal_no' as proposal_no
FROM capex_budget_movements
WHERE proposal_id = '<proposal-id>'
ORDER BY performed_at DESC;
```

---

## ✅ Success Criteria

All of these should be true after creating a draft proposal:

- [ ] Proposal created with status = "draft"
- [ ] `budget_allocations.allocated_amount` increased
- [ ] `aop_project_years.allocated_amount` increased
- [ ] Available budget decreased (in both tables)
- [ ] Server logs show ✅ for both updates
- [ ] UI displays updated budget
- [ ] Multiple drafts accumulate allocations
- [ ] Deleting draft releases budget
- [ ] Over-allocation prevented by constraints

---

## 📝 Next Steps

After verifying the fix:

1. **Update Draft Verification Guide**
   - Reflect that both tables are updated
   - Add queries for both tables

2. **Update E2E Testing Checklist**
   - Add budget verification steps
   - Add SQL queries to run

3. **Test Cross-Utilization**
   - Verify budget_allocations enables cross-util
   - Test donor/recipient budget transfers

4. **Performance Testing**
   - Verify queries remain fast with indexes
   - Check covering index is used

---

**Last Updated:** November 3, 2025
**Migration:** `20251103_150012`
**Status:** ✅ Ready for testing

