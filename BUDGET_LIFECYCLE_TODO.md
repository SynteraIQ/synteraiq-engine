# Budget Tracking Lifecycle - Implementation Status

> **Date:** November 3, 2025
> **Purpose:** Track budget allocation/release across proposal lifecycle

---

## ✅ Implemented

### 1. Draft Creation ✅
**File:** `proposal_service.py`
**Method:** `_update_budget_allocation_on_proposal_creation()`
**Action:** Reserve budget in both tables
- `budget_allocations.allocated_amount` += amount
- `aop_project_years.allocated_amount` += amount

**Status:** ✅ Complete

---

### 2. Draft Update (Amount Changed) ✅
**File:** `proposal_service.py`
**Method:** `_update_budget_on_proposal_update()`
**Called From:** `update_proposal()`
**Action:** Adjust budget by difference
- `budget_allocations.allocated_amount` += (new_amount - old_amount)
- `aop_project_years.allocated_amount` += (new_amount - old_amount)

**Logic:**
```python
if amount_changed and old_amount is not None:
    await self._update_budget_on_proposal_update(
        session=session,
        proposal=proposal,
        old_amount=old_amount,
        new_amount=proposal.amount
    )
```

**Status:** ✅ Complete

---

### 3. Draft Delete ✅
**File:** `proposal_service.py`
**Method:** `_release_budget_on_proposal_deletion()`
**Called From:** `delete_proposal()`
**Action:** Release budget based on status
- If draft: `allocated_amount` -= amount
- If submitted: `reserved_amount` -= amount

**Logic:**
```python
await self._release_budget_on_proposal_deletion(
    session=self.session,
    proposal=proposal
)
```

**Status:** ✅ Complete

---

## ⏳ Pending Implementation

### 4. Proposal Submission (Draft → Pending Approval) ⏳
**File:** `workflow_submission_service.py` or `proposal_service.py`
**Method:** `submit_proposal_to_workflow()`
**Action:** Move budget from allocated to reserved
- `allocated_amount` -= amount
- `reserved_amount` += amount

**Current Status:** ❌ Not implemented
**Priority:** High
**Files to Check:**
- `core_platform/services/finance/capex/workflow/workflow_submission_service.py`
- `core_platform/services/finance/capex/proposal/proposal_service.py`

**Expected Implementation:**
```python
async def _move_budget_to_reserved(
    self,
    session: AsyncSession,
    proposal: CapExProposal
) -> None:
    """Move budget from allocated to reserved on submission"""
    # Update budget_allocations
    budget_allocation.allocated_amount -= proposal.amount
    budget_allocation.reserved += proposal.amount

    # Update aop_project_years
    project_year.allocated_amount -= proposal.amount
    project_year.reserved_amount += proposal.amount
```

---

### 5. Proposal Rejection ⏳
**File:** `approval_service.py` or `workflow_execution_service.py`
**Method:** `reject_workflow_step()` or similar
**Action:** Release reserved budget
- `reserved_amount` -= amount (back to available)
- Do NOT move to allocated (proposal is dead)

**Current Status:** ❌ Not implemented
**Priority:** High
**Files to Check:**
- `core_platform/services/finance/capex/approval/approval_service.py`
- `core_platform/services/workflow/execution/execution_service.py`

**Expected Implementation:**
```python
async def _release_budget_on_rejection(
    self,
    session: AsyncSession,
    proposal: CapExProposal
) -> None:
    """Release reserved budget on rejection"""
    # Update budget_allocations
    budget_allocation.reserved -= proposal.amount
    # Available increases automatically

    # Update aop_project_years
    project_year.reserved_amount -= proposal.amount
    # Available increases automatically
```

---

### 6. Proposal Approval ⏳
**File:** `approval_service.py` or `capex_budget_service.py`
**Method:** `approve_workflow()` or similar
**Action:** Move budget from reserved to utilized
- `reserved_amount` -= amount
- `actuals_till_date` += amount

**Current Status:** ❌ Not implemented
**Priority:** High
**Files to Check:**
- `core_platform/services/finance/capex/approval/approval_service.py`
- `core_platform/services/finance/capex/budget/capex_budget_service.py`

**Expected Implementation:**
```python
async def _move_budget_to_utilized(
    self,
    session: AsyncSession,
    proposal: CapExProposal
) -> None:
    """Move budget from reserved to utilized on approval"""
    # Update budget_allocations
    budget_allocation.reserved -= proposal.amount
    budget_allocation.spent_amount += proposal.amount

    # Update aop_project_years
    project_year.reserved_amount -= proposal.amount
    project_year.actuals_till_date += proposal.amount
```

---

### 7. Proposal Cancellation (After Approval) ⏳
**File:** `proposal_service.py` or `capex_budget_service.py`
**Method:** To be created
**Action:** Reverse utilized amount (if cancellation allowed)
- `actuals_till_date` -= amount
- Budget becomes available again

