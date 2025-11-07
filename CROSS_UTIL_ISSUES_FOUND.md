# Cross-Utilization - Issues Found & Fixed

**Date:** November 5, 2025
**Status:** ✅ P0 Issues Fixed, P1/P2 Documented
**Updated:** November 5, 2025 (P0 fixes committed)

---

## ✅ FIX STATUS SUMMARY

| # | Issue | Status | Severity | Commit |
|---|-------|--------|----------|--------|
| #5 | Wrong Field (Recipient) | ✅ **FIXED** | 🔴 HIGH | fb21b309 |
| #3 | Early Conversion | ✅ **FIXED** | 🟡 MED | fb21b309 |
| #2 | Transfer Logic | ✅ **FIXED** | 🔴 HIGH | fb21b309 (via #5) |
| #1 | Direct DB Access | 📝 **DOCUMENTED** | 🔴 HIGH | P1 |
| #4 | Missing Handler | 📝 **DOCUMENTED** | 🟡 MED | P1 |
| #7 | Manual Transfer | 📝 **DOCUMENTED** | 🟡 MED | P1 |
| #6 | Missing aop_project_years | 📝 **DOCUMENTED** | 🟡 MED | P2 |

**P0 Fixes: 3/3 Complete ✅**
**P1 Fixes: 0/3 (after testing)**
**P2 Fixes: 0/1 (future enhancement)**

---

## 🚨 Issues Discovered

### 🔴 NEW Critical Issues (Identified 2025-11-05)

1. **Repository Attribute Typos (Immediate Crash)**
   - `get_request_id_by_triggering_entity()` calls `self._request_repo…` but the service defines `self.request_repo`.
   - `get_pending_allocations()` uses `self._allocation_repo` instead of `self.allocation_repo`.
   - First invocation raises `AttributeError`, blocking request lookups and HOD approval queues.
   - **Fix:** Replace both occurrences with the correct attributes.

2. **Mandatory Donor Fields Not Persisted**
   - `CrossUtilizationAllocation` requires `donor_department_id` (and usually `donor_project_id`).
   - `allocate_budgets()` / `allocate_from_projects()` never populate these fields before calling `create()`.
   - Inserts fail with `IntegrityError` once we hit live data.
   - **Fix:** Pull the donor department/project from the budget allocation/AOP project and set the fields during allocation creation.

3. **Transfer Workflow Reads Non-existent Field**
   - `execute_budget_transfers()` references `allocation.source_project_id`, which is not defined on the entity (actual column is `donor_project_id`).
   - Results in `AttributeError` and prevents transfers from running.
   - **Fix:** Switch all read/write paths to `donor_project_id` after ensuring it is set in step 2.

4. **Allocation Creation Missing Metadata Cascade**
   - Because donor metadata is missing, downstream logic that groups allocations by department/project receives `None`, producing incorrect injection logs and totals.
   - **Fix:** Same as #2; once metadata is stored, grouping logic will succeed.

> These four issues are **P0 blockers**. Fix order recommendation:
> 1. Attribute typos → 2. Populate donor metadata → 3. Replace `source_project_id` usage → 4. Retest grouping/injection logging.

### Issue #1: Direct DB Access in BudgetTrackingService 🔴 HIGH

**File:** `budget_tracking_service.py`

**Violations Found:**
```python
# Line 13-14: Direct SQLAlchemy imports
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

# Line 187: Direct session.flush()
await self.session.flush()

# Line 368-376: Direct SQL select query
stmt = select(BudgetReservation).where(
    and_(
        BudgetReservation.entity_type == entity_type,
        BudgetReservation.entity_id == entity_id,
        BudgetReservation.status == 'active'
    )
)
result = await self.session.execute(stmt)

# Line 458: Direct session.flush()
await self.session.flush()

# Line 630: Direct session.flush()
await self.session.flush()
```

