# CrossUtilizationService - Architectural Violations

## 📊 Current State
- **Lines:** ~900
- **Methods:** 13

## ❌ Direct DB Access Violations (14 instances)

### 1. get_request_id_by_triggering_entity() - Line 63
- Line 78: `from sqlalchemy import select`
- Line 80-81: `result = await self.session.execute(select(...).where(...))`
**Fix:** Move to CrossUtilizationRequestRepository.get_by_triggering_entity()

### 2. _complete_spg_workflow_step() - Line 398
- Line 409: `from sqlalchemy import select, and_`
- Line 414: `stmt = select(WorkflowStep).where(...)`
- Line 421: `result = await self.session.execute(stmt)`
- Line 437: `await self.session.flush()`
**Fix:** Delegate to WorkflowExecutionService (it's a workflow operation!)

### 3. allocate_from_projects() - Line 440
- Line 537: `from sqlalchemy import select, and_`
- Line 539: `stmt = select(BudgetAllocation).where(...)`
- Line 547: `result = await self.session.execute(stmt)`
- Line 620: `await self.session.flush()`
**Fix:** Use BudgetAllocationRepository.find_by_entity()

### 4. get_pending_allocations() - Line 919
- Line 932: `from sqlalchemy import select, and_`
- Line 939: `stmt = select(CrossUtilizationAllocation).where(...)`
- Line 940: `result = await self.session.execute(stmt)`
**Fix:** Move to CrossUtilizationAllocationRepository.list_pending()

## 📋 Violations Summary

| Method | Violations | Fix |
|--------|------------|-----|
| get_request_id_by_triggering_entity | 2 SQL | → CrossUtilizationRequestRepository |
| _complete_spg_workflow_step | 3 SQL + 1 flush | → WorkflowExecutionService |
| allocate_from_projects | 3 SQL + 1 flush | → BudgetAllocationRepository |
| get_pending_allocations | 2 SQL | → CrossUtilizationAllocationRepository |

**Total:** 10 SQL calls + 2 flush = 12 violations

## 🎯 Cleanup Plan

### Step 1: Add Repository Methods
**CrossUtilizationRequestRepository:**
- `get_by_triggering_entity()` - find by proposal/entity

**CrossUtilizationAllocationRepository:**
- `list_pending()` - get pending allocations by request

**BudgetAllocationRepository:**
- Already has methods we need!

### Step 2: Delete _complete_spg_workflow_step()
This is workflow logic - doesn't belong in CrossUtilizationService.
Should be in WorkflowExecutionService or removed entirely.

### Step 3: Update Service Methods
Replace all SQL with repository calls.

### Step 4: Remove SQLAlchemy Imports

## 🎯 Expected Result
- **Before:** ~900 lines, 12 violations
- **After:** ~850 lines, 0 violations
- **Reduction:** ~50 lines + 100% clean!

Ready to proceed?
