# Budget Flow - What's Fixed vs What Needs Fixing

**Date:** November 5, 2025  
**Branch:** feature/typed-workflow-steps  
**Status:** P0 Complete, P1/P2 Documented

---

## ✅ ALREADY FIXED (Ready for Testing)

### Budgeted Proposal Flow (3 Critical Fixes)

#### Fix #1: Budget Validation ✅
**Commit:** 25e53691  
**File:** `proposal_service.py` (line 769)

```python
# Before:
available_budget = aop_project.total_allocated - aop_project.total_current_plan

# After:
available_budget = aop_year.available_amount
# = planned - allocated_amount - reserved_amount - actuals_till_date
```

**Status:** ✅ Ready to test

---

#### Fix #2: Budget Field Mapping ✅
**Commit:** f366cf7b  
**Files:** `proposal_service.py` (~150 lines)

**Changes:**
1. Draft creation → Uses `reserved_amount` (was: `allocated_amount`)
2. Draft update → Uses `reserved_amount` (was: `allocated_amount`)
3. Draft deletion → Uses `reserved_amount` (was: `allocated_amount`)
4. Audit trail → Tracks both `before_reserved` and `after_reserved`

```python
# Before:
budget_allocation.allocated_amount += amount  # ❌
project_year.allocated_amount += amount       # ❌

# After:
budget_allocation.reserved += amount          # ✅
project_year.reserved_amount += amount        # ✅
```

**Status:** ✅ Ready to test

---

#### Fix #3: Budget Finalization Handlers ✅
**Commit:** e69bf607  
**File:** `capex_workflow_lifecycle_handler.py` (~340 lines)

**Implemented:**
1. `_finalize_budget_on_approval()` - Moves reserved → allocated
2. `_release_budget_on_rejection()` - Releases reserved budget
3. Called from `on_workflow_completed()` and `on_workflow_failed()`

```python
# On Approval:
donor.reserved_amount -= amount
donor.allocated_amount += amount

# On Rejection:
donor.reserved_amount -= amount
```

**Status:** ✅ Ready to test

---

### Cross-Utilization Flow (2 Critical Fixes)

#### Fix #4: Recipient Budget Field ✅
**Commit:** fb21b309  
**File:** `budget_tracking_service.py` (line 557)

```python
# Before:
to_budget.total_budget += amount           # ❌ Wrong! Changes annual plan

# After:
to_budget.allocated_amount += amount       # ✅ Correct! Execution budget
```

**Why Critical:**
- `total_budget` = Annual plan (should NEVER change in transfers!)
- `allocated_amount` = Execution budget (increases with approvals/transfers)

**Status:** ✅ Ready to test

---

#### Fix #5: Early Conversion Removed ✅
**Commit:** fb21b309  
**File:** `cross_utilization_service.py` (lines 826-841)

```python
# Before:
async def approve_donor_hod(...):
    allocation.status = 'approved'
    await budget_tracking.convert_reservation_to_allocation(...)  # ❌ Too early!

# After:
async def approve_donor_hod(...):
    allocation.status = 'approved'
    # Budget stays RESERVED until final workflow approval ✅
    # Conversion happens in lifecycle handler
```

**Why Critical:**
- If senior approver rejects, budget was stuck in wrong state
- Now budget stays reserved until final approval

**Status:** ✅ Ready to test

---

## ⏳ STILL NEEDS FIXING

### Priority 1 (P1) - After Testing

#### Issue #1: Direct DB Access in BudgetTrackingService 🔴
**File:** `budget_tracking_service.py`

**Violations:**
```python
# Lines 13-14: Direct SQLAlchemy imports
from sqlalchemy import select, and_, func

# Lines 187, 458, 630: Manual session.flush()
await self.session.flush()

# Lines 368-376: Direct SQL queries
stmt = select(BudgetReservation).where(...)
result = await self.session.execute(stmt)
```

**Fix Required:**
1. Create `BudgetReservationRepository`
2. Remove all `select()` statements
3. Remove all `session.flush()` calls
4. Delegate to repository

**Effort:** Medium (~2 hours)  
**Risk:** Low (clean refactor)  
**Priority:** P1 (architectural improvement)

---

#### Issue #4: Missing CrossUtilWorkflowLifecycleHandler 🟡
**File:** None (needs to be created)

**What's Missing:**
- No lifecycle handler for cross-util workflows
- Budget transitions happen manually in service methods
- Not integrated with workflow completion events

**Fix Required:**
```python
# Create: core_platform/services/finance/capex/workflow/
#         cross_util_workflow_lifecycle_handler.py

class CrossUtilWorkflowLifecycleHandler:
    async def on_workflow_completed(request_id, final_status):
        if final_status == 'approved':
            # Execute budget transfers
            await cross_util_service.execute_budget_transfers(...)
        elif final_status in ['rejected', 'cancelled']:
            # Release all allocations
            await _release_all_allocations(...)
    
    async def on_workflow_failed(request_id, error):
        # Release all allocations
        await _release_all_allocations(...)
```

**Effort:** Medium (~3 hours)  
**Risk:** Medium (new integration)  
**Priority:** P1 (workflow consistency)

---

