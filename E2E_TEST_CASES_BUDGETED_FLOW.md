# End-to-End Test Cases - Budgeted Proposal Flow

**Date:** November 5, 2025  
**Version:** 1.0  
**Status:** Ready for Testing

---

## 🎯 Test Objectives

1. **Verify Budget Lifecycle:**
   - Draft creation reserves budget (reserved_amount)
   - Approval moves budget (reserved → allocated)
   - Rejection releases budget (reserved → 0)

2. **Verify Approval Matrix Matching:**
   - Small amounts (0-5L): HOD approval only
   - Medium amounts (5-25L): HOD → VP approval
   - Large amounts (>25L): HOD → VP → CFO approval

3. **Verify Budget Tracking:**
   - budget_allocations table updated correctly
   - aop_project_years table updated correctly
   - capex_budget_movements audit trail complete

4. **Verify Workflow Generation:**
   - Dynamic workflow names based on amount/project
   - Correct number of approval steps
   - Correct assignees at each level

---

## 📋 Pre-Test Setup

### 1. Database State Verification

Run before each test session:

```sql
-- Check current budget state
SELECT 
    p.name as project_name,
    py.fiscal_year,
    py.planned,
    py.allocated_amount,
    py.reserved_amount,
    py.actuals_till_date,
    (py.planned - py.allocated_amount - py.reserved_amount - py.actuals_till_date) as available
FROM aop_projects p
JOIN aop_project_years py ON p.id = py.project_id
WHERE p.status = 'active'
ORDER BY p.name, py.fiscal_year;
```

### 2. Approval Matrices Setup

Verify these matrices exist:

| Matrix Name | is_budgeted | Amount Range | Approval Levels |
|-------------|-------------|--------------|-----------------|
| Small Budgeted | TRUE | 0 - 500,000 (0-5L) | HOD |
| Medium Budgeted | TRUE | 500,001 - 2,500,000 (5-25L) | HOD → VP |
| Large Budgeted | TRUE | 2,500,001+ (>25L) | HOD → VP → CFO |
| Unbudgeted | FALSE | Any | HOD → VP |

```sql
-- Verify approval matrices
SELECT 
    name,
    is_budgeted,
    conditions->>'min_amount' as min_amount,
    conditions->>'max_amount' as max_amount,
    jsonb_array_length(approval_steps) as num_steps
FROM approval_matrices
WHERE is_active = true
ORDER BY is_budgeted DESC, (conditions->>'min_amount')::numeric;
```

### 3. Test User Setup

Ensure test users exist with correct roles:
- Test Requester (role: USER)
- Test HOD (role: HOD, business_role: DEPARTMENT_HEAD)
- Test VP (role: VP, business_role: VP_OPERATIONS)
- Test CFO (role: CFO, business_role: CFO)

---

## 🧪 Test Cases

### Test Suite 1: Small Budgeted Proposal (0-5L)

**Objective:** Verify HOD-only approval flow with budget lifecycle

#### Test 1.1: Create Small Budgeted Proposal (₹3L)

**Pre-conditions:**
- AOP Project "Infrastructure Upgrade" exists
- Available budget: ₹50L
- User logged in as Test Requester

**Steps:**
1. Navigate to CapEx → New Proposal
2. Fill in details:
   - Name: "WhatsApp Chatbot Integration"
   - Description: "Implement automated customer support chatbot"
   - Department: Engineering
   - Category: Budgeted
   - AOP Project: Infrastructure Upgrade
   - Amount: 3.00 Lacs
   - Priority: High
   - Justification: "Improve customer response time"

3. Click "Save as Draft"

**Expected Results:**

✅ **Proposal Created:**
- Status: "draft"
- Proposal No: Generated (e.g., "ENGG-2025-001")
- Not locked

✅ **Budget Reserved (budget_allocations):**
```sql
SELECT reserved, allocated_amount, available_budget
FROM budget_allocations
WHERE department_id = '<eng_dept_id>' 
AND aop_project_id = '<infra_project_id>'
AND fiscal_year = 2025;

-- Expected:
-- reserved: ₹3,00,000 (increased by ₹3L)
-- allocated_amount: ₹0 (no change)
-- available_budget: ₹47,00,000 (decreased by ₹3L)
```

