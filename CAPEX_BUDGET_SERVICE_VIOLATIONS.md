# CapExBudgetService - Architectural Violations

## 📊 Current State
- **Lines:** 800
- **Methods:** 12

## ❌ Direct DB Access Violations (14 instances)

### 1. list_budget_allocations() - Line 78
- Line 100: `stmt = select(BudgetAllocation).where(...)`
- Line 119: `result = await self.session.execute(stmt)`
**Fix:** Move to BudgetAllocationRepository.list_allocations()

### 2. get_budget_allocation() - Line 193
- Line 202: `stmt = select(BudgetAllocation).where(...)`
- Line 212: `result = await self.session.execute(stmt)`
**Fix:** Use repository.get_by_id() or add repository method

### 3. list_budget_movements() - Line 261
- Line 293: `stmt = select(CapExBudgetMovement).join(...)`
- Line 320: `count_stmt = select(func.count())...`
- Line 321: `count_result = await self.session.execute(count_stmt)`
- Line 334: `result = await self.session.execute(stmt)`
**Fix:** Move to CapExBudgetMovementRepository (need to create)

### 4. get_budget_movement() - Line 394
- Line 403: `stmt = select(CapExBudgetMovement).where(...)`
- Line 413: `result = await self.session.execute(stmt)`
**Fix:** Use CapExBudgetMovementRepository.get_by_id()

### 5. _calculate_department_budget_from_aop() - Line 621
- Line 643: `select(func.coalesce(func.sum(...)))`
- Line 655: `result = await self.session.execute(stmt)`
**Fix:** Move to AOPProjectYearRepository.sum_planned_budget()

## ❌ Private Method Call
- Line 584: `await self._calculate_department_budget_from_aop()` - called internally (OK if kept)

## ❌ SQLAlchemy Imports
- Line 18: `from sqlalchemy import select, and_, desc, func`
- Line 19: `from sqlalchemy.orm import joinedload, selectinload`

## 📋 Violations Summary

| Method | Violations | Fix |
|--------|------------|-----|
| list_budget_allocations | 2 SQL calls | → BudgetAllocationRepository |
| get_budget_allocation | 2 SQL calls | → BudgetAllocationRepository |
| list_budget_movements | 4 SQL calls | → CapExBudgetMovementRepository (create) |
| get_budget_movement | 2 SQL calls | → CapExBudgetMovementRepository |
| _calculate_department_budget_from_aop | 2 SQL calls | → AOPProjectYearRepository |

**Total:** 12 SQL violations across 5 methods

## 🎯 Cleanup Plan

### Step 1: Create Missing Repository
Create `CapExBudgetMovementRepository` with methods:
- `list_movements()` - with filtering, sorting, pagination
- `get_by_id()` - single movement retrieval

### Step 2: Add Methods to Existing Repositories
**BudgetAllocationRepository:**
- `list_by_filters()` - for list_budget_allocations
- `get_by_id_with_details()` - for get_budget_allocation

**AOPProjectYearRepository:**
- `sum_planned_budget()` - for budget calculation

### Step 3: Update Service Methods
Replace all SQL with repository calls:
```python
# ❌ BEFORE
stmt = select(BudgetAllocation).where(...)
result = await self.session.execute(stmt)

# ✅ AFTER
allocations, total = await self._budget_allocation_repo.list_by_filters(...)
```

### Step 4: Remove SQLAlchemy Imports
After all fixes, remove:
- `from sqlalchemy import select, and_, desc, func`
- `from sqlalchemy.orm import joinedload, selectinload`

## 🎯 Expected Result
- **Lines:** ~750 (6% reduction from cleanup)
- **Methods:** 12 (same)
- **Violations:** 0 (100% clean!)

## ⚡ Priority Order
1. Create CapExBudgetMovementRepository (high impact - 6 violations)
2. Extend BudgetAllocationRepository (4 violations)
3. Extend AOPProjectYearRepository (2 violations)
4. Update service methods
5. Remove imports

Ready to start?
