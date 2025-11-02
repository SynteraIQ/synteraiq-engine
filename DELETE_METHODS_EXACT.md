# ApprovalService - EXACT Methods to DELETE

## ✅ KEEP (14 methods - DON'T DELETE)
- Line 48: `__init__` ✅
- Line 65: `list_approvals` ✅
- Line 182: `list_user_approvals` ✅
- Line 1584: `reject_workflow_step` ✅
- Line 1656: `approve_workflow_step` ✅
- Line 1746: `approve_proposal` ✅
- Line 1884: `delegate_approval` ✅
- Line 1919: `get_approval_history` ✅
- Line 1965: `hold_workflow` ✅ (might be pause_workflow)
- Line 2074: `release_workflow` ✅ (might be resume_workflow)
- Line 2365: `get_approval_metadata` ✅

**Missing from grep - need to check manually:**
- `get_user_approval` ✅
- `get_approval_stats` ✅
- `get_approval_trends` ✅
- `identify_bottlenecks` ✅

## ❌ DELETE Phase 1: Core Unused Methods (10 methods ~ 950 lines)

Search for these lines and delete the entire method:

1. **Line 365:** `async def approve_step` ❌ DELETE (~249 lines)
2. **Line 614:** `async def reject_step` ❌ DELETE (~228 lines)
3. **Line 842:** `async def should_user_see_approval` ❌ DELETE (~84 lines)
4. **Line 1462:** `async def get_pending_approvals` ❌ DELETE (~70 lines)
5. **Line 1532:** `async def get_approval_details` ❌ DELETE (~52 lines)
6. **Line 1791:** `async def reject_proposal` ❌ DELETE (~46 lines)
7. **Line 1837:** `async def return_proposal` ❌ DELETE (~47 lines)
8. **Line 2042:** `async def hold_proposal` ❌ DELETE (~32 lines)
9. **Line 2156:** `async def release_proposal` ❌ DELETE (~18 lines)
10. **Line 2174:** `async def escalate_approval` ❌ DELETE (~123 lines)

## ❌ DELETE Phase 2: Display/Info Helpers (5 methods ~ 150 lines)

11. **Line 926:** `async def _get_workflow_info` ❌ DELETE
12. **Line 1016:** `async def _get_user_info` ❌ DELETE
13. **Line 1036:** `async def _get_department_info` ❌ DELETE
14. **Line 1052:** `def _get_status_display` ❌ DELETE
15. **Line 1065:** `def _get_priority_display` ❌ DELETE

## ❌ DELETE Phase 3: Validation Helpers (6 methods ~ 350 lines)

**Check if these are called internally first!**

16. **Line 1096:** `async def _check_previous_steps_completed` ❌ DELETE (if unused)
17. **Line 1161:** `async def _validate_user_can_approve` ❌ DELETE (if unused)
18. **Line 1304:** `async def _validate_user_can_reject` ❌ DELETE (if unused)
19. **Line 1324:** `async def _validate_user_can_hold` ❌ DELETE (if unused)
20. **Line 1368:** `async def _validate_user_can_release` ❌ DELETE (if unused)
21. **Line 1416:** `async def _batch_check_visibility` ❌ DELETE (if unused)

## ❌ DELETE Phase 4: Metrics/Analytics Helpers (13 methods ~ 400 lines)

22. **Line 2297:** `def _calculate_tat_metrics` ❌ DELETE
23. **Line 2471:** `def _calculate_approval_status_counts` ❌ DELETE
24. **Line 2479:** `def _format_approval_status_options` ❌ DELETE
25. **Line 2509:** `def _calculate_category_counts` ❌ DELETE
26. **Line 2517:** `def _calculate_priority_counts` ❌ DELETE
27. **Line 2525:** `def _format_count_options` ❌ DELETE
28. **Line 2536:** `def _extract_unique_departments` ❌ DELETE
29. **Line 2545:** `async def _get_approver_information` ❌ DELETE
30. **Line 2570:** `def _calculate_amount_range` ❌ DELETE
31. **Line 2589:** `def _extract_fiscal_years` ❌ DELETE
32. **Line 2613:** `def _get_approval_time_ranges` ❌ DELETE
33. **Line 2624:** `def _get_approval_levels` ❌ DELETE
34. **Line 2634:** `def _calculate_workflow_status_counts` ❌ DELETE
35. **Line 2650:** `def _calculate_approval_summary` ❌ DELETE

## ❓ MAYBE DELETE (Check Usage)

- **Line 1075:** `async def get_user_roles_and_permissions` ❓ CHECK if used

## 📝 How to Delete (Step by Step)

### Phase 1 (Do First - Safest):
```bash
1. Open approval_service.py
2. Ctrl+G (Go to line) → 365
3. Delete entire `approve_step` method (lines 365-613)
4. Save
5. Repeat for lines: 614, 842, 1462, 1532, 1791, 1837, 2042, 2156, 2174
```

### After Phase 1:
- **Current:** 2,674 lines
- **After Phase 1:** ~1,724 lines (36% reduction!)
- **Test:** Run API and verify approvals still work

### Phase 2-4:
Continue with helper methods after verifying Phase 1 works.

## 🎯 Final Target
- **Start:** 2,674 lines, 47 methods
- **Target:** ~1,000-1,200 lines, 14-16 methods
- **Reduction:** ~1,500 lines (56% reduction!)

## ⚠️ Important Notes
1. Delete from BOTTOM to TOP to keep line numbers accurate
2. Save after each deletion
3. Test after Phase 1 before continuing
4. Keep the methods marked with ✅
5. Line numbers will shift after each deletion
