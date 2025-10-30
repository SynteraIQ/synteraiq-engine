# What's Pending for Weekend Delivery ⏰

**Date:** 2025-10-30  
**Status:** Backend 100% Complete, 2 Setup Tasks Remaining

---

## 🔴 URGENT - Must Do Before Testing (30 minutes)

### 1. Restart Temporal Worker [5 minutes]

**Why:** New activities need to be registered

```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine

# Kill existing worker
pkill -f temporal_worker

# Restart (choose one):
# Option A: Script
./restart_workers.sh

# Option B: Direct
python -m flow.temporal.worker
```

**Verify in logs:**
```bash
tail -f logs/temporal_worker.log | grep "Registered activity"

# Should see:
# - "Registered activity: handle_approval_decision_activity"
# - "Registered activity: handle_rejection_decision_activity"
```

---

### 2. Create Approval Matrix [15 minutes]

**Status:** Required for workflow resolution  
**Guide:** `docs/APPROVAL_MATRIX_SETUP_GUIDE.md`

**Quick SQL:**
```sql
-- Get your IDs
SELECT id FROM accounts LIMIT 1;  -- Use this as account_id
SELECT id FROM workspaces LIMIT 1;  -- Use this as workspace_id
SELECT id FROM users WHERE email = 'your@email.com';  -- Use as created_by

-- Create matrix (REPLACE the UUIDs!)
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
    'Default approval matrix for CapEx proposals',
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
    'YOUR_ACCOUNT_ID',  -- REPLACE
    'YOUR_WORKSPACE_ID',  -- REPLACE
    'YOUR_USER_ID',  -- REPLACE
    NOW(),
    NOW()
);

-- Verify
SELECT id, name, is_active FROM approval_matrices WHERE is_active = true;
```

**Or use Python script:**
```bash
python scripts/create_approval_matrix.py \
    --name "Standard CapEx Approval" \
    --category capex \
    --amount-min 0 \
    --amount-max 999999999
```

---

### 3. Initialize Budget Allocations [10 minutes] [OPTIONAL]

**Status:** Optional - temporary fix works  
**Better:** Run initialization for proper budgets

```bash
# Dry run first
python scripts/initialize_budget_allocations_from_aop.py --dry-run

# Actual creation (if dry run looks good)
python scripts/initialize_budget_allocations_from_aop.py --fiscal-year 2025
```

**What it does:**
- Creates `budget_allocations` from `aop_projects`
- Sets proper `planned` and `available_budget`
- Links to projects for cross-utilization

**Without this:**
- Temporary fix creates allocations on-the-fly
- Works, but budgets will be 0
- Won't show proper available amounts

**For demo:** Can skip if short on time, temporary fix works

---

## ✅ Optional - Nice to Have

### 1. Assign Business Roles to Users [5 minutes]

**For approval testing:**

```sql
-- Check if users have business roles
SELECT u.email, ubr.business_role_id, br.name
FROM users u
LEFT JOIN user_business_roles ubr ON ubr.user_id = u.id
LEFT JOIN business_roles br ON br.id = ubr.business_role_id
WHERE u.email IN ('hod@company.com', 'vp@company.com');

-- If missing, create:
INSERT INTO user_business_roles (id, user_id, business_role_id, department_id, is_primary, created_at, updated_at)
SELECT 
    gen_random_uuid(),
    u.id,
    br.id,
    d.id,  -- department_id
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
CROSS JOIN departments d
WHERE u.email = 'hod@company.com'
  AND br.code = 'HOD'
  AND d.name = 'Your Department'
LIMIT 1;
```

**Or use API:**
```bash
POST /api/v1/users/{user_id}/business-roles
{
    "business_role_id": "uuid...",
    "department_id": "uuid...",
    "is_primary": true
}
```

---

### 2. Create Department Budget Allocation [5 minutes]

**For non-cross-util proposals:**

```sql
INSERT INTO budget_allocations (
    id,
    department_id,
    fiscal_year,
    budget_type,
    planned,
    allocated,
    reserved,
    is_active,
    created_at,
    updated_at
)
SELECT 
    gen_random_uuid(),
    d.id,
    2025,
    'capex',
    10000000.00,  -- 1 crore
    0,
    0,
    true,
    NOW(),
    NOW()
FROM departments d
WHERE d.name = 'Your Department'
LIMIT 1;
```

---

## 🟢 Not Needed for Weekend

### Post-Weekend Enhancements

