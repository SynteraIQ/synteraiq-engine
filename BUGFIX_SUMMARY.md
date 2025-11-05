# Critical Bug Fix Summary - Reserved vs Allocated Amount

**Date:** November 5, 2025  
**Branch:** feature/typed-workflow-steps  
**Commit:** f366cf7b  
**Status:** ✅ FIXED

---

## 🚨 The Problem

Draft proposals were incorrectly updating `allocated_amount` instead of `reserved_amount`, causing semantic confusion and potential double-counting.

### Semantic Definitions

From `AOPProjectYear.available_amount` property:

```python
available_amount = (
    planned 
    - allocated_amount    # ← Approved/finalized proposals
    - reserved_amount     # ← Drafts + Pending proposals  
    - actuals_till_date   # ← Actual spending
)
```

### Wrong Behavior (Before Fix)

```
Draft Created:
  allocated_amount: 0 → ₹3L     ❌ Wrong field!
  reserved_amount: 0 → 0        ❌ Should be ₹3L!
  available: ₹50L → ₹47L        ✅ Works (but for wrong reason)

Proposal Approved:
  allocated_amount: ₹3L → ???   ❓ Risk of double-counting!
  reserved_amount: 0 → 0        ❌ Should release ₹3L!
```

### Correct Behavior (After Fix)

```
Draft Created:
  allocated_amount: 0 → 0       ✅ No change
  reserved_amount: 0 → ₹3L      ✅ Reserve budget
  available: ₹50L → ₹47L        ✅ Correct

Proposal Approved:
  allocated_amount: 0 → ₹3L     ✅ Finalize allocation
  reserved_amount: ₹3L → 0      ✅ Release reservation
  available: ₹47L → ₹47L        ✅ No change (just moving buckets)
```

---

## 🔧 What Was Fixed

### 1. Draft Creation Method

**File:** `proposal_service.py`  
**Lines:** 212-366

```python
# ❌ OLD METHOD NAME:
async def _update_budget_allocation_on_proposal_creation(...)

# ✅ NEW METHOD NAME:
async def _reserve_budget_on_proposal_creation(...)

# ❌ OLD LOGIC (Line 307):
budget_allocation.allocated_amount += absolute_amount

# ✅ NEW LOGIC (Line 318):
budget_allocation.reserved += absolute_amount

# ❌ OLD LOGIC (Line 354):
project_year.allocated_amount += absolute_amount

# ✅ NEW LOGIC (Line 366):
project_year.reserved_amount += absolute_amount
```

**Changes:**
- ✅ Renamed method to clarify it reserves, not allocates
- ✅ Updated both `budget_allocations` and `aop_project_years` tables
- ✅ Enhanced docstring with complete budget lifecycle

---

### 2. Draft Update Method

**File:** `proposal_service.py`  
**Lines:** 396-519

```python
# ✅ UPDATED DOCSTRING:
"""
Update budget reservation when proposal amount changes.
Adjusts the reserved_amount by the difference (NOT allocated_amount).
IMPORTANT: Editable proposals reserve budget, not allocate it!
"""

# ❌ OLD LOGIC (Line 476):
budget_allocation.allocated_amount += amount_diff

# ✅ NEW LOGIC (Line 480):
budget_allocation.reserved += amount_diff

# ❌ OLD LOGIC (Line 513):
project_year.allocated_amount += amount_diff

# ✅ NEW LOGIC (Line 519):
project_year.reserved_amount += amount_diff
```

**Changes:**
- ✅ Updated method docstring
- ✅ Changed field updates to `reserved` instead of `allocated`
- ✅ Updated log messages

---

### 3. Draft Deletion Method

**File:** `proposal_service.py`  
**Lines:** 548-587

```python
# ✅ UPDATED DOCSTRING:
"""
Release budget reservation when proposal is deleted/cancelled.

IMPORTANT: Releases from reserved_amount for both drafts and submitted proposals!
- Draft: reserved_amount decreases (budget was never allocated)
- Submitted/Pending: reserved_amount decreases (budget was never allocated)
- Approved: Should NOT delete (use different flow)
"""

# ❌ OLD LOGIC:
if proposal.status == 'draft':
    field_to_release = 'allocated_amount'  # WRONG!
elif proposal.status in ['pending_approval', 'submitted']:
    field_to_release = 'reserved_amount'

# ✅ NEW LOGIC:
if proposal.status in ['draft', 'pending_approval', 'submitted']:
    field_to_release = 'reserved_amount'  # Correct for all!
```

**Changes:**
- ✅ Simplified logic to always release from `reserved_amount` for drafts/pending
- ✅ Kept defensive checks for old data with `allocated_amount`

---

### 4. Audit Trail

**File:** `proposal_service.py`  
**Lines:** 1863-1923

```python
# ✅ ADDED RESERVED AMOUNT TRACKING:
before_reserved = Decimal(0)
after_reserved = Decimal(0)
before_allocated = Decimal(0)  # No change for draft
after_allocated = Decimal(0)   # No change for draft

# ✅ UPDATED AUDIT MOVEMENT:
movement = CapExBudgetMovement(
    ...
    before_reserved=before_reserved,       # NEW!
    after_reserved=after_reserved,         # NEW!
    before_allocated=before_allocated,     # No change for draft
    after_allocated=after_allocated,       # No change for draft
    ...
    reason=f"Proposal created as draft - budget reserved by {creator_name}",
)
```

