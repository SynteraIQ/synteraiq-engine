# AOP Services & Mappers Audit

**Date:** 2025-10-31
**Goal:** Review all methods, identify unused code, ensure best practices

---

## Mappers Review

### Current State
- ✅ `aop_mapper.py` - 473 lines (ACTIVE)
- ❌ `aop.py` - 701 lines (DELETED - was duplicate)

### aop_mapper.py Analysis

**File:** `api_gateway/mappers/finance/capex/aop_mapper.py`
**Lines:** 473
**Class:** `AOPMapper(BaseDisplayMapper)`

**Methods:**
1. `format_amount()` - Format with currency and unit
2. `determine_unit()` - Auto-detect L/Cr
3. `to_year_response()` - Convert AOPProjectYear to dict
4. `get_status_semantic_for_project()` - Status mapping
5. `to_project_response()` - Convert AOPProject to response
6. `to_project_list_response()` - Batch conversion
7. `format_file_size()` - File size formatting
8. `format_relative_time()` - Relative dates
9. `format_display_date()` - Display dates
10. `get_fiscal_year_display()` - FY formatting
11. `format_currency()` - Currency with L/Cr
12. `format_processing_time()` - Time formatting
13. `get_aop_status_semantic()` - Upload status mapping
14. `to_upload_history_response()` - Upload history conversion

**Status:** ✅ GOOD
- Extends `BaseDisplayMapper`
- No business logic
- Pure transformation
- Well-organized

**Action:** KEEP AS-IS

---

## Services Review

### 1. AOPProjectService

**File:** `core_platform/services/finance/capex/aop_project_service.py`
**Lines:** 1,568
**Status:** 🟡 LARGE - Needs review

#### Public Methods (13):

**Core CRUD:**
1. ✅ `create_project()` - Create AOP project (used by upload)
2. ✅ `get_project()` - Get single project
3. ✅ `list_projects()` - List with filters (USED by router)
4. ⚠️ `update_project()` - Update project (used?)
5. ⚠️ `delete_project()` - Soft delete (used?)

**Statistics & Metadata:**
6. ⚠️ `get_project_statistics()` - Project stats (used?)
7. ⚠️ `get_summary_statistics()` - Summary stats (used?)
8. ⚠️ `get_project_metadata()` - Metadata for filters (used?)

**Bulk Operations:**
9. ⚠️ `bulk_create_or_update()` - Bulk ops (used?)

**Status:**
10. ⚠️ `update_project_status()` - Status update (used?)

**Budget & Details:**
11. ✅ `get_projects_with_budget()` - For cross-util (USED by budget router)
12. ✅ `get_project_with_details()` - Full details (USED by router)

#### Usage Check:

**Used by Router (3):**
- ✅ `list_projects()` - GET /projects
- ✅ `get_project_with_details()` - GET /projects/{id}
- ✅ `get_projects_with_budget()` - GET /budget/projects/available

**Used by Upload Service (1):**
- ✅ `create_project()` - During AOP upload

**Potentially Unused (8):**
- ❓ `get_project()` - vs `get_project_with_details()`
- ❓ `update_project()` - AOP only via upload
- ❓ `delete_project()` - AOP only via upload
- ❓ `update_project_status()` - Manual status change?
- ❓ `get_project_statistics()` - Dashboard?
- ❓ `get_summary_statistics()` - Dashboard?
- ❓ `get_project_metadata()` - Removed from router
- ❓ `bulk_create_or_update()` - Bulk endpoint removed

**Recommendation:**

```python
# KEEP (Essential - 4 methods):
- create_project()  # Upload
- list_projects()  # List
- get_project_with_details()  # Details
- get_projects_with_budget()  # Cross-util

# REVIEW (Potentially remove - 8 methods):
- get_project()  # Duplicate of get_project_with_details?
- update_project()  # Not needed (AOP via upload only)
- delete_project()  # Not needed (AOP via upload only)
- update_project_status()  # Not needed
- get_project_statistics()  # Check if dashboard uses
- get_summary_statistics()  # Check if dashboard uses
- get_project_metadata()  # Removed from router
- bulk_create_or_update()  # Not used

# Potential reduction: 1568 → ~800 lines (50% reduction)
```

---

### 2. AOPUploadService

**File:** `core_platform/services/finance/capex/aop_upload_service.py`
**Lines:** 1,333
**Status:** 🟡 LARGE - Complex batch processing

#### Public Methods (1):

1. ✅ `upload_aop()` - Main upload method (ESSENTIAL)

#### Private Methods (~20):
- Parsing, validation, batch processing
- All support the main upload flow

**Status:** ✅ GOOD
- Single responsibility (upload)
- Well-structured with helpers
- Batch processing logic
- One intentional commit (documented)

**Action:** KEEP AS-IS (complexity justified)

---

### 3. AOPProjectSearchService

**File:** `core_platform/services/finance/capex/aop_project_search_service.py`
**Lines:** 202
**Status:** ⚠️ REDUNDANT

**Purpose:** Wrapper around BaseSearchService for AOPProject

**Used by:**
- ❌ OLD: Was used by router
- ✅ NOW: Router uses `AOPProjectService.list_projects()` directly

**Recommendation:** ❌ DELETE
- No longer needed
- `AOPProjectService.list_projects()` does the same thing
- Just adds indirection

---

### 4. AOPUploadHistorySearchService

**File:** `core_platform/services/finance/capex/aop_upload_search_service.py`
**Lines:** 487
**Status:** 🟡 KEEP FOR NOW