✅ **Budget Reserved (aop_project_years):**
```sql
SELECT reserved_amount, allocated_amount, 
       (planned - allocated_amount - reserved_amount - actuals_till_date) as available
FROM aop_project_years
WHERE project_id = '<infra_project_id>'
AND fiscal_year = 2025;

-- Expected:
-- reserved_amount: ₹3,00,000 (increased by ₹3L)
-- allocated_amount: ₹0 (no change)
-- available: ₹47,00,000 (decreased by ₹3L)
```

✅ **Audit Trail:**
```sql
SELECT movement_type, amount, currency, 
       before_reserved, after_reserved,
       before_allocated, after_allocated,
       reason
FROM capex_budget_movements
WHERE proposal_id = '<proposal_id>'
ORDER BY performed_at DESC;

-- Expected:
-- movement_type: 'create'
-- amount: 3.00
-- currency: 'Lacs'
-- before_reserved: 0
-- after_reserved: ₹3,00,000
-- before_allocated: 0
-- after_allocated: 0
-- reason: "Proposal created as draft - budget reserved by..."
```

**Test Duration:** ~2 minutes  
**Priority:** P0 (Critical)

---

#### Test 1.2: Submit Small Budgeted Proposal

**Pre-conditions:**
- Test 1.1 completed successfully
- Proposal in "draft" status

**Steps:**
1. Open the draft proposal
2. Click "Submit for Approval"
3. Add notes: "Urgent - needed for Q1 launch"
4. Click "Submit"

**Expected Results:**

✅ **Proposal Submitted:**
- Status: "pending_approval"
- Locked: true
- Workflow created

✅ **Budget State (No Change):**
```sql
-- Budget should remain in reserved state
-- reserved_amount: ₹3,00,000 (no change)
-- allocated_amount: ₹0 (no change)
```

✅ **Workflow Created:**
```sql
SELECT wr.id, wr.status, wd.name,
       jsonb_array_length(wd.definition->'steps') as num_steps
FROM workflow_runs wr
JOIN workflow_definitions wd ON wr.workflow_definition_id = wd.id
WHERE wr.entity_id = '<proposal_id>';

-- Expected:
-- status: 'running'
-- name: 'Infrastructure Upgrade - WhatsApp Chatbot Integration - ₹3.0L Approval'
-- num_steps: 2 (Trigger + HOD Approval)
```

✅ **Approval Steps:**
```sql
SELECT name, step_type, status, 
       config->>'assignment_type' as assignment_type,
       config->>'level' as level
FROM step_runs
WHERE workflow_run_id = '<workflow_run_id>'
ORDER BY created_at;

-- Expected:
-- Step 1: "Trigger: Submit Proposal", type: "trigger", status: "completed"
-- Step 2: "HOD Approval", type: "approval", status: "pending", level: "1"
```

**Test Duration:** ~2 minutes  
**Priority:** P0 (Critical)

---

#### Test 1.3: HOD Approves Small Proposal

**Pre-conditions:**
- Test 1.2 completed successfully
- User logged in as Test HOD

**Steps:**
1. Navigate to Approvals → My Approvals
2. Find "WhatsApp Chatbot Integration" proposal
3. Review proposal details
4. Click "Approve"
5. Add comment: "Approved - good ROI"
6. Click "Confirm"

**Expected Results:**

✅ **Proposal Approved:**
- Status: "approved"
- Locked: false (viewable)

✅ **Budget Finalized (budget_allocations):**
```sql
SELECT reserved, allocated_amount, available_budget
FROM budget_allocations
WHERE department_id = '<eng_dept_id>' 
AND aop_project_id = '<infra_project_id>'
AND fiscal_year = 2025;

-- Expected:
-- reserved: ₹0 (decreased by ₹3L - released)
-- allocated_amount: ₹3,00,000 (increased by ₹3L - finalized)
-- available_budget: ₹47,00,000 (no change - just moved buckets)
```

✅ **Budget Finalized (aop_project_years):**
```sql
SELECT reserved_amount, allocated_amount,
       (planned - allocated_amount - reserved_amount - actuals_till_date) as available
FROM aop_project_years
WHERE project_id = '<infra_project_id>'
AND fiscal_year = 2025;

-- Expected:
-- reserved_amount: ₹0 (decreased by ₹3L)
-- allocated_amount: ₹3,00,000 (increased by ₹3L)
-- available: ₹47,00,000 (no change)
```