**Changes:**
- ✅ Added `before_reserved` and `after_reserved` tracking
- ✅ Updated audit reason to say "budget reserved"
- ✅ Captures both fields for complete audit trail

---

## 📊 Budget Lifecycle (Now Correct!)

```
┌─────────────────────────────────────────────────────────────┐
│ AOP Project Budget: ₹50,00,000                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 1️⃣ DRAFT CREATED (₹3L)                                      │
│    ├─ Reserved: 0 → ₹3L          ✅ NEW BEHAVIOR          │
│    ├─ Allocated: 0 → 0           ✅ No change              │
│    └─ Available: ₹50L → ₹47L     ✅ Correct                │
│                                                             │
│ 2️⃣ SUBMITTED FOR APPROVAL                                   │
│    ├─ Reserved: ₹3L → ₹3L        ✅ No change              │
│    ├─ Allocated: 0 → 0           ✅ No change              │
│    └─ Available: ₹47L → ₹47L     ✅ No change              │
│                                                             │
│ 3️⃣ APPROVED (TODO: Need to implement handler)              │
│    ├─ Reserved: ₹3L → 0          ⏳ To be implemented      │
│    ├─ Allocated: 0 → ₹3L         ⏳ To be implemented      │
│    └─ Available: ₹47L → ₹47L     ✅ No change (moving $)   │
│                                                             │
│ 4️⃣ REJECTED (TODO: Need to implement handler)              │
│    ├─ Reserved: ₹3L → 0          ⏳ To be implemented      │
│    ├─ Allocated: 0 → 0           ✅ No change              │
│    └─ Available: ₹47L → ₹50L     ✅ Budget released        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 🎯 Impact

### ✅ What's Fixed

1. **Semantic Correctness**
   - ✅ Draft budgets now go into correct field (`reserved`)
   - ✅ No confusion between draft and approved money
   - ✅ Clear separation of budget states

2. **Data Integrity**
   - ✅ Prevents potential double-counting on approval
   - ✅ Audit trail tracks correct fields
   - ✅ Available budget calculation remains correct

3. **Code Clarity**
   - ✅ Method names reflect actual behavior
   - ✅ Comprehensive docstrings explain lifecycle
   - ✅ Clear comments on critical sections

### ⏳ Still TODO

1. **Approval Handler (Issue #5)**
   - Need to move budget from `reserved` → `allocated` on approval
   - Should be in `CapExProposalWorkflowLifecycleHandler.on_workflow_completed()`

2. **Rejection Handler**
   - Need to release budget from `reserved` on rejection
   - Should be in `CapExProposalWorkflowLifecycleHandler.on_workflow_failed()`

3. **End-to-End Testing (Issue #4)**
   - Test complete budgeted flow with different amounts
   - Verify approval matrices work correctly
   - Confirm workflow step generation

---

## 📝 Files Changed

| File | Lines Changed | Description |
|------|---------------|-------------|
| `proposal_service.py` | 212-366 | Draft creation - use `reserved` |
| `proposal_service.py` | 396-519 | Draft update - use `reserved` |
| `proposal_service.py` | 548-587 | Draft deletion - use `reserved` |
| `proposal_service.py` | 1863-1923 | Audit trail - track both fields |

**Total Lines Modified:** ~150 lines  
**Files Changed:** 1 file  
**Commits:** 2 (verification + fix)

---

## ✅ Verification Status

From `BUDGETED_FLOW_VERIFICATION.md`:

| Issue | Status | Priority |
|-------|--------|----------|
| #1 Budget Validation | ✅ FIXED | P0 |
| #2 Budget Field Mapping | ✅ **FIXED** | **P0** |
| #3 Approval Matrix | ✅ VERIFIED | P2 |
| #4 Workflow Generation | ❓ Needs Testing | P2 |
| #5 Budget Finalization | ⏳ Next Priority | P1 |

---

## 🚀 Next Steps

1. **Implement Approval Handler (Priority 1)**
   - File: `capex_workflow_lifecycle_handler.py`
   - Method: `on_workflow_completed()`
   - Action: Move from `reserved` → `allocated`

2. **Implement Rejection Handler (Priority 1)**
   - File: `capex_workflow_lifecycle_handler.py`
   - Method: `on_workflow_failed()`
   - Action: Release from `reserved`

3. **End-to-End Testing (Priority 2)**
   - Create proposals of different amounts (₹3L, ₹10L, ₹50L)
   - Verify correct approval matrix matching
   - Confirm budget transitions work correctly

---

## 📚 Documentation

- **Verification Report:** `BUDGETED_FLOW_VERIFICATION.md`
- **Analysis Document:** `BUDGETED_FLOW_ANALYSIS.md`
- **This Summary:** `BUGFIX_SUMMARY.md`

---

**Last Updated:** November 5, 2025  
**Verified By:** Code review and linter checks  
**Status:** ✅ Ready for testing

