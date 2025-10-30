# End-to-End Setup Guide 🚀

**Time:** 30 minutes  
**Goal:** Complete working system from database to approval

---

## 🎯 What You'll Have After This

✅ Temporal worker running with new activities  
✅ Approval matrix configured  
✅ Test user with HOD role  
✅ Department with budget  
✅ Ready to submit & approve proposals  

---

## Step 1: Restart Temporal Worker [5 min]

```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine

# Kill existing
pkill -f temporal_worker

# Start fresh
python -m flow.temporal.worker
```

**Verify in logs:**
```bash
tail -f logs/temporal_worker.log | grep "Registered activity"

# Should see:
# ✅ Registered activity: handle_approval_decision_activity
# ✅ Registered activity: handle_rejection_decision_activity
```

**Leave this running in terminal!**

---

## Step 2: Database Setup [15 min]

### Get Your IDs First

```sql
-- Get account, workspace, user IDs
SELECT 
    a.id as account_id,
    w.id as workspace_id,
    u.id as user_id,
    u.email,
    d.id as department_id,
    d.name as department_name
FROM accounts a
CROSS JOIN workspaces w
CROSS JOIN users u
CROSS JOIN departments d
WHERE u.email = 'your@email.com'  -- CHANGE THIS
  AND d.name = 'Engineering'       -- CHANGE THIS
LIMIT 1;
```

**Copy these IDs - you'll use them below!**

---

### Create Approval Matrix

```sql
-- Replace the UUIDs with your IDs from above
INSERT INTO approval_matrices (
    id,
    name,
    description,
    category,
    amount_min,
    amount_max,
    is_active,
    approval_levels,
    account_id,
    workspace_id,
    created_by,
    created_at,
    updated_at
) VALUES (
    gen_random_uuid(),
    'Standard CapEx Approval',
    'Default approval matrix for all CapEx proposals',
    'capex',
    0,
    999999999,
    true,
    '[
        {
            "level_order": 1,
            "business_role_code": "HOD",
            "business_role_name": "Head of Department",
            "amount_min": 0,
            "amount_max": null,
            "sla_hours": 24,
            "can_delegate": true,
            "applies_to": "both"
        },
        {
            "level_order": 2,
            "business_role_code": "VP",
            "business_role_name": "Vice President",
            "amount_min": 500000,
            "amount_max": null,
            "sla_hours": 48,
            "can_delegate": true,
            "applies_to": "both"
        }
    ]'::jsonb,
    'YOUR_ACCOUNT_ID',      -- REPLACE with account_id from above
    'YOUR_WORKSPACE_ID',    -- REPLACE with workspace_id from above
    'YOUR_USER_ID',         -- REPLACE with user_id from above
    NOW(),
    NOW()
);

-- Verify
SELECT id, name, is_active FROM approval_matrices WHERE is_active = true;
```

---

### Assign HOD Role to Test User

```sql
-- First, get business role ID for HOD
SELECT id, code, name FROM business_roles WHERE code = 'HOD';
-- Copy the HOD id

-- Then assign to your user
INSERT INTO user_business_roles (
    id,
    user_id,
    business_role_id,
    department_id,
    is_primary,
    created_at,
    updated_at
)
SELECT 
    gen_random_uuid(),
    'YOUR_USER_ID',              -- REPLACE
    'HOD_BUSINESS_ROLE_ID',      -- REPLACE with HOD id from above
    'YOUR_DEPARTMENT_ID',        -- REPLACE
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (
    SELECT 1 FROM user_business_roles 
    WHERE user_id = 'YOUR_USER_ID' 
      AND business_role_id = 'HOD_BUSINESS_ROLE_ID'
);

-- Verify
SELECT u.email, br.code, br.name, d.name as department
FROM user_business_roles ubr
JOIN users u ON u.id = ubr.user_id
JOIN business_roles br ON br.id = ubr.business_role_id
JOIN departments d ON d.id = ubr.department_id
WHERE u.email = 'your@email.com';
```

---

### Create Department Budget

