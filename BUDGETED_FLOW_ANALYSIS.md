# Budgeted Proposal Flow Analysis

**Date:** November 5, 2025  
**Status:** ✅ Verification Complete - 1 Critical Bug Found

---

## 🚨 VERIFICATION SUMMARY

| Issue # | Area | Status | Severity | Action Required |
|---------|------|--------|----------|-----------------|
| #1 | Budget Validation | ✅ **FIXED** | High | None (commit 25e53691) |
| #2 | Budget Field Mapping | 🚨 **CRITICAL BUG** | **Critical** | **Fix `reserved_amount` usage** |
| #3 | Matrix Matching | ✅ **VERIFIED** | Medium | None |
| #4 | Workflow Generation | ❓ **NEEDS TESTING** | Medium | Test with various amounts |
| #5 | Budget Finalization | ❓ **NEEDS VERIFICATION** | High | Test approval flow |

**Critical Finding:**  
🚨 Draft proposals are updating `allocated_amount` instead of `reserved_amount`!  
See **BUDGETED_FLOW_VERIFICATION.md** for detailed analysis and fix plan.

---

## Flow Comparison

### Unbudgeted Flow (Working ✅)
```
1. Create Proposal
   - category: "unbudgeted"
   - aop_project_id: null
   - No budget checks

2. Submit Proposal
   - Matches "Unbudgeted" approval matrix
   - Creates workflow with standard approval steps
   - No budget reservation needed

3. Approval Flow
   - Standard approval steps
   - No budget transfers
   - Simple approve/reject
```

### Budgeted Flow (To Analyze)
```
1. Create Proposal
   - category: "budgeted"
   - aop_project_id: required
   - Budget validation: amount <= available budget
   - Budget reservation: reserves amount in aop_project_years

2. Submit Proposal
   - Matches amount-based approval matrix:
     • 0-5L → "Budgeted Small"
     • 5L-10L → "Budgeted - Between 5L and 10L"
     • 10L-15L → "Budgeted - Between 10L and 15L"
     • 15L-20L → "Budgeted 15 to 20L"
     • > 20L → "Budgeted - Greater than 20L"
   - Creates workflow with approval steps
   - Budget already reserved (from draft creation)

3. Approval Flow
   - Standard approval steps
   - On final approval: reserved → allocated
   - On rejection: reserved → released
```

## Key Differences

| Aspect | Unbudgeted | Budgeted |
|--------|------------|----------|
| AOP Project | Not required | Required |
| Budget Check | None | Validates available budget |
| Budget Reservation | None | Reserves on draft creation |
| Approval Matrix | Single "Unbudgeted" matrix | Amount-based matrices (5) |
| Approval Steps | Standard | May vary by amount |
| On Approval | Simple status update | Budget: reserved → allocated |
| On Rejection | Simple status update | Budget: reserved → released |

## Areas to Check

### 1. Budget Validation During Creation ✅ FIXED

**Status:** ✅ **RESOLVED** (Commit 25e53691)

```python
# File: proposal_service.py (line 769)
# ✅ NOW CORRECTLY USES available_amount property
available_budget = aop_year.available_amount
# = planned - allocated_amount - reserved_amount - actuals_till_date
```

**Verification:**
- ✅ Now using correct available budget calculation
- ✅ Uses `available_amount` from `aop_project_years`
- ✅ Accounts for budget reserved by draft proposals

### 2. Budget Reservation During Draft Creation 🚨 CRITICAL BUG

**Status:** 🚨 **BROKEN - WRONG FIELD UPDATED**

```python
# File: proposal_service.py (lines 307, 354)
# ❌ CURRENT (WRONG):
budget_allocation.allocated_amount += absolute_amount  # Should be reserved!
project_year.allocated_amount += absolute_amount       # Should be reserved!

# ✅ SHOULD BE:
budget_allocation.reserved_amount += absolute_amount   # For drafts
project_year.reserved_amount += absolute_amount        # For drafts
```

**Critical Issues Found:**
- 🚨 Budget is updating `allocated_amount` instead of `reserved_amount`
- 🚨 Semantic confusion: `allocated` = approved, `reserved` = drafts/pending
- 🚨 May cause double-counting when proposals are approved
- ✅ Multiple drafts do accumulate (but in wrong field)

**See:** `BUDGETED_FLOW_VERIFICATION.md` for detailed analysis and fix plan