**Impact:**
- ❌ Violates clean architecture
- ❌ Makes testing difficult
- ❌ Bypasses repository layer
- ❌ Manual transaction management (should use FastAPI)

**Fix Required:**
- Create `BudgetReservationRepository`
- Remove all `select()` statements
- Remove all `session.flush()` calls
- Delegate to repositories

---

### Issue #2: Budget Transfer Logic Inconsistency 🔴 HIGH

**File:** `budget_tracking_service.py`, line 486-558

**Current Implementation:**
```python
# Line 554: Decrease donor's allocated_amount
from_budget.allocated_amount -= amount

# Line 555: Increase recipient's total_budget
to_budget.total_budget += amount
```

**Problems:**
1. **Inconsistent Field Usage:**
   - Donor: Decreases `allocated_amount`
   - Recipient: Increases `total_budget` (not allocated_amount!)

2. **Semantic Confusion:**
   - Should decrease donor's `reserved` first (if using reservation pattern)
   - Then decrease donor's `allocated`
   - Then increase recipient's `allocated` (not total_budget)

3. **Total Budget Shouldn't Change:**
   - `total_budget` is the planned/approved budget for the year
   - Cross-util should move `allocated` amounts, not change total plans
   - This violates accounting principles

**Expected Flow:**
```python
# Step 1: Reservation created (allocate_from_projects)
donor.reserved += amount              ✅ Currently correct

# Step 2: Donor HOD approves (approve_donor_hod)
# Should stay reserved, NOT convert yet!
donor.reserved (no change)            ❌ Currently converts to allocated
donor.allocated (no change)           ❌ Currently moves to allocated

# Step 3: Final approval (workflow completes)
donor.reserved -= amount              ⏳ Should happen here
donor.allocated -= amount             ⏳ Should happen here
recipient.allocated += amount         ⏳ Should happen here
```

**Fix Required:**
1. Don't call `convert_reservation_to_allocation` on donor HOD approval
2. Call it only on final workflow completion
3. Fix `transfer_budget` to use `allocated_amount` for recipient (not total_budget)
4. Implement lifecycle handler for cross-util workflow completion

---

### Issue #3: Early Conversion on Donor HOD Approval ✅ FIXED

**Status:** ✅ **FIXED** (Commit fb21b309)
**File:** `cross_utilization_service.py`, line 829

**Current Code:**
```python
async def approve_donor_hod(...):
    # Update allocation status
    allocation.status = 'approved'

    # ❌ TOO EARLY! Should wait for final approval
    await self.budget_tracking.convert_reservation_to_allocation(
        entity_type='CrossUtilizationAllocation',
        entity_id=allocation_id,
        converted_by=approved_by,
        reason=f"Donor HOD approved..."
    )
```

**Problem:**
- Donor HOD approval is NOT final approval
- Senior approver might still reject
- If rejected after conversion, budget is in wrong state
- Reservation is marked as "converted" prematurely

**Expected Behavior:**
```python
async def approve_donor_hod(...):
    # Just update allocation status
    allocation.status = 'approved'

    # DON'T convert yet - keep budget reserved!
    # Conversion happens only on FINAL workflow approval
```

**Impact:**
- If senior approver rejects, budget is stuck in `allocated` instead of `reserved`
- Can't properly release budget on rejection
- Inconsistent with proposal flow lifecycle

**Fix Required:**
- Remove `convert_reservation_to_allocation` call from `approve_donor_hod`
- Keep budget in `reserved` state until final approval
- Add lifecycle handler to convert on workflow completion

---

### Issue #4: Missing Cross-Util Lifecycle Handler 🟡 MEDIUM

**Similar to proposals, cross-util needs:**
```python
class CrossUtilWorkflowLifecycleHandler:
    async def on_workflow_completed(request_id, final_status):
        if final_status == 'approved':
            # Execute budget transfers
            await _execute_budget_transfers(request_id)

            # For each allocation:
            # 1. Convert reservation to allocation (donor side)
            # 2. Transfer from donor → recipient
            # 3. Create audit trails

        elif final_status in ['rejected', 'cancelled']:
            # Release all reservations
            await _release_all_reservations(request_id)

    async def on_workflow_failed(request_id, error):
        # Release all reservations
        await _release_all_reservations(request_id)
```

