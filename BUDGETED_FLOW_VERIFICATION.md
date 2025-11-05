# Budgeted Flow - Complete Verification Report

**Date:** November 5, 2025  
**Status:** 🚨 CRITICAL BUGS FOUND

---

## Executive Summary

✅ **Issue #1: FIXED** - Budget validation now uses correct `available_amount`  
🚨 **Issue #2: CRITICAL BUG** - Wrong field updated on draft creation  
✅ **Issue #3: VERIFIED** - Approval matrix matching works correctly  
❓ **Issue #4: NEEDS TESTING** - Workflow step generation  
❓ **Issue #5: NEEDS VERIFICATION** - Budget finalization on approval  

---

## Issue #1: Budget Validation ✅ FIXED

### Status: ✅ RESOLVED

**Problem (Was):**
```python
available_budget = aop_project.total_allocated - aop_project.total_current_plan
❌ Doesn't account for reserved_amount (drafts)
❌ Doesn't account for allocated_amount (approved)
```

**Solution (Now):**
```python
# File: proposal_service.py, line 769
available_budget = aop_year.available_amount
# = planned - allocated_amount - reserved_amount - actuals_till_date
✅ Correctly uses AOPProjectYear.available_amount property
```

**Fixed In:** Commit 25e53691  
**Files Changed:**
- `core_platform/services/finance/capex/proposal/proposal_service.py`
- `api_gateway/mappers/finance/capex/aop_mapper.py`

---

## Issue #2: Budget Field Mapping 🚨 CRITICAL BUG

### Status: 🚨 **BROKEN - CRITICAL BUG**

### The Problem

**Current Implementation:**
```python
# File: proposal_service.py, line 307
budget_allocation.allocated_amount += absolute_amount  # ❌ WRONG FIELD!

# File: proposal_service.py, line 354
project_year.allocated_amount += absolute_amount  # ❌ WRONG FIELD!
```

**Semantic Meaning According to Entity:**
```python
# File: aop_project.py, line 251-258
@property
def available_amount(self) -> Decimal:
    """Calculate available budget for new proposals: 
       planned - allocated - reserved - actuals"""
    return (
        Decimal(str(self.planned or 0))
        - Decimal(str(self.allocated_amount or 0))    # ← Approved proposals
        - Decimal(str(self.reserved_amount or 0))     # ← Drafts + Pending
        - Decimal(str(self.actuals_till_date or 0))   # ← Actual spending
    )
```

### Expected Field Usage

| Proposal Status | Should Update | Currently Updates | Bug? |
|-----------------|---------------|-------------------|------|
| **Draft Created** | `reserved_amount` | `allocated_amount` | 🚨 **YES** |
| **Submitted (Pending)** | `reserved_amount` | `allocated_amount` | 🚨 **YES** |
| **Approved** | `allocated_amount` (from reserved) | ❓ Unknown | ❓ **NEEDS CHECK** |
| **Rejected** | Release `reserved_amount` | ❓ Unknown | ❓ **NEEDS CHECK** |

### Impact

**Current Behavior (WRONG):**
```
Draft Created:
  allocated_amount: 0 → ₹3L     ❌ Should be reserved_amount!
  reserved_amount: 0 → 0        ❌ Should be ₹3L!
  available: ₹50L → ₹47L        ✅ Correct (because allocated is subtracted)

Approved:
  allocated_amount: ₹3L → ???   ❓ Does it add again? Double-count?
  reserved_amount: 0 → 0        ❌ Should release!
```

**Expected Behavior (CORRECT):**
```
Draft Created:
  allocated_amount: 0 → 0       ✅ No change
  reserved_amount: 0 → ₹3L      ✅ Reserve for draft
  available: ₹50L → ₹47L        ✅ Correct

Approved:
  allocated_amount: 0 → ₹3L     ✅ Finalize allocation
  reserved_amount: ₹3L → 0      ✅ Release reservation
  available: ₹47L → ₹47L        ✅ No change
```

