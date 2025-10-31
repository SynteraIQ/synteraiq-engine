# AOPProjectService - Methods to Remove

## Analysis Complete

### Methods Found with Line Ranges:

1. **delete_project** (Lines 627-683, 56 lines)
   - ⚠️ KEEP - Might be needed for admin functions

2. **update_project_status** (Lines 684-710, 26 lines)
   - ❌ REMOVE - Not used, just wraps update_project

3. **get_project_statistics** (Lines 711-773, 62 lines)
   - ❌ REMOVE - Not used anywhere

4. **bulk_create_or_update** (Lines 774-900, 126 lines)
   - ❌ REMOVE - Not used anywhere

5. **get_summary_statistics** (Lines 901-949, 48 lines)
   - ❌ REMOVE - Not used anywhere

6. **get_project_metadata** + helpers (Lines 950-1188, 238 lines)
   - ❌ REMOVE - Not used, includes all helper methods:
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

---

## Decision: Conservative Approach

### REMOVE IMMEDIATELY (5 methods, 500 lines):
- update_project_status (26 lines)
- get_project_statistics (62 lines)
- bulk_create_or_update (126 lines)
- get_summary_statistics (48 lines)
- get_project_metadata + 10 helpers (238 lines)

### KEEP FOR NOW (pending review):
- delete_project - Might be needed for admin
- update_project - Used internally by create_project

---

## Impact:

```
BEFORE: 1582 lines
REMOVE: -500 lines
AFTER: ~1082 lines (32% reduction!)
```

---

## Implementation:

Use Python script to remove lines 684-1188 (505 lines total, excluding delete_project)

**Lines to remove: 684-1188**
**This removes:**
- update_project_status
- get_project_statistics
- bulk_create_or_update
- get_summary_statistics
- get_project_metadata
- All metadata calculation helpers

**Preserves:**
- delete_project (lines 627-683)
- All actively used methods