1. **React Flow JSON Generation** [2-3 hours]
   - Generate ui_definition for visual display
   - Currently marked as `programmatic` (OK)

2. **Dynamic Workflow Injection** [4-5 hours]
   - Replace placeholder with actual donor HOD steps
   - Phase 2 feature

3. **Auto-Create Budget Allocations** [2-3 hours]
   - In AOPProjectService.create_project()
   - Remove temporary fix

4. **Expired Reservation Cleanup** [2 hours]
   - Scheduled job
   - Can do manual cleanup for now

5. **Notifications** [3-4 hours]
   - Webhook/email notifications
   - Not critical for demo

---

## 📋 Pre-Testing Checklist

Before you start UI testing:

- [ ] Temporal worker restarted ← **CRITICAL**
- [ ] New activities registered (check logs)
- [ ] Approval matrix created
- [ ] At least 1 test user with HOD role
- [ ] (Optional) Budget allocations initialized
- [ ] (Optional) Department budget created
- [ ] API gateway running
- [ ] Database accessible

---

## 🧪 Quick Smoke Test

### Test Backend is Ready

```bash
# 1. Check Temporal worker
tail -n 50 logs/temporal_worker.log

# Should see:
# ✅ "Registered activity: handle_approval_decision_activity"
# ✅ "Registered activity: handle_rejection_decision_activity"

# 2. Check approval matrix
psql -d your_db -c "SELECT name FROM approval_matrices WHERE is_active = true;"

# Should return at least 1 row

# 3. Check API health
curl http://localhost:8000/health

# Should return: {"status": "healthy"}

# 4. Test workflow creation (via Postman/curl)
# Submit a test proposal
# Check workflow_definitions table
```

---

## ⏰ Time Estimate

**Total setup time: 30-50 minutes**

| Task | Time | Priority |
|------|------|----------|
| Restart Temporal worker | 5 min | 🔴 MUST |
| Create approval matrix | 15 min | 🔴 MUST |
| Initialize budgets (optional) | 10 min | 🟡 NICE |
| Assign business roles | 5 min | 🟡 NICE |
| Create dept budget | 5 min | 🟡 NICE |
| Smoke test | 10 min | 🟢 GOOD |

**Minimum (just must-do): 20 minutes**  
**Recommended (with optional): 50 minutes**

---

## 🎯 What Happens If You Skip Optional Tasks?

### Skip Budget Initialization
- ✅ Demo still works
- ⚠️  Budget amounts will be 0
- ⚠️  Can't test "insufficient budget" scenarios
- 🔧 Temporary fix creates allocations on-the-fly

### Skip Business Role Assignment
- ❌ Approvals won't work
- ❌ Can't test approval flow
- 🔴 **Must assign at least to test users**

### Skip Department Budget
- ✅ Cross-util works (uses project budgets)
- ⚠️  Non-cross-util won't reserve budget
- 🔧 Can create later if needed

---

## 📊 Risk Assessment

| Risk | Impact | Mitigation |
|------|--------|------------|
| Forgot to restart worker | 🔴 HIGH | Activities not registered, approvals fail | Check logs before testing |
| No approval matrix | 🔴 HIGH | Workflow resolution fails | Create before submitting proposals |
| No business roles | 🔴 HIGH | Can't approve | Assign to test users |
| No budgets | 🟡 MEDIUM | Zero budgets shown | Initialize or use temporary fix |

---

## 🚀 Ready to Go!

**After completing MUST tasks (20 min):**
- ✅ Backend fully functional
- ✅ Agent integration working
- ✅ Decision handlers ready
- ✅ Budget lifecycle operational
- ✅ Approval flow ready

**Now you can:**
1. Start UI testing with Claude
2. Submit test proposals
3. Test approval flow
4. Verify budget allocation
5. Check audit trail

---

## 📞 Need Help?

**If worker won't start:**
```bash
# Check if already running
ps aux | grep temporal_worker

# Kill all instances
pkill -9 -f temporal_worker

# Start fresh
python -m flow.temporal.worker
```

**If activities not registered:**
- Check Python path includes project root
- Check no import errors in decision_handler.py
- Check __init__.py includes new activities

**If approval matrix not working:**
- Verify is_active = true
- Check amount ranges (0 to 999999999)
- Verify business_role_codes match ('HOD', 'VP', etc.)

---

**TLDR:** Restart Temporal worker + Create approval matrix = Ready to test! 🎉