```sql
-- Create budget for testing (1 crore = 10,000,000)
INSERT INTO budget_allocations (
    id,
    department_id,
    fiscal_year,
    budget_type,
    category,
    entity_type,
    entity_id,
    total_budget,
    allocated_amount,
    reserved,
    spent_amount,
    is_active,
    description,
    account_id,
    workspace_id,
    created_at,
    updated_at
)
SELECT 
    gen_random_uuid(),
    'YOUR_DEPARTMENT_ID',    -- REPLACE
    2025,
    'capex',
    'General',
    'Department',
    'YOUR_DEPARTMENT_ID',    -- Same as department_id
    10000000.00,             -- 1 crore
    0,
    0,
    0,
    true,
    'Engineering CapEx Budget FY2025',
    'YOUR_ACCOUNT_ID',       -- REPLACE
    'YOUR_WORKSPACE_ID',     -- REPLACE
    NOW(),
    NOW()
WHERE NOT EXISTS (
    SELECT 1 FROM budget_allocations
    WHERE department_id = 'YOUR_DEPARTMENT_ID'
      AND fiscal_year = 2025
      AND budget_type = 'capex'
);

-- Verify
SELECT 
    ba.id,
    d.name as department,
    ba.fiscal_year,
    ba.total_budget,
    ba.allocated_amount,
    ba.reserved,
    ba.available_budget
FROM budget_allocations ba
JOIN departments d ON d.id = ba.department_id
WHERE ba.fiscal_year = 2025 AND ba.budget_type = 'capex';
```

---

## Step 3: Test the Flow [10 min]

### Option A: Using Postman/curl

**1. Submit Proposal**
```bash
POST http://localhost:8000/api/v1/finance/capex/proposals/{proposal_id}/submit

Headers:
  Authorization: Bearer YOUR_TOKEN
  Content-Type: application/json
```

**2. Get Workflow Status**
```bash
GET http://localhost:8000/api/v1/workflow/runs/{workflow_run_id}/steps

# Check response - should see HOD approval step waiting
```

**3. Approve as HOD**
```bash
POST http://localhost:8000/api/v1/workflows/{workflow_run_id}/signal/approval

Body:
{
    "step_id": "approval_level_1",
    "decision": "approved",
    "comment": "Test approval"
}
```

**4. Check Logs**
```bash
tail -f logs/temporal_worker.log

# Should see:
# - "🎯 HANDLING APPROVAL DECISION"
# - "Main proposal approval processed"
# - "Budget allocated"
```

---

### Option B: Using SQL to Check

```sql
-- 1. Check workflow created
SELECT 
    wd.id,
    wd.name,
    wd.workflow_type,
    wd.workflow_flavor,
    wd.is_active
FROM workflow_definitions wd
WHERE wd.workflow_type = 'capex_approval'
ORDER BY wd.created_at DESC
LIMIT 5;

-- 2. Check workflow run
SELECT 
    wr.id,
    wr.status,
    wr.current_step,
    wr.started_at,
    p.proposal_no
FROM workflow_runs wr
JOIN capex_proposals p ON p.workflow_run_id = wr.id
WHERE wr.status = 'running'
ORDER BY wr.started_at DESC
LIMIT 5;

-- 3. Check budget reservation
SELECT 
    br.id,
    br.entity_type,
    br.amount,
    br.status,
    ba.department_id,
    ba.available_budget
FROM budget_reservations br
JOIN budget_allocations ba ON ba.id = br.budget_allocation_id
WHERE br.entity_type = 'CapExProposal'
ORDER BY br.created_at DESC
LIMIT 5;

-- 4. Check audit trail
SELECT 
    cbm.movement_type,
    cbm.amount,
    cbm.before_allocated,
    cbm.after_allocated,
    cbm.reason,
    cbm.created_at
FROM capex_budget_movements cbm
ORDER BY cbm.created_at DESC
LIMIT 10;
```

---

## 🎯 Complete Test Scenario

### Scenario: Submit & Approve Simple Proposal

**1. Create a test proposal via UI or API**
- Amount: ₹5,00,000 (5 lakhs - less than department budget)
- Department: Engineering
- No cross-utilization needed

**2. Submit the proposal**
```bash
POST /api/v1/finance/capex/proposals/{id}/submit
```

**Expected:**
- ✅ Workflow created
- ✅ Budget reserved (₹5,00,000)
- ✅ HOD approval step active

**3. Check workflow steps**
```bash
GET /api/v1/workflow/runs/{workflow_run_id}/steps
```

**Expected response:**
```json
{
    "steps": [
        {
            "id": "initiator_submit",
            "status": "completed",
            "sequence": 1
        },
        {
            "id": "approval_level_1",
            "step_name": "HOD Approval",
            "status": "waiting",
            "sequence": 2,
            "assigned_to_name": "Your Name"
        }
    ]
}
```

**4. Approve as HOD**
```bash
POST /api/v1/workflows/{workflow_run_id}/signal/approval

{
    "step_id": "approval_level_1",
    "decision": "approved",
    "comment": "Approved for testing"
}
```

**Expected:**
- ✅ Signal sent to Temporal
- ✅ `handle_approval_decision_activity` executes
- ✅ Budget reservation → allocation
- ✅ Audit trail created
- ✅ Status updated
- ✅ Next step activated (VP approval if amount > 5L)