**Current State:**
- ❌ No lifecycle handler exists
- ❌ Budget transitions happen manually in service methods
- ❌ Not integrated with workflow completion events
- ❌ Inconsistent with proposal flow pattern

**Fix Required:**
- Create `CrossUtilWorkflowLifecycleHandler`
- Register it in entity handler registry
- Move budget logic from service methods to handler
- Trigger on workflow completion events

---

### Issue #5: Transfer Updates Wrong Field (Recipient) ✅ FIXED

**Status:** ✅ **FIXED** (Commit fb21b309)
**File:** `budget_tracking_service.py`, line 555

**Current Code:**
```python
# Line 554-555:
from_budget.allocated_amount -= amount  # ✅ Correct field
to_budget.total_budget += amount        # ❌ WRONG FIELD!
```

**Problem:**
- `total_budget` is the planned/approved budget for the fiscal year
- Cross-util should NOT change the total plan
- It should move `allocated_amount` from donor to recipient

**Expected Code:**
```python
# Decrease donor's allocated
from_budget.allocated_amount -= amount

# Increase recipient's allocated (NOT total_budget!)
to_budget.allocated_amount += amount

# total_budget should NEVER change in transfer!
```

**Example:**
```
Donor Department (Engineering):
  total_budget: ₹100L (plan for the year)
  allocated_amount: ₹60L (proposals approved)

Transfer ₹5L to Finance Dept:

  WRONG (Current):
    Engineering.allocated: ₹60L → ₹55L ✅
    Finance.total_budget: ₹80L → ₹85L ❌ (plan shouldn't change!)

  CORRECT (Expected):
    Engineering.allocated: ₹60L → ₹55L ✅
    Finance.allocated: ₹50L → ₹55L ✅
    (total_budget unchanged for both)
```

**Impact:**
- Breaks annual planning/budget reconciliation
- Recipient's budget appears inflated
- Violates accounting principles
- Confusion between plan vs execution

**Fix Required:**
- Change line 555 from `total_budget` to `allocated_amount`
- Update audit trail messages
- Add test cases to verify

---

### Issue #6: Missing aop_project_years Updates 🟡 MEDIUM

**File:** `budget_tracking_service.py`, `cross_utilization_service.py`

**Problem:**
- Budget tracking only updates `budget_allocations` table
- Does NOT update `aop_project_years` table
- But we need `aop_project_years` for project-level budget display

**Comparison with Proposal Flow:**
```python
# Proposal flow (CORRECT):
# Updates TWO tables:
1. budget_allocations (department/cross-util visibility)
2. aop_project_years (project budget display)

# Cross-util flow (MISSING):
# Only updates ONE table:
1. budget_allocations ✅
2. aop_project_years ❌ MISSING!
```

**Impact:**
- AOP project budget display doesn't reflect cross-util transfers
- Reserved amounts not shown on donor projects
- Allocated amounts not updated after transfer
- Budget availability calculations incorrect

**Fix Required:**
1. When reserving from donor project:
   - Update `budget_allocations.reserved`
   - Update `aop_project_years.reserved_amount`

2. When transferring budget:
   - Update donor `aop_project_years.allocated_amount`
   - Create budget movement for donor project

3. When releasing reservation:
   - Update `aop_project_years.reserved_amount`

---

### Issue #7: execute_budget_transfers() Not Called 🟡 MEDIUM

**File:** `cross_utilization_service.py`, line 243

**Method Exists But:**
- ❓ When is it called?
- ❓ Is it part of the workflow?
- ❓ Is it triggered on approval?

