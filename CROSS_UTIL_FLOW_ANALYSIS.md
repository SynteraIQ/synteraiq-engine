# Cross-Utilization Flow Analysis

**Date:** November 5, 2025  
**Purpose:** Review cross-utilization implementation for issues similar to budgeted flow  
**Status:** Analysis in progress

---

## 🎯 What is Cross-Utilization?

Cross-utilization enables budget reallocation from existing AOP projects to new proposals when budget is insufficient.

### Types:
1. **Internal:** Same department, budget stays within dept
2. **External:** Different department, budget ownership transfers

### Key Concepts:
- **Donor:** AOP project/department giving budget
- **Requester:** Proposal/department receiving budget
- **Allocation:** Specific amount from a donor source
- **Fully Polymorphic:** Works across all playbooks (CapEx, HR, Custom)

---

## 📊 Cross-Util Entities

### 1. CrossUtilizationRequest
- Tracks the overall budget reallocation request
- Polymorphic: `triggering_entity_type/id` (what needs budget)
- Polymorphic: `requesting_entity_type/id` (who gets budget)
- Status: draft → allocated → approved → completed

### 2. CrossUtilizationAllocation
- Links request to specific donor budget sources
- Each allocation reserves budget from one donor
- Status: pending → approved → completed

### 3. Budget Tracking
- Uses generic `BudgetReservation` system
- Reserve → Convert → Transfer flow

---

## 🔍 Areas to Review

### Issue #1: Budget Reservation on Allocation

**Current Code:**
```python
# File: cross_utilization_service.py, line 550
result = await self.budget_tracking.reserve_budget(
    budget_allocation_id=budget_alloc.id,
    amount=allocated_amount,
    entity_type='CrossUtilizationAllocation',
    entity_id=allocation.id,
    ...
)
```

**Questions:**
- □ Does `reserve_budget` update the correct field?
- □ Is it using `reserved_amount` or `allocated_amount`?
- □ What table/field is actually updated?

**Investigation Needed:**
- Check `BudgetTrackingService.reserve_budget()` implementation
- Verify which fields in `budget_allocations` are updated
- Check `aop_project_years` table updates

---

### Issue #2: Budget Conversion on Donor HOD Approval

**Current Code:**
```python
# File: cross_utilization_service.py, line 829
await self.budget_tracking.convert_reservation_to_allocation(
    entity_type='CrossUtilizationAllocation',
    entity_id=allocation_id,
    converted_by=approved_by,
    reason=f"Donor HOD approved..."
)
```

**Questions:**
- □ What does "convert reservation to allocation" mean?
- □ Does it move from `reserved` → `allocated`?
- □ Or is it just marking a reservation as "confirmed"?
- □ Is this the correct lifecycle stage for this action?

**Expected Behavior:**
Should this conversion happen:
- A) On donor HOD approval (current)?
- B) On final senior approval?
- C) On budget transfer execution?

---

### Issue #3: Budget Transfer Execution

**Current Code:**
```python
# File: cross_utilization_service.py, line 300
transfer_result = await budget_service.transfer_budget(
    from_project_id=allocation.source_project_id,
    to_department_id=request.requesting_department_id,
    amount=allocation.allocated_amount,
    ...
)
```

**Questions:**
- □ When is `execute_budget_transfers()` called?
- □ Is it part of the approval workflow?
- □ Does it properly update both donor and recipient budgets?
- □ Does it handle `reserved` → `allocated` transition?

**Need to Check:**
- `CapExBudgetService.transfer_budget()` implementation
- When/how it's triggered in the workflow
- Budget field updates (reserved vs allocated)

---

### Issue #4: Budget Allocation Table Updates

**Current Implementation:**
The code references `budget_allocations` table via `BudgetAllocationRepository`.

**Questions:**
- □ Are we updating the correct fields in this table?
- □ Is there a mismatch like in the budgeted proposal flow?
- □ Do we have `reserved` vs `allocated_amount` confusion here too?

**Fields to Check:**
```sql
-- budget_allocations table
- reserved: Decimal  -- For reservations?
- allocated_amount: Decimal  -- For finalized allocations?
- available_budget: Decimal  -- Calculated field?
```

---

### Issue #5: Rejection Flow - Budget Release

**Current Code:**
```python
# File: cross_utilization_service.py, line 953
await self.budget_tracking.release_reservation(
    entity_type='CrossUtilizationAllocation',
    entity_id=allocation_id,
    released_by=rejected_by,
    reason=f"Donor HOD rejected: {reason}"
)
```

**Questions:**
- □ Does this correctly release from `reserved_amount`?
- □ Is the budget returned to `available`?
- □ Are both `budget_allocations` and `aop_project_years` updated?

---

### Issue #6: Multiple Donor Departments

**Complex Scenario:**
One cross-util request can pull from multiple AOP projects across different departments.

**Current Implementation:**
```python
# File: cross_utilization_service.py, lines 589-602
# Group allocations by donor department
donor_depts = {}
for alloc in created_allocations:
    dept_id = alloc.donor_department_id
    # ...
```

**Questions:**
- □ Is each allocation handled independently?
- □ If one donor rejects, does it affect others?
- □ Is budget tracking per-allocation or per-request?
- □ Can we have partial approvals?