### Root Cause

**Incorrect Method Name & Logic:**
```python
# File: proposal_service.py, line 212
async def _update_budget_allocation_on_proposal_creation(
    ...
) -> None:
    """
    Update budget tracking when a proposal is created - increases allocated_amount.
    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    ❌ DOCSTRING IS WRONG! Should say "increases reserved_amount"
    
    Updates TWO places:
    1. budget_allocations table (for cross-util visibility)
    2. aop_project_years table (for project budget display)
    """
    
    # Line 307 - WRONG FIELD!
    budget_allocation.allocated_amount += absolute_amount
    
    # Line 354 - WRONG FIELD!
    project_year.allocated_amount += absolute_amount
```

### Fix Required

**STEP 1: Fix Draft Creation**
```python
# Change line 307:
budget_allocation.allocated_amount += absolute_amount  # ❌ OLD
budget_allocation.reserved_amount += absolute_amount   # ✅ NEW

# Change line 354:
project_year.allocated_amount += absolute_amount  # ❌ OLD
project_year.reserved_amount += absolute_amount   # ✅ NEW
```

**STEP 2: Fix Draft Update**
```python
# File: proposal_service.py, line 549
# Need to check: _update_budget_on_proposal_update()
# Should update reserved_amount, not allocated_amount
```

**STEP 3: Add Approval Handler**
```python
# When proposal approved, need to:
1. Decrease reserved_amount by proposal.amount
2. Increase allocated_amount by proposal.amount
3. No change to available_amount (just moving buckets)
```

**STEP 4: Add Rejection Handler**
```python
# When proposal rejected, need to:
1. Decrease reserved_amount by proposal.amount
2. Increase available_amount (budget released)
```

### Files to Fix

1. `core_platform/services/finance/capex/proposal/proposal_service.py`
   - Line 212: Rename method to `_reserve_budget_on_proposal_creation`
   - Line 225: Fix docstring
   - Line 307: Change to `reserved_amount`
   - Line 354: Change to `reserved_amount`
   - Line 549: Check `_update_budget_on_proposal_update` - should update `reserved`

2. `flow/temporal/activities/workflow_persistence.py` (or similar)
   - Add handler for approval: move from `reserved` to `allocated`
   - Add handler for rejection: release from `reserved`

3. `docs/testing/DRAFT_PROPOSAL_VERIFICATION.md`
   - Update flow diagram (lines 240-266)
   - Change terminology from "allocated" to "reserved" for drafts

---

## Issue #3: Approval Matrix Matching ✅ VERIFIED

### Status: ✅ WORKING CORRECTLY

**Code Verified:**
```python
# File: capex_workflow_resolution_service.py, line 248-258
proposal_conditions = {
    "amount": float(amount_in_rupees),  # ✅ Uses absolute rupees
    "is_budgeted": (proposal.category == 'budgeted'),
}

# File: approval_matrix_repository.py, line 177
# ✅ Checks is_budgeted first (optimization)
if required_is_budgeted is not None:
    if matrix.is_budgeted != required_is_budgeted:
        return False
```

**Unit Conversion:**
```python
# File: capex_workflow_resolution_service.py, line 200-209
def _convert_to_absolute_rupees(self, amount: Decimal, currency: str) -> Decimal:
    if currency == 'Crores':
        return amount * Decimal('10000000')  # 1 Cr = 1,00,00,000
    elif currency == 'Lacs':
        return amount * Decimal('100000')    # 1 Lac = 1,00,000
    else:
        return amount  # Already in absolute rupees
```

✅ All working correctly!

---

## Issue #4: Workflow Step Generation ❓ NEEDS TESTING

### Status: ❓ NOT YET TESTED

**Code Exists:**
```python
# File: capex_workflow_resolution_service.py
# Generates approval steps based on matched matrix
# Uses TriggerStepConfig and ApprovalStepConfig
```