### 3. Approval Matrix Matching ✅ VERIFIED

**Status:** ✅ **WORKING CORRECTLY**

```python
# File: capex_workflow_resolution_service.py (lines 248-258)
proposal_conditions = {
    "amount": float(amount_in_rupees),  # ✅ Uses absolute rupees
    "is_budgeted": (proposal.category == 'budgeted'),
}

# File: approval_matrix_repository.py (line 177)
# ✅ Checks is_budgeted first (optimization)
if required_is_budgeted is not None:
    if matrix.is_budgeted != required_is_budgeted:
        return False
```

**Verification:**
- ✅ Amount conversion working correctly (Lacs → Rupees)
- ✅ Matrix conditions use absolute rupees
- ✅ is_budgeted check happens first (optimization)

### 4. Workflow Step Generation ❓ NEEDS TESTING

**Status:** ❓ **NOT YET TESTED**

```python
# File: capex_workflow_resolution_service.py
# ✅ Code exists to generate approval steps based on matrix
# Uses TriggerStepConfig and ApprovalStepConfig
```

**Need to Verify:**
- ❓ Are multiple matrices configured in DB for different amounts?
- ❓ Are approval steps being generated correctly?
- ❓ Are approver assignments working?

**Testing Required:** Create proposals of different amounts (₹3L, ₹10L, ₹50L) and verify workflow steps

### 5. Budget Finalization on Approval ❓ NEEDS VERIFICATION

**Status:** ❓ **NOT YET VERIFIED**

```python
# Expected behavior on final approval:
# 1. reserved_amount → allocated_amount
# 2. reserved_amount = 0
# 3. Create budget movement record
```

**Need to Verify:**
- ❓ Is this handled by Temporal activity or lifecycle handler?
- ❓ Does it move from reserved → allocated correctly?
- ❓ Are budget movements being created?

**Testing Required:** Submit and approve a proposal, check:
- `aop_project_years.reserved_amount` (should decrease)
- `aop_project_years.allocated_amount` (should increase)
- `capex_budget_movements` (should have approval record)

## Testing Steps for Budgeted Flow

### Test 1: Small Budgeted Proposal (0-5L)
```bash
# 1. Create budgeted proposal
POST /api/v1/playbooks/capex/proposals
{
  "name": "Small Budget Test",
  "amount": 3,
  "currency": "LACS",
  "category": "budgeted",
  "aop_project_id": "..."
}

# Check:
□ Budget validation passes
□ aop_project_years.reserved_amount += 3 Lacs
□ aop_project_years.available_amount -= 3 Lacs

# 2. Submit proposal
POST /api/v1/playbooks/capex/proposals/{id}/submit

# Check:
□ Matches "Budgeted Small - 0 to 5L" matrix
□ Workflow created
□ Correct approval steps (e.g., HOD only)

# 3. Get approval list
GET /api/v1/playbooks/capex/approvals/search?my_approvals=true

# Check:
□ Proposal appears in list
□ workflow.workflow_run_id present
□ workflow.current_step_id present

# 4. Approve
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/approve

# Check:
□ Signal sent successfully
□ Activity updates proposal.status
□ Budget: reserved → allocated
□ Budget movement created
```

### Test 2: Large Budgeted Proposal (> 20L)
```bash
# Same as above but with amount: 25 Lacs
# Should match "Budgeted - Greater than 20L" matrix
# May have more approval levels (HOD → VP → CFO)
```

### Test 3: Insufficient Budget
```bash
# Create proposal with amount > available budget
# Should fail validation
# Should suggest cross-utilization
```

## Investigation Needed

Run these commands to check current state:

```sql
-- Check approval matrices for budgeted
SELECT name, priority, conditions, approval_levels
FROM approval_matrices
WHERE conditions->>'is_budgeted' = 'true'
ORDER BY priority;

-- Check if budgeted proposals exist
SELECT id, proposal_no, category, amount, aop_project_id, status
FROM capex_proposals
WHERE category = 'budgeted'
LIMIT 5;

-- Check budget reservation
SELECT p.proposal_no, p.amount, py.reserved_amount, py.allocated_amount, py.available_amount
FROM capex_proposals p
JOIN aop_project_years py ON p.aop_project_id = py.aop_project_id
WHERE p.category = 'budgeted';
```

Please test and let me know what you find!
