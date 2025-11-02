# AOPProjectService - Violation & Usage Analysis

## 📊 Current State
- **Lines:** 1,156
- **Methods:** 25

## ❌ Direct DB Access Violations (6 instances)

### 1. create_project() - Line 65
- Line 235: `await self.session.flush()`
**Verdict:** ❌ VIOLATION - Manual flush

### 2. _create_budget_allocation_for_project_year() - Line 908
- Line 926: `from sqlalchemy import select, and_`
**Verdict:** ⚠️ Check if this has SQL queries

### 3. get_project_with_details() - Line 983
- Line 1010: `from sqlalchemy import select, and_, or_, func`
- Line 1011: `from sqlalchemy.orm import selectinload`
**Verdict:** ❌ VIOLATION - Direct SQL queries

## ✅ Methods Called by Router (3 methods)

Based on grep results:

1. **list_projects()** - Line 380 ✅ USED (aop.py router)
2. **get_project_with_details()** - Line 983 ✅ USED (aop.py router)
3. **get_projects_with_budget()** - Line 794 ✅ USED (budget.py router!)

**Issue:** `get_projects_with_budget()` is called from BUDGET router, not AOP router!
This suggests budget logic might be in the wrong service.

## 📋 Methods by Category

### Core CRUD (5 methods - likely all used)
1. create_project (Line 65) ✅
2. get_project (Line 312) ✅
3. list_projects (Line 380) ✅ USED BY ROUTER
4. update_project (Line 478) ✅
5. delete_project (Line 610) ✅

### Budget-Related (2 methods - SHOULD MOVE?)
6. get_projects_with_budget (Line 794) ⚠️ Called from budget.py router
7. _create_budget_allocation_for_project_year (Line 908) ⚠️ Budget creation

**Question:** Should these be in CapExBudgetService instead?

### Metadata/Helper Methods (11 methods - likely unused!)
8. _extract_departments (Line 668)
9. _calculate_status_counts (Line 678)
10. _calculate_type_counts (Line 686)
11. _calculate_nature_counts (Line 694)
12. _calculate_priority_counts (Line 702)
13. _format_status_options (Line 710)
14. _format_count_options (Line 721)
15. _calculate_budget_metrics (Line 728)
16. _get_time_range_options (Line 763)
17. _calculate_summary_statistics (Line 774)
18. _format_inr (Line 1148)

**These look like metadata calculation helpers (like ApprovalService had!)**

### Internal Helpers (5 methods)
19. _find_by_project_no (Line 362)
20. _handle_special_fields (Line 548)
21. _get_entity_by_id (Line 570)
22. _update_year_allocations (Line 588)
23. get_project_with_details (Line 983) ✅ USED BY ROUTER

### Utility (2 methods)
24. __init__ (Line 43)
25. get_service_name (Line 59)

## 🎯 Questions to Answer

1. **Are the 11 metadata helpers actually used?**
   Need to check if they're called internally or by router

2. **Should get_projects_with_budget move to CapExBudgetService?**
   It's called from budget.py router, not aop.py router

3. **What violations need fixing?**
   - session.flush() in create_project
   - SQL imports/queries in get_project_with_details
   - Possible SQL in _create_budget_allocation_for_project_year

Let me check these now...