---

### Issue #7: Workflow Integration

**Current Status:**
The code mentions "Phase 1" and "Phase 2" for dynamic workflow injection.

**Questions:**
- □ Is workflow integration complete?
- □ Are approval steps correctly linked to budget state?
- □ Is there a lifecycle handler like `CapExProposalWorkflowLifecycleHandler`?
- □ When do budget transitions happen relative to approvals?

**Need to Find:**
- CrossUtilizationWorkflowLifecycleHandler (if it exists)
- How workflow approvals trigger budget actions
- When `execute_budget_transfers()` is called

---

## 🔄 Expected Budget Lifecycle

Based on the budgeted proposal fix, cross-util should follow:

### Correct Flow:
```
1. Allocation Created:
   donor.reserved_amount: 0 → ₹5L      (reserve from donor)
   donor.allocated_amount: X → X       (no change)
   
2. Donor HOD Approves:
   donor.reserved_amount: ₹5L → ₹5L    (stays reserved, NOT converted yet)
   donor.allocated_amount: X → X       (no change yet)
   
3. Senior Approval (Final):
   donor.reserved_amount: ₹5L → 0      (release from donor)
   donor.allocated_amount: X → X-5L    (decrease donor allocated)
   recipient.allocated_amount: Y → Y+5L (increase recipient allocated)
   
4. Rejection (Any Stage):
   donor.reserved_amount: ₹5L → 0      (release reservation)
   donor.allocated_amount: X → X       (no change)
```

### Question:
Is the current implementation doing this? Or is it converting reservation to allocation too early?

---

## 🧪 Test Scenarios Needed

### Test 1: Internal Cross-Util (Single Donor)
1. Create proposal with insufficient budget
2. Create cross-util request from same dept
3. HOD allocates from Project A (₹5L)
4. Verify: Project A shows reserved ₹5L
5. HOD approves
6. Verify: Budget moved correctly
7. Check audit trail

### Test 2: External Cross-Util (Multiple Donors)
1. Create proposal in Dept B (needs ₹10L)
2. Create external cross-util
3. Dept A HOD allocates ₹6L from Project X
4. Dept A HOD allocates ₹4L from Project Y
5. Both donor HODs approve
6. Senior approver approves
7. Verify: Budget transferred correctly
8. Check both departments

### Test 3: Partial Rejection
1. Create cross-util with 2 donors
2. Donor 1 approves
3. Donor 2 rejects
4. Verify: Donor 1 budget still reserved
5. Verify: Donor 2 budget released
6. Check re-allocation flow

---

## 📝 Investigation Tasks

### Priority 1: Budget Tracking Service
- [ ] Read `BudgetTrackingService` implementation
- [ ] Understand `reserve_budget()` - what fields it updates
- [ ] Understand `convert_reservation_to_allocation()` - what it does
- [ ] Understand `release_reservation()` - cleanup logic

### Priority 2: Budget Service Transfer
- [ ] Read `CapExBudgetService.transfer_budget()` implementation
- [ ] Check if it uses reserved vs allocated correctly
- [ ] Verify both donor and recipient updates

### Priority 3: Workflow Integration
- [ ] Find CrossUtilization workflow definition
- [ ] Check for lifecycle handler
- [ ] Verify when budget actions are triggered
- [ ] Check if it follows temporal-first pattern

### Priority 4: Entity Fields
- [ ] Verify `budget_allocations` table schema
- [ ] Verify `aop_project_years` table schema
- [ ] Check calculated fields (`available_budget`, `available_amount`)
- [ ] Ensure consistency with proposal flow

---

## 🚨 Potential Issues (Hypotheses)

Based on the budgeted proposal bug, potential issues:

### Hypothesis 1: Early Conversion
**Problem:** `convert_reservation_to_allocation()` on donor HOD approval might be too early.

**Expected:** Should wait until final approval before moving reserved → allocated.

**Impact:** If a senior approver rejects, budget might be in wrong state.

---

### Hypothesis 2: Field Mapping
**Problem:** Similar to proposal flow, might be using wrong fields.

**Check:**
- Does `reserve_budget()` update `reserved` or `allocated_amount`?
- Does `transfer_budget()` properly move between fields?

---

### Hypothesis 3: Missing Lifecycle Handler
**Problem:** No dedicated lifecycle handler for cross-util workflow completion.

**Expected:** Should have handler like proposals to manage budget transitions.

---

### Hypothesis 4: Incomplete Error Recovery
**Problem:** If transfer fails partway through multiple allocations, budget state inconsistent.

**Check:** Transaction handling, rollback logic.

---

## 🎯 Next Steps

1. **Investigate BudgetTrackingService**
   - Read implementation
   - Verify field usage
   
2. **Investigate CapExBudgetService.transfer_budget()**
   - Check implementation
   - Verify budget movements
   
3. **Find Workflow Integration**
   - Look for lifecycle handler
   - Check when transfers execute
   
4. **Compare with Proposal Flow**
   - Use same patterns
   - Ensure consistency
   
5. **Create Fix Plan**
   - Document issues found
   - Propose solutions
   - Write test cases

---

**Status:** Ready for deep dive investigation  
**Next:** Read BudgetTrackingService and CapExBudgetService implementations