✅ **Audit Trail:**
```sql
SELECT movement_type, amount, reason
FROM capex_budget_movements
WHERE proposal_id = '<proposal_id>'
ORDER BY performed_at DESC
LIMIT 1;

-- Expected:
-- movement_type: 'approve'
-- amount: 3.00
-- reason: "Proposal approved - budget finalized from reserved to allocated"
```

✅ **Workflow Completed:**
```sql
SELECT status, completed_at
FROM workflow_runs
WHERE entity_id = '<proposal_id>';

-- Expected:
-- status: 'approved'
-- completed_at: <timestamp>
```

**Test Duration:** ~2 minutes  
**Priority:** P0 (Critical)

---

### Test Suite 2: Medium Budgeted Proposal (5-25L)

**Objective:** Verify HOD → VP approval flow with budget lifecycle

#### Test 2.1: Create Medium Budgeted Proposal (₹10L)

**Pre-conditions:**
- Available budget: ₹47L (after Test 1.3)
- User logged in as Test Requester

**Steps:**
1. Create new proposal:
   - Name: "Server Migration to AWS"
   - Amount: 10.00 Lacs
   - Category: Budgeted
   - AOP Project: Infrastructure Upgrade

2. Save as Draft

**Expected Results:**

✅ **Budget Reserved:**
```sql
-- reserved_amount: ₹10,00,000 (new reservation)
-- available: ₹37,00,000 (₹47L - ₹10L)
```

**Test Duration:** ~2 minutes

---

#### Test 2.2: Submit and Verify Two-Level Approval

**Steps:**
1. Submit proposal for approval

**Expected Results:**

✅ **Workflow with 2 Approval Steps:**
```sql
SELECT name, level
FROM step_runs
WHERE workflow_run_id = '<workflow_run_id>'
AND step_type = 'approval'
ORDER BY created_at;

-- Expected:
-- Step 1: "HOD Approval", level: "1"
-- Step 2: "VP Approval", level: "2"
```

**Test Duration:** ~1 minute

---

#### Test 2.3: HOD Approves → VP Pending

**Steps:**
1. Login as Test HOD
2. Approve "Server Migration to AWS"

**Expected Results:**

✅ **Proposal Still Pending:**
- Status: "pending_approval" (not yet approved)

✅ **Budget Still Reserved:**
```sql
-- reserved_amount: ₹10,00,000 (no change yet)
-- allocated_amount: ₹3,00,000 (from Test 1, no change)
```

✅ **Next Step Activated:**
```sql
SELECT name, status
FROM step_runs
WHERE workflow_run_id = '<workflow_run_id>'
ORDER BY created_at;

-- Expected:
-- HOD Approval: 'completed'
-- VP Approval: 'pending'
```

**Test Duration:** ~2 minutes

---

#### Test 2.4: VP Approves → Proposal Finalized

**Steps:**
1. Login as Test VP
2. Approve "Server Migration to AWS"

**Expected Results:**

✅ **Proposal Approved:**
- Status: "approved"

✅ **Budget Finalized:**
```sql
-- reserved_amount: ₹0 (all released)
-- allocated_amount: ₹13,00,000 (₹3L + ₹10L)
-- available: ₹37,00,000 (₹50L - ₹13L)
```

**Test Duration:** ~2 minutes  
**Total Suite Duration:** ~9 minutes

---

### Test Suite 3: Large Budgeted Proposal (>25L)

**Objective:** Verify HOD → VP → CFO approval flow

#### Test 3.1: Create Large Budgeted Proposal (₹50L)

**Pre-conditions:**
- Available budget: ₹37L (after Test 2.4)
- User logged in as Test Requester

**Steps:**
1. Create new proposal:
   - Name: "Data Center Expansion"
   - Amount: 50.00 Lacs
   - Category: Budgeted
   - AOP Project: Infrastructure Upgrade (if sufficient budget)

**Expected Results:**

❌ **Validation Error (if budget insufficient):**
- Error: "Amount exceeds available AOP budget"
- Available: ₹37L, Requested: ₹50L