**Current Call Site:**
```python
# File: api_gateway/routers/finance/capex/cross_utilization.py
# Endpoint: POST /api/v1/playbooks/capex/cross-utilization/{id}/execute-transfer
#
# Problem: Manual endpoint, not part of workflow!
```

**Expected:**
- Should be called by workflow lifecycle handler
- Should be triggered on final workflow approval
- Should NOT be manual API call

**Impact:**
- Budget transfers might not happen automatically
- Requires manual intervention
- Not integrated with approval workflow
- Inconsistent with proposal flow

**Fix Required:**
- Add to lifecycle handler `on_workflow_completed()`
- Remove manual endpoint (or keep for admin override only)
- Auto-trigger on workflow completion

---

## 📊 Issues Summary

| # | Issue | Severity | File | Impact |
|---|-------|----------|------|--------|
| #1 | Direct DB Access | 🔴 HIGH | budget_tracking_service.py | Architecture violation |
| #2 | Transfer Logic | 🔴 HIGH | budget_tracking_service.py | Wrong field, breaks accounting |
| #3 | Early Conversion | 🟡 MEDIUM | cross_utilization_service.py | Budget in wrong state |
| #4 | Missing Handler | 🟡 MEDIUM | N/A | Not workflow-integrated |
| #5 | Wrong Field (Recipient) | 🔴 HIGH | budget_tracking_service.py | Changes total_budget! |
| #6 | Missing aop_project_years | 🟡 MEDIUM | Multiple | AOP projects not updated |
| #7 | Manual Transfer | 🟡 MEDIUM | Router | Not auto-triggered |

**Total:** 7 issues (3 High, 4 Medium)

---

## 🎯 Recommended Fix Order

### Phase 1: Critical Fixes (P0)
1. **Fix Issue #5** - Change `total_budget` to `allocated_amount` in transfer
2. **Fix Issue #2** - Review complete transfer logic for consistency
3. **Fix Issue #3** - Remove early conversion, keep budget reserved

### Phase 2: Architecture (P1)
4. **Fix Issue #1** - Remove direct DB access, create BudgetReservationRepository
5. **Fix Issue #4** - Create CrossUtilWorkflowLifecycleHandler
6. **Fix Issue #7** - Auto-trigger transfers on workflow completion

### Phase 3: Completeness (P2)
7. **Fix Issue #6** - Update aop_project_years for cross-util

---

## 🔄 Expected Cross-Util Budget Flow (Fixed)

### Correct Lifecycle:
```
1. Allocation Created (allocate_from_projects):
   donor_project.reserved_amount: 0 → ₹5L          ✅ Reserve from donor
   budget_allocations.reserved: 0 → ₹5L            ✅ Reserve in table

2. Donor HOD Approves (approve_donor_hod):
   donor_project.reserved_amount: ₹5L → ₹5L        ✅ Stay reserved (don't convert!)
   allocation.status: pending → approved           ✅ Mark as approved

3. Final Approval (workflow completes):
   donor_project.reserved_amount: ₹5L → 0          ⏳ Release reservation
   donor_project.allocated_amount: X → X-5L        ⏳ Decrease donor allocated
   recipient_dept.allocated_amount: Y → Y+5L       ⏳ Increase recipient allocated

4. Rejection at Any Stage:
   donor_project.reserved_amount: ₹5L → 0          ⏳ Release reservation
   allocation.status: * → rejected                 ✅ Mark as rejected
```

---

## 📝 Next Steps

1. **Document All Issues** ✅ Done
2. **Prioritize Fixes** ✅ Done
3. **Create Fix Plan** ⏳ Next
4. **Implement Fixes** ⏳ After testing budgeted flow
5. **Create Test Cases** ⏳ After fixes

---

**Related Documents:**
- BUDGETED_FLOW_ANALYSIS.md (proposal flow - fixed)
- CROSS_UTIL_FLOW_ANALYSIS.md (analysis document)
- This document (issues found)

---

**Last Updated:** November 5, 2025
**Status:** Ready for fix planning

