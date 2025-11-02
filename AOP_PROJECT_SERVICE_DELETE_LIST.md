# AOPProjectService - Delete List

## 📊 Summary
- **Current:** 1,156 lines, 25 methods
- **To Delete:** 10 unused methods (~150 lines)
- **Violations:** 3 to fix
- **Expected:** ~1,000 lines, 15 methods

## ❌ DELETE: Unused Metadata Methods (10 methods, ~150 lines)

**None of these are called - DELETE ALL:**

1. **Line 668:** `_extract_departments` (~10 lines) ❌ UNUSED
2. **Line 678:** `_calculate_status_counts` (~8 lines) ❌ UNUSED
3. **Line 686:** `_calculate_type_counts` (~8 lines) ❌ UNUSED
4. **Line 694:** `_calculate_nature_counts` (~8 lines) ❌ UNUSED
5. **Line 702:** `_calculate_priority_counts` (~8 lines) ❌ UNUSED
6. **Line 710:** `_format_status_options` (~11 lines) ❌ UNUSED
7. **Line 721:** `_format_count_options` (~7 lines) ❌ UNUSED
8. **Line 728:** `_calculate_budget_metrics` (~35 lines) ❌ UNUSED
9. **Line 763:** `_get_time_range_options` (~11 lines) ❌ UNUSED
10. **Line 774:** `_calculate_summary_statistics` (~20 lines) ❌ UNUSED

**Total: ~150 lines of dead code**

## ✅ KEEP: _format_inr (Line 1148)
**Reason:** Used 10 times in get_project_with_details()

## 🔧 FIX: Violations (3 issues)

### 1. Remove session.flush() - Line 235
**In:** `create_project()` method
```python
# DELETE THIS LINE:
await self.session.flush()  # Flush to get the project ID but stay in transaction
```

### 2. Remove unused import - Line 926
**In:** `_create_budget_allocation_for_project_year()` method
```python
# DELETE THIS LINE:
from sqlalchemy import select, and_
```
Method uses repository, doesn't need SQL imports

### 3. Remove unused imports - Line 1010-1011
**In:** `get_project_with_details()` method
```python
# DELETE THESE LINES:
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload
```
Method doesn't execute any SQL queries

## ⚠️ REVIEW: Budget Method Location

**get_projects_with_budget()** - Line 794
- Called from **budget.py router** (not aop.py router)
- Contains budget calculation logic
- Question: Should this move to CapExBudgetService?

**Recommendation:** Keep for now, but consider moving in future refactor

## 📋 Deletion Order (BOTTOM to TOP)

Delete from bottom to keep line numbers accurate:

1. Line 774: _calculate_summary_statistics
2. Line 763: _get_time_range_options
3. Line 728: _calculate_budget_metrics
4. Line 721: _format_count_options
5. Line 710: _format_status_options
6. Line 702: _calculate_priority_counts
7. Line 694: _calculate_nature_counts
8. Line 686: _calculate_type_counts
9. Line 678: _calculate_status_counts
10. Line 668: _extract_departments

Then fix violations:
11. Line 235: Remove await self.session.flush()
12. Line 926: Remove unused import
13. Line 1010-1011: Remove unused imports

## 🎯 Expected Result
- **Lines:** 1,156 → ~1,000 (13% reduction)
- **Methods:** 25 → 15 (10 deleted)
- **Violations:** 3 → 0 (100% clean!)

Ready to proceed?