**Current Status:** ❌ Not implemented
**Priority:** Low (depends on business rules)
**Question:** Can approved proposals be cancelled? If yes, can budget be recovered?

---

## Complete Lifecycle Flow

```
┌─────────────────────────────────────────────────────────────────┐
│ AOP Budget: ₹50,00,000                                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│ 1️⃣ DRAFT CREATED (₹3L) ✅                                        │
│    allocated: 0 → ₹3L                                           │
│    available: ₹50L → ₹47L                                       │
│                                                                  │
│ 2️⃣ DRAFT UPDATED (₹3L → ₹5L) ✅                                  │
│    allocated: ₹3L → ₹5L (+₹2L)                                  │
│    available: ₹47L → ₹45L                                       │
│                                                                  │
│ 3️⃣ DRAFT DELETED ✅                                              │
│    allocated: ₹5L → 0                                           │
│    available: ₹45L → ₹50L                                       │
│                                                                  │
│ 4️⃣ SUBMITTED FOR APPROVAL ⏳ (NOT IMPLEMENTED)                   │
│    allocated: ₹3L → 0                                           │
│    reserved: 0 → ₹3L                                            │
│    available: ₹47L (no change)                                  │
│                                                                  │
│ 5️⃣ REJECTED ⏳ (NOT IMPLEMENTED)                                 │
│    reserved: ₹3L → 0                                            │
│    available: ₹47L → ₹50L                                       │
│                                                                  │
│ 6️⃣ APPROVED ⏳ (NOT IMPLEMENTED)                                 │
│    reserved: ₹3L → 0                                            │
│    actuals: 0 → ₹3L                                             │
│    available: ₹47L (no change)                                  │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Implementation Plan

### Phase 1: Completed ✅
- [x] Draft creation reserves budget
- [x] Draft update adjusts budget
- [x] Draft delete releases budget

### Phase 2: Workflow Integration ⏳
- [ ] Find where submission happens
- [ ] Add `_move_budget_to_reserved()` method
- [ ] Call it when proposal submitted

### Phase 3: Rejection Handling ⏳
- [ ] Find where rejection happens (approval_service?)
- [ ] Add `_release_budget_on_rejection()` method
- [ ] Call it when workflow step rejected

### Phase 4: Approval Handling ⏳
- [ ] Find where approval happens
- [ ] Add `_move_budget_to_utilized()` method
- [ ] Call it when workflow fully approved

### Phase 5: Edge Cases ⏳
- [ ] Handle workflow holds (pause/resume)
- [ ] Handle cancellations after approval
- [ ] Handle cross-utilization budget transfers
- [ ] Handle resubmissions after rejection

---

## Testing Checklist

### Draft Lifecycle ✅
- [x] Create draft → budget allocated
- [x] Update draft amount → budget adjusted
- [x] Delete draft → budget released
- [x] Multiple drafts → allocations accumulate
- [x] Check both tables updated

### Submission Lifecycle ⏳
- [ ] Submit proposal → budget moves to reserved
- [ ] Check allocated decreases
- [ ] Check reserved increases
- [ ] Check available unchanged

### Rejection Lifecycle ⏳
- [ ] Reject at any step → budget released
- [ ] Check reserved decreases
- [ ] Check available increases

### Approval Lifecycle ⏳
- [ ] Approve proposal → budget moves to actuals
- [ ] Check reserved decreases
- [ ] Check actuals increases
- [ ] Check available unchanged

---

## Database Schema Reference

### budget_allocations table
```sql
total_budget      -- Total allocated to this department/project
allocated_amount  -- Reserved by draft proposals
reserved          -- Reserved by submitted proposals
spent_amount      -- Actually utilized (approved proposals)
available_budget  -- Calculated: total - allocated - reserved - spent
```

### aop_project_years table
```sql
planned           -- Total budget for the year
allocated_amount  -- Reserved by draft proposals (NEW)
reserved_amount   -- Reserved by submitted proposals (NEW)
actuals_till_date -- Actually spent
available_amount  -- Calculated: planned - allocated - reserved - actuals (NEW property)
```

---

## Next Steps

1. **Search for submission handler:**
   ```bash
   grep -r "submit_proposal_to_workflow\|submit.*workflow" core_platform/services/
   ```

2. **Search for rejection handler:**
   ```bash
   grep -r "reject.*workflow\|rejection" core_platform/services/
   ```

3. **Search for approval handler:**
   ```bash
   grep -r "approve.*workflow\|final.*approval" core_platform/services/
   ```

4. **Implement missing methods** in appropriate services

5. **Test each scenario** end-to-end

---

**Last Updated:** November 3, 2025
**Status:** 3/6 scenarios implemented (50%)