**Alternative:** Create with ₹30L to stay within budget

**Test Duration:** ~2 minutes

---

#### Test 3.2: Verify Three-Level Approval (₹30L)

**Steps:**
1. Create proposal with ₹30L
2. Submit for approval

**Expected Results:**

✅ **Workflow with 3 Approval Steps:**
```sql
SELECT name, level
FROM step_runs
WHERE workflow_run_id = '<workflow_run_id>'
AND step_type = 'approval'
ORDER BY created_at;

-- Expected:
-- Step 1: "HOD Approval", level: "1"
-- Step 2: "VP Approval", level: "2"
-- Step 3: "CFO Approval", level: "3"
```

**Test Duration:** ~1 minute

---

#### Test 3.3: Sequential Approval Flow

**Steps:**
1. HOD approves → VP step activates
2. VP approves → CFO step activates
3. CFO approves → Proposal finalized

**Expected Results After Each Step:**

After HOD Approval:
```sql
-- Proposal: pending_approval
-- Budget: reserved_amount = ₹30,00,000
-- Next Step: VP Approval (pending)
```

After VP Approval:
```sql
-- Proposal: pending_approval
-- Budget: reserved_amount = ₹30,00,000
-- Next Step: CFO Approval (pending)
```

After CFO Approval:
```sql
-- Proposal: approved
-- Budget: reserved_amount = ₹0
-- Budget: allocated_amount = ₹43,00,000 (₹3L + ₹10L + ₹30L)
-- Available: ₹7,00,000 (₹50L - ₹43L)
```

**Test Duration:** ~6 minutes  
**Total Suite Duration:** ~9 minutes

---

### Test Suite 4: Rejection Flow

**Objective:** Verify budget release on rejection

#### Test 4.1: HOD Rejects at First Level

**Pre-conditions:**
- Create small proposal (₹2L)
- Submit for approval

**Steps:**
1. Login as Test HOD
2. Find proposal in "My Approvals"
3. Click "Reject"
4. Add reason: "Out of scope for this quarter"
5. Confirm rejection

**Expected Results:**

✅ **Proposal Rejected:**
- Status: "rejected"
- Locked: false

✅ **Budget Released:**
```sql
-- reserved_amount: ₹0 (decreased by ₹2L)
-- allocated_amount: ₹43,00,000 (no change)
-- available: ₹9,00,000 (₹7L + ₹2L = ₹9L)
```

✅ **Audit Trail:**
```sql
SELECT movement_type, reason
FROM capex_budget_movements
WHERE proposal_id = '<proposal_id>'
ORDER BY performed_at DESC
LIMIT 1;

-- Expected:
-- movement_type: 'reject'
-- reason: "Proposal rejected"
```

**Test Duration:** ~3 minutes

---

#### Test 4.2: VP Rejects at Second Level

**Pre-conditions:**
- Create medium proposal (₹5L)
- Submit for approval
- HOD approves

**Steps:**
1. Login as Test VP
2. Reject the proposal
3. Add reason: "Need more details on ROI"

**Expected Results:**

✅ **Budget Released:**
- reserved_amount decreased by ₹5L
- available increased by ₹5L

✅ **Workflow Stopped:**
- No CFO step created (rejected before reaching)

**Test Duration:** ~4 minutes  
**Total Suite Duration:** ~7 minutes

---

### Test Suite 5: Edge Cases

#### Test 5.1: Draft Deletion

**Steps:**
1. Create draft proposal (₹1L)
2. Verify budget reserved
3. Delete draft

**Expected Results:**

✅ **Budget Released:**
- reserved_amount decreased by ₹1L
- Audit trail shows movement_type='delete'

**Test Duration:** ~2 minutes

---

#### Test 5.2: Draft Update (Amount Change)

**Steps:**
1. Create draft (₹3L)
2. Edit and change to ₹5L
3. Save

**Expected Results:**

✅ **Budget Adjusted:**
```sql
-- reserved_amount increased by ₹2L (₹5L - ₹3L)
-- available decreased by ₹2L
```

**Test Duration:** ~2 minutes

---

#### Test 5.3: Multiple Concurrent Proposals

**Steps:**
1. Create 3 draft proposals simultaneously:
   - Proposal A: ₹2L
   - Proposal B: ₹3L
   - Proposal C: ₹2L

