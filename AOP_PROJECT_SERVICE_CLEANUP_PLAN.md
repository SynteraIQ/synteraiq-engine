# AOPProjectService - Cleanup Plan

## 📊 Current State
- **Lines:** 1,156
- **Methods:** 25
- **Violations:** 3 found
- **Router Usage:** 3 methods actively used

## ❌ Violations Found

### 1. session.flush() - Line 235
**Location:** `create_project()` method
**Fix:** Remove - FastAPI handles transaction management

### 2. Unused SQLAlchemy Imports - Line 1010-1011
**Location:** `get_project_with_details()` method
```python
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload
```
**Check:** Are these actually used? If not, delete imports

### 3. Unused SQLAlchemy Import - Line 926
**Location:** `_create_budget_allocation_for_project_year()` method
```python
from sqlalchemy import select, and_
```
**Check:** Method uses repository (line 936), so import is unused

## 🔍 Metadata Helpers - Usage Check

These 11 methods look like ApprovalService metadata helpers:
- _extract_departments
- _calculate_status_counts
- _calculate_type_counts  
- _calculate_nature_counts
- _calculate_priority_counts
- _format_status_options
- _format_count_options
- _calculate_budget_metrics
- _get_time_range_options
- _calculate_summary_statistics
- _format_inr (✅ USED 10 times)

**Need to check:** Are these called or unused?

## ⚠️ Budget Method in Wrong Service

**get_projects_with_budget()** - Line 794
- Called from **budget.py** router, not aop.py router
- This is budget logic, should it be in CapExBudgetService?

## 🎯 Cleanup Strategy

### Phase 1: Fix Violations (Quick)
1. Remove `await self.session.flush()` from create_project
2. Remove unused SQLAlchemy imports
3. Check if metadata helpers are used

### Phase 2: Check Budget Method
1. Review get_projects_with_budget()
2. Decide if it should move to CapExBudgetService

### Phase 3: Delete Unused Methods
If metadata helpers are unused, delete them (like we did with ApprovalService)

Let me check usage now...
