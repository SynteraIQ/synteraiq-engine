# ApprovalService - Methods to DELETE

## ✅ KEEP These 14 Methods (Used by Router)

1. **list_user_approvals** - Line 182 ✅ KEEP
2. **list_approvals** - Line 65 ✅ KEEP  
3. **approve_workflow_step** - Line ~1668 ✅ KEEP
4. **reject_workflow_step** - Line ~1596 ✅ KEEP
5. **approve_proposal** - Line ~1758 ✅ KEEP
6. **pause_workflow** - Line ~1977 ✅ KEEP (called via method_name="pause_workflow")
7. **resume_workflow** - Line ~2086 ✅ KEEP (called via method_name="resume_workflow")
8. **get_approval_history** - Line ~1931 ✅ KEEP
9. **get_user_approval** - Line ~??? ✅ KEEP (need to find)
10. **delegate_approval** - Line ~1896 ✅ KEEP
11. **get_approval_stats** - Line ~??? ✅ KEEP (need to find)
12. **get_approval_trends** - Line ~??? ✅ KEEP (need to find)
13. **identify_bottlenecks** - Line ~??? ✅ KEEP (need to find)
14. **get_approval_metadata** - Line ~2377 ✅ KEEP

## ❌ DELETE These Methods (Unused)

### Core Approval Operations (Duplicates/Unused)
- **approve_step** - Line 377 ❌ DELETE (duplicate of approve_workflow_step)
- **reject_step** - Line 626 ❌ DELETE (duplicate of reject_workflow_step)
- **reject_proposal** - Line 1803 ❌ DELETE (not called by router)
- **return_proposal** - Line 1849 ❌ DELETE (not called by router)
- **hold_workflow** - Line 1977 ❌ WAIT (might be same as pause_workflow)
- **hold_proposal** - Line 2054 ❌ DELETE (not called by router)
- **release_workflow** - Line 2086 ❌ WAIT (might be same as resume_workflow)
- **release_proposal** - Line 2168 ❌ DELETE (not called by router)
- **escalate_approval** - Line 2186 ❌ DELETE (not called by router)

### Query/Validation Methods (Unused)
- **should_user_see_approval** - Line 854 ❌ DELETE
- **get_approval_details** - Line 1544 ❌ DELETE
- **get_pending_approvals** - Line 1474 ❌ DELETE

### Private Validation Helpers (Unused)
- **_check_previous_steps_completed** - Line 1108 ❌ DELETE (if not called internally)
- **_validate_user_can_approve** - Line 1173 ❌ DELETE (if not called internally)
- **_validate_user_can_reject** - Line 1316 ❌ DELETE (if not called internally)
- **_validate_user_can_hold** - Line 1336 ❌ DELETE (if not called internally)
- **_validate_user_can_release** - Line 1380 ❌ DELETE (if not called internally)
- **_batch_check_visibility** - Line 1428 ❌ DELETE (if not called internally)

### Helper/Info Methods (Move to Utils or Delete)
- **_get_workflow_info** - Line 938 ❌ DELETE or move to utils
- **_get_user_info** - Line 1028 ❌ DELETE (use UserFetchMixin)
- **_get_department_info** - Line 1048 ❌ DELETE (use DepartmentFetchMixin)
- **_get_status_display** - Line 1064 ❌ DELETE (move to display_utils.py)
- **_get_priority_display** - Line 1077 ❌ DELETE (move to display_utils.py)

### Metrics/Analytics Helpers (Move to Utils)
- **_calculate_tat_metrics** - Line 2309 ❌ MOVE to utils/metrics_utils.py
- **_calculate_approval_status_counts** - Line 2483 ❌ MOVE to utils/metrics_utils.py
- **_format_approval_status_options** - Line 2491 ❌ MOVE to utils/metrics_utils.py
- **_calculate_category_counts** - Line 2521 ❌ MOVE to utils/metrics_utils.py
- **_calculate_priority_counts** - Line 2529 ❌ MOVE to utils/metrics_utils.py
- **_format_count_options** - Line 2537 ❌ MOVE to utils/metrics_utils.py
- **_calculate_amount_range** - Line 2582 ❌ MOVE to utils/metrics_utils.py
- **_extract_fiscal_years** - Line 2601 ❌ MOVE to utils/metrics_utils.py
- **_get_approval_time_ranges** - Line 2625 ❌ MOVE to utils/metrics_utils.py
- **_get_approval_levels** - Line 2636 ❌ MOVE to utils/metrics_utils.py
- **_calculate_workflow_status_counts** - Line 2646 ❌ MOVE to utils/metrics_utils.py
- **_calculate_approval_summary** - Line 2662 ❌ MOVE to utils/metrics_utils.py

### Enrichment Helpers (Already using Mixins)
- **_extract_unique_departments** - Line 2548 ❌ DELETE (use DepartmentFetchMixin)
- **_get_approver_information** - Line 2557 ❌ DELETE (use UserFetchMixin)

### RBAC Helper (Keep if used internally)
- **get_user_roles_and_permissions** - Line 1087 ❌ CHECK if used internally

## 📋 Deletion Strategy

### Phase 1: Delete Obviously Unused Methods (10 methods)
1. approve_step (Line 377) - ~249 lines
2. reject_step (Line 626) - ~228 lines
3. should_user_see_approval (Line 854) - ~84 lines
4. reject_proposal (Line 1803) - ~46 lines
5. return_proposal (Line 1849) - ~47 lines
6. hold_proposal (Line 2054) - ~32 lines
7. release_proposal (Line 2168) - ~18 lines
8. escalate_approval (Line 2186) - ~123 lines
9. get_approval_details (Line 1544) - ~52 lines
10. get_pending_approvals (Line 1474) - ~70 lines

**Estimated removal: ~950 lines**

### Phase 2: Delete/Move Helper Methods (15 methods)
All the _get, _calculate, _format, _extract methods

**Estimated removal: ~400 lines**

### Phase 3: Review and Delete Validation Helpers
Check if _validate_* and _check_* methods are called internally

**Estimated removal: ~300 lines**

## 🎯 Expected Result
- Before: 2,674 lines, 47 methods
- After: ~1,000-1,200 lines, 14-16 methods
- Reduction: ~1,500 lines (56% smaller!)

## 📝 Instructions for Manual Deletion

1. Open the file
2. Search for each method name (e.g., "async def approve_step")
3. Delete the entire method (from def to the end of the method)
4. Save after each deletion
5. Test after Phase 1 to ensure nothing breaks