#### Issue #7: Manual Transfer Trigger 🟡
**File:** `api_gateway/routers/finance/capex/cross_utilization.py`

**Current:**
- Manual endpoint: `POST /cross-utilization/{id}/execute-transfer`
- Not auto-triggered by workflow

**Fix Required:**
- Auto-trigger from `CrossUtilWorkflowLifecycleHandler.on_workflow_completed()`
- Keep manual endpoint as admin override only

**Effort:** Small (~30 min, part of Issue #4)  
**Risk:** Low  
**Priority:** P1 (with Issue #4)

---

### Priority 2 (P2) - Future Enhancement

#### Issue #6: Missing aop_project_years Updates 🟡
**Files:** `budget_tracking_service.py`, `cross_utilization_service.py`

**What's Missing:**
- Cross-util only updates `budget_allocations` table
- Doesn't update `aop_project_years` table
- AOP project display doesn't reflect cross-util

**Fix Required:**
Update these methods to also update `aop_project_years`:
1. `reserve_budget()` - Update donor project's `reserved_amount`
2. `transfer_budget()` - Update donor project's `allocated_amount`
3. `release_reservation()` - Update donor project's `reserved_amount`

**Effort:** Medium (~2 hours)  
**Risk:** Low  
**Priority:** P2 (UI improvement)

---

## 📋 Summary by Priority

### ✅ P0: COMPLETE (Ready for Testing)
- [x] Budgeted Proposal: Budget validation
- [x] Budgeted Proposal: Field mapping (reserved vs allocated)
- [x] Budgeted Proposal: Approval/rejection handlers
- [x] Cross-Util: Recipient field (allocated_amount)
- [x] Cross-Util: Early conversion removed

**Total P0:** 5 fixes ✅ ALL COMPLETE

---

### ⏳ P1: TODO (After Testing)
- [ ] BudgetTrackingService: Remove direct DB access
- [ ] CrossUtilWorkflowLifecycleHandler: Create and integrate
- [ ] Auto-trigger transfers on workflow completion

**Total P1:** 3 issues  
**Estimated Effort:** ~5-6 hours  
**Priority:** After successful E2E testing

---

### ⏳ P2: TODO (Future Enhancement)
- [ ] Add aop_project_years updates for cross-util

**Total P2:** 1 issue  
**Estimated Effort:** ~2 hours  
**Priority:** UI improvement, not critical

---

## 🎯 Testing Checklist

### Must Test Before P1 Fixes:

**Budgeted Proposal Flow** (~22 minutes):
- [ ] Test Suite 1: Small Proposal (₹3L)
  - [ ] Create draft → Verify reserved_amount increases
  - [ ] Submit → Verify workflow created
  - [ ] HOD approves → Verify reserved → allocated

- [ ] Test Suite 2: Medium Proposal (₹10L)
  - [ ] Create draft → Verify budget reserved
  - [ ] Submit → Verify 2-level approval
  - [ ] HOD → VP approves → Verify budget finalized

- [ ] Test Suite 4: Rejection Flow
  - [ ] HOD rejects → Verify reserved released
  - [ ] Budget returned to available pool

**SQL Verification Queries:**
```sql
-- Check budget state
SELECT reserved_amount, allocated_amount, available_amount
FROM aop_project_years
WHERE project_id = '<id>' AND fiscal_year = 2025;

-- Check audit trail
SELECT movement_type, before_reserved, after_reserved, 
       before_allocated, after_allocated, reason
FROM capex_budget_movements
WHERE proposal_id = '<id>'
ORDER BY performed_at DESC;
```

---

## 📊 What Actually Needs Fixing NOW

### Answer: NOTHING CRITICAL! 🎉

**All P0 issues are fixed and ready for testing.**

The remaining P1/P2 issues are:
- **Architectural improvements** (direct DB access)
- **Workflow integration** (lifecycle handler)
- **UI enhancements** (aop_project_years display)

**These can wait until AFTER you've successfully tested the budgeted flow!**

---

## 🚀 Recommended Next Steps

### Step 1: Test What's Fixed (NOW)
1. Run E2E test cases for budgeted proposals
2. Verify budget lifecycle works correctly
3. Check SQL queries match expected results

### Step 2: Fix Any Issues Found in Testing
- If test finds bugs, fix them before P1 work

### Step 3: Implement P1 Fixes (Later)
- Only after budgeted flow works perfectly
- Use working pattern as template for cross-util

### Step 4: Test Cross-Util (Much Later)
- Create cross-util test cases
- Test internal + external scenarios
- Verify all fixes work

---

## 💡 Key Insight

**You don't need to fix anything else RIGHT NOW!**

All critical budget field mapping issues are fixed:
- ✅ Proposals use `reserved_amount` correctly
- ✅ Approval/rejection handlers implemented
- ✅ Cross-util uses `allocated_amount` for recipient
- ✅ Cross-util keeps budget reserved until final approval

**Just test what's been fixed, then iterate on P1 issues.**

---

**Document:** E2E_TEST_CASES_BUDGETED_FLOW.md  
**Start with:** Test Suite 1 (Small Proposal - 6 minutes)  
**Status:** ✅ All code ready, zero blockers!