**Expected Results:**

✅ **Cumulative Reservation:**
```sql
-- reserved_amount: ₹7,00,000 (₹2L + ₹3L + ₹2L)
-- All 3 proposals reserve budget independently
```

**Test Duration:** ~3 minutes

---

#### Test 5.4: Budget Exhaustion

**Steps:**
1. Note current available budget (e.g., ₹5L)
2. Try to create proposal for ₹10L

**Expected Results:**

❌ **Validation Error:**
- Error: "Amount exceeds available AOP budget"
- Proposal not created
- No budget reservation

**Test Duration:** ~1 minute  
**Total Suite Duration:** ~8 minutes

---

## 📊 Test Summary

| Test Suite | Duration | Priority | Pass Criteria |
|------------|----------|----------|---------------|
| Suite 1: Small Proposal (0-5L) | ~6 min | P0 | All budget transitions correct, HOD approval works |
| Suite 2: Medium Proposal (5-25L) | ~9 min | P0 | Two-level approval works, budget finalized correctly |
| Suite 3: Large Proposal (>25L) | ~9 min | P1 | Three-level approval works, sequential flow correct |
| Suite 4: Rejection Flow | ~7 min | P0 | Budget released on rejection at any level |
| Suite 5: Edge Cases | ~8 min | P1 | Draft operations, concurrent proposals, exhaustion |

**Total Test Duration:** ~39 minutes  
**Critical Path (P0 only):** ~22 minutes

---

## ✅ Success Criteria

### Budget Lifecycle
- [ ] Draft creation reserves budget (reserved_amount)
- [ ] Submission keeps budget reserved (no change)
- [ ] Approval moves budget (reserved → allocated)
- [ ] Rejection releases budget (reserved → 0)
- [ ] Draft deletion releases budget
- [ ] Draft update adjusts budget reservation

### Approval Matrix
- [ ] Small amounts (0-5L) match HOD-only matrix
- [ ] Medium amounts (5-25L) match HOD → VP matrix
- [ ] Large amounts (>25L) match HOD → VP → CFO matrix
- [ ] Dynamic workflow names generated correctly

### Data Integrity
- [ ] budget_allocations updated correctly
- [ ] aop_project_years updated correctly
- [ ] capex_budget_movements audit trail complete
- [ ] No negative amounts in any table
- [ ] Available budget calculation always correct

### User Experience
- [ ] Proposals lock on submission
- [ ] Approvers see correct proposals in "My Approvals"
- [ ] Status updates reflect workflow progress
- [ ] Budget display accurate at all times

---

## 🐛 Known Issues / Workarounds

### Issue: Temporal Workflow Not Starting
**Symptom:** Proposal stuck in "draft" after submission  
**Debug:**
```sql
SELECT status, lock_timeout, workflow_state
FROM capex_proposals
WHERE id = '<proposal_id>';
```
**Fix:** Check Temporal worker is running

### Issue: Budget Not Reserved
**Symptom:** Draft created but budget unchanged  
**Debug:**
```sql
-- Check if budget allocation exists
SELECT * FROM budget_allocations
WHERE department_id = '<dept_id>'
AND fiscal_year = 2025;
```
**Fix:** Ensure AOP upload created budget allocations

---

## 📝 Test Execution Log Template

```
Test Session: YYYY-MM-DD HH:MM
Tester: [Name]
Environment: [Dev/Staging/Prod]
Database: [Fresh/With Data]

┌─────────────┬────────┬─────────┬──────────────────────┐
│ Test ID     │ Result │ Duration│ Notes                │
├─────────────┼────────┼─────────┼──────────────────────┤
│ Test 1.1    │ ✅ PASS │ 2 min   │                      │
│ Test 1.2    │ ✅ PASS │ 2 min   │                      │
│ Test 1.3    │ ✅ PASS │ 2 min   │                      │
│ Test 2.1    │ ✅ PASS │ 2 min   │                      │
│ ...         │        │         │                      │
└─────────────┴────────┴─────────┴──────────────────────┘

TOTAL: X/Y tests passed
Issues Found: [List any bugs]
```

---

**Last Updated:** November 5, 2025  
**Next Review:** After first test execution  
**Maintained By:** Dev Team