**Need to Verify:**
1. □ Are multiple approval matrices configured in DB?
   - Small amounts (0-5L): HOD only
   - Medium amounts (5-25L): HOD → VP
   - Large amounts (>25L): HOD → VP → CFO

2. □ Are approval steps being generated correctly?
   - Check workflow definition JSON
   - Verify assignee resolution

3. □ Are different approval levels working?
   - Test with ₹3L proposal (should be HOD only)
   - Test with ₹10L proposal (should be HOD → VP)
   - Test with ₹50L proposal (should be HOD → VP → CFO)

**Testing Required:** Create proposals of different amounts and verify workflow.

---

## Issue #5: Budget Finalization on Approval ❓ NEEDS VERIFICATION

### Status: ❓ NOT YET VERIFIED

**Expected Logic:**
```python
# When final approval step completes:
1. Decrease reserved_amount by proposal.amount
2. Increase allocated_amount by proposal.amount
3. Update proposal.status = 'approved'
4. Create budget movement record (type='approve')
```

**Files to Check:**
1. `flow/temporal/activities/workflow_persistence.py`
   - `record_step_completed()` activity
   - Should call entity lifecycle handler

2. `core_platform/services/finance/capex/workflow/capex_workflow_lifecycle_handler.py`
   - `on_workflow_completed()` method
   - Should update budget fields

**Need to Verify:**
1. □ Is there a handler for workflow completion?
2. □ Does it update budget tables correctly?
3. □ Does it move from reserved → allocated?
4. □ Does it create budget movement records?

**Testing Required:** Submit and approve a proposal, check budget tables.

---

## Testing Priority

### Priority 1: 🚨 CRITICAL (Fix Immediately)

**Issue #2: Budget Field Mapping**
- **Impact:** HIGH - Wrong field updated, semantic confusion
- **Effort:** MEDIUM - Need to change multiple files
- **Risk:** LOW - Clear fix, good test coverage possible
- **Action:** Fix `reserved_amount` vs `allocated_amount` mapping

### Priority 2: ❓ UNKNOWN (Verify Next)

**Issue #5: Budget Finalization**
- **Impact:** HIGH - Must work for approval flow
- **Effort:** MEDIUM - Need to verify or implement handler
- **Risk:** MEDIUM - May already be implemented
- **Action:** Test end-to-end approval flow

**Issue #4: Workflow Generation**
- **Impact:** MEDIUM - Affects user experience
- **Effort:** LOW - Just testing, code exists
- **Risk:** LOW - Isolated to workflow service
- **Action:** Test with different proposal amounts

---

## Recommended Fix Order

1. **Fix Issue #2 First** (Budget field mapping)
   - Most critical
   - Blocks accurate testing of other issues
   - Clear fix path

2. **Test Issue #5** (Budget finalization on approval)
   - After fixing #2, test complete flow
   - Identify any gaps in approval handler

3. **Test Issue #4** (Workflow generation)
   - Lowest priority
   - Can test independently
   - Affects UX, not data integrity

---

## Summary Table

| Issue | Status | Severity | Effort | Priority |
|-------|--------|----------|--------|----------|
| #1 Budget Validation | ✅ FIXED | High | Done | N/A |
| #2 Budget Field Mapping | 🚨 **BROKEN** | **Critical** | **Medium** | **P0** |
| #3 Matrix Matching | ✅ VERIFIED | Medium | Done | N/A |
| #4 Workflow Generation | ❓ UNKNOWN | Medium | Low | P2 |
| #5 Budget Finalization | ❓ UNKNOWN | High | Medium | P1 |

---

**Next Steps:**
1. Fix Issue #2 (Budget field mapping) - **PRIORITY 0**
2. Test complete budgeted flow end-to-end
3. Verify Issues #4 and #5

**Last Updated:** November 5, 2025