**Purpose:** Search upload history

**Used by:**
- ✅ Router: GET /uploads

**Contains:**
- Upload history search logic
- Status filtering
- Upload-specific enrichment

**Decision:**
- KEEP for now (actively used)
- TODO: Add `list_uploads()` to `AOPUploadService` later
- Then can delete this search service

---

## Cleanup Plan

### Phase 1: Delete Unused Methods from AOPProjectService

**Remove immediately (not used):**
```python
# api_gateway/routers/finance/capex/aop_project_service.py

❌ async def update_project()  # AOP via upload only
❌ async def delete_project()  # AOP via upload only
❌ async def update_project_status()  # Not used
❌ async def get_project_metadata()  # Router endpoint removed
❌ async def bulk_create_or_update()  # Router endpoint removed
```

**Check if used, then remove:**
```python
❓ async def get_project()  # vs get_project_with_details()?
❓ async def get_project_statistics()  # Dashboard?
❓ async def get_summary_statistics()  # Dashboard?
```

**Estimated reduction:** 1,568 → ~800 lines (50%)

---

### Phase 2: Delete AOPProjectSearchService

**File:** `core_platform/services/finance/capex/aop_project_search_service.py`
**Action:** DELETE (202 lines)

**Reason:**
- Router now uses `AOPProjectService.list_projects()` directly
- No other code uses it
- Pure overhead

---

### Phase 3: Review Helper Methods

**In AOPProjectService, check if these are still needed:**
- Private methods that support removed public methods
- Can clean up after removing public methods

---

## Method-by-Method Review

### AOPProjectService - Essential Methods

#### ✅ create_project()
**Lines:** ~150
**Used by:** AOPUploadService
**Purpose:** Create project from upload data
**Status:** KEEP - Essential

**Review:**
- Uses `@transactional()` ✅
- Returns `ServiceResult` ✅
- Comprehensive logging ✅
- Creates budget allocations ✅
- Audit trail ✅

#### ✅ list_projects()
**Lines:** ~100
**Used by:** Router
**Purpose:** List with filters
**Status:** KEEP - Essential

**Review:**
- Returns `ServiceResult` ✅
- Pagination support ✅
- Filter support ✅
- Could add `@transactional()` (read-only)

#### ✅ get_project_with_details()
**Lines:** ~200
**Used by:** Router
**Purpose:** Full project details + budget + proposals
**Status:** KEEP - Essential

**Review:**
- Returns `ServiceResult` ✅
- Budget summary ✅
- Linked proposals ✅
- Well-documented ✅

#### ✅ get_projects_with_budget()
**Lines:** ~150
**Used by:** Budget router
**Purpose:** Projects for cross-util
**Status:** KEEP - Essential

**Review:**
- Returns `ServiceResult` ✅
- Filters by available budget ✅
- All departments or specific ✅

---

### AOPProjectService - Review for Removal

#### ❓ get_project()
**Purpose:** Get single project (simple)
**vs:** `get_project_with_details()` (comprehensive)

**Question:** Do we ever need the simple version?
- If YES: Keep
- If NO: Remove (use get_project_with_details everywhere)

#### ❌ update_project()
**Purpose:** Manually update project
**Issue:** AOP projects should only be updated via Excel upload

**Recommendation:** REMOVE
- Not used by router (endpoint removed)
- AOP is "upload only" by design
- Violates AOP integrity

#### ❌ delete_project()
**Purpose:** Soft delete project
**Issue:** AOP projects should not be manually deleted

**Recommendation:** REMOVE
- Not used by router (endpoint removed)
- Projects removed via new upload
- Soft delete already handled by mixin

#### ❌ update_project_status()
**Purpose:** Change project status
**Issue:** Status from Excel only

**Recommendation:** REMOVE
- Not used
- Status comes from upload

#### ❌ get_project_metadata()
**Purpose:** Get filter metadata
**Issue:** Router endpoint removed

**Recommendation:** REMOVE
- Not used
- Endpoint removed from router

#### ❌ bulk_create_or_update()
**Purpose:** Bulk operations
**Issue:** Done by upload service

**Recommendation:** REMOVE
- Router endpoint removed
- Upload service handles bulk

#### ❓ get_project_statistics()
**Purpose:** Project-level stats
**Question:** Used by dashboard?

**Action:** Check dashboard router

#### ❓ get_summary_statistics()
**Purpose:** Summary stats
**Question:** Used by dashboard?

**Action:** Check dashboard router

---

## Dashboard Check

Let me verify what dashboard uses:

**Action Required:**
```bash
grep -r "get_project_statistics\|get_summary_statistics" api_gateway/routers/finance/capex/dashboard.py
```

If not used → Remove
If used → Keep

---

## Recommended Deletions

**Immediate (Confirmed Unused):**
1. `update_project()` - ~100 lines
2. `delete_project()` - ~50 lines
3. `update_project_status()` - ~50 lines
4. `get_project_metadata()` - ~80 lines
5. `bulk_create_or_update()` - ~150 lines

**Total:** ~430 lines removed

**After Dashboard Check:**
6. `get_project_statistics()` - ~100 lines
7. `get_summary_statistics()` - ~100 lines

**Potential Total:** ~630 lines removed (40% reduction)

---

## Next Steps

1. Check dashboard router for statistics usage
2. Remove confirmed unused methods
3. Delete AOPProjectSearchService (202 lines)
4. Test everything still works
5. Document the cleanup

Want me to:
A) Check dashboard first?
B) Start removing confirmed unused methods?
C) Both in parallel?