**5. Verify in database**
```sql
-- Check budget allocation
SELECT 
    allocated_amount,
    reserved,
    available_budget
FROM budget_allocations
WHERE department_id = 'YOUR_DEPARTMENT_ID';

-- Should show:
-- allocated_amount = 500000 (if final approval)
-- reserved = 0 (converted to allocation)
-- available_budget = 9500000

-- Check proposal status
SELECT status FROM capex_proposals WHERE id = 'YOUR_PROPOSAL_ID';
-- Should be 'approved' if this was final approval
```

---

## 🔍 Troubleshooting

### Worker Not Starting?
```bash
# Check Python path
which python

# Check imports
python -c "from flow.temporal.activities.decision_handler import handle_approval_decision_activity; print('OK')"

# Check logs
tail -f logs/temporal_worker.log
```

### Approval Matrix Not Working?
```sql
-- Check if exists
SELECT * FROM approval_matrices WHERE is_active = true;

-- Check JSON structure
SELECT 
    name,
    jsonb_pretty(approval_levels)
FROM approval_matrices
WHERE is_active = true;
```

### Budget Not Reserved?
```sql
-- Check department budget exists
SELECT * FROM budget_allocations 
WHERE department_id = 'YOUR_DEPT_ID' 
  AND fiscal_year = 2025;

-- Check amount is less than available
SELECT available_budget FROM budget_allocations
WHERE department_id = 'YOUR_DEPT_ID';
```

### Signal Not Working?
```bash
# Check Temporal connection
curl http://localhost:7233/api/v1/namespaces/default

# Check workflow exists
temporal workflow describe --workflow-id workflow-run-{UUID}

# Check worker logs
tail -f logs/temporal_worker.log | grep "approval_decision"
```

---

## ✅ Success Checklist

After setup, you should have:

- [ ] Temporal worker running
- [ ] Activities registered (check logs)
- [ ] 1 active approval matrix
- [ ] 1 test user with HOD role
- [ ] 1 department with budget (₹1 crore)
- [ ] Can submit proposal via API
- [ ] Can see workflow steps
- [ ] Can send approval signal
- [ ] Budget gets allocated
- [ ] Audit trail created

---

## 🚀 Quick Setup Script (All SQL)

```sql
-- RUN THIS AFTER REPLACING ALL 'YOUR_*' VALUES!

BEGIN;

-- 1. Create approval matrix
INSERT INTO approval_matrices (
    id, name, description, category, amount_min, amount_max, is_active,
    approval_levels, account_id, workspace_id, created_by, created_at, updated_at
) VALUES (
    gen_random_uuid(),
    'Standard CapEx Approval',
    'Default approval matrix',
    'capex',
    0,
    999999999,
    true,
    '[{"level_order": 1, "business_role_code": "HOD", "business_role_name": "Head of Department", "amount_min": 0, "amount_max": null, "sla_hours": 24, "can_delegate": true, "applies_to": "both"}]'::jsonb,
    'YOUR_ACCOUNT_ID',
    'YOUR_WORKSPACE_ID',
    'YOUR_USER_ID',
    NOW(),
    NOW()
);

-- 2. Assign HOD role
INSERT INTO user_business_roles (
    id, user_id, business_role_id, department_id, is_primary, created_at, updated_at
)
SELECT 
    gen_random_uuid(),
    'YOUR_USER_ID',
    (SELECT id FROM business_roles WHERE code = 'HOD'),
    'YOUR_DEPARTMENT_ID',
    true,
    NOW(),
    NOW();

-- 3. Create department budget
INSERT INTO budget_allocations (
    id, department_id, fiscal_year, budget_type, category, entity_type,
    entity_id, total_budget, allocated_amount, reserved, spent_amount,
    is_active, description, account_id, workspace_id, created_at, updated_at
)
SELECT 
    gen_random_uuid(),
    'YOUR_DEPARTMENT_ID',
    2025,
    'capex',
    'General',
    'Department',
    'YOUR_DEPARTMENT_ID',
    10000000.00,
    0, 0, 0,
    true,
    'CapEx Budget FY2025',
    'YOUR_ACCOUNT_ID',
    'YOUR_WORKSPACE_ID',
    NOW(),
    NOW();

COMMIT;

-- Verify all
SELECT 'Approval Matrices' as type, COUNT(*)::text as count FROM approval_matrices WHERE is_active = true
UNION ALL
SELECT 'User Business Roles', COUNT(*)::text FROM user_business_roles WHERE user_id = 'YOUR_USER_ID'
UNION ALL
SELECT 'Department Budgets', COUNT(*)::text FROM budget_allocations WHERE fiscal_year = 2025;
```

---

## 🎉 You're Done!

**Backend:** 100% Ready  
**Database:** Configured  
**Worker:** Running  
**Ready for:** UI testing & Demo

**Next:** Work with Claude on frontend integration! 🚀

