# Cross-Utilization End-to-End Testing Checklist

## Prerequisites

1. ✅ Backend running with all changes applied
2. ✅ Frontend running with all changes applied
3. ✅ Database migrated and schema up to date
4. ✅ Temporal worker running
5. ✅ Test data available (departments, projects, budgets)

## Test Scenario 1: Initiator Creates Request with Selections

### Steps
1. Create a new cross-utilization request
2. Enter shortfall amount (e.g., 10 Lacs)
3. Select projects and allocate amounts
4. Submit the request

### Expected Results
- ✅ `CrossUtilizationRequest.current_selections` contains initiator selections
- ✅ `selection_history` has entry with `resolver='initiator'`
- ✅ `selections_version` = 1
- ✅ Request status = "pending_source_hod_approval" (or similar)

### Verification Queries
```sql
SELECT
    id,
    current_selections,
    selection_history,
    selections_version
FROM cross_utilization_requests
WHERE id = '<request_id>';
```

### Logs to Check
- Look for: `✅ Updated request.current_selections FIRST with X selections (resolver=initiator)`

---

## Test Scenario 2: Source HOD Modifies and Approves

### Steps
1. Source HOD opens approval dialog
2. View initiator selections (should be pre-populated)
3. Modify selections (add/remove projects, change amounts)
4. Add approval comment
5. Click "Approve & Allocate"

### Expected Results
- ✅ API receives `project_selections` in request body
- ✅ Service logs: `💰 Including X project selections in approval signal`
- ✅ Temporal receives signal with `project_selections`
- ✅ `current_selections` updated with Source HOD selections
- ✅ `selection_history` has new entry with `resolver='source'`
- ✅ `selections_version` incremented (e.g., 2)
- ✅ `CrossUtilizationAllocation` records created matching new selections
- ✅ Workflow context updated: `remaining_shortfall` calculated

### Verification Queries
```sql
-- Check current_selections updated
SELECT
    id,
    current_selections->'selections' as selections,
    selections_version,
    jsonb_array_length(selection_history) as history_count
FROM cross_utilization_requests
WHERE id = '<request_id>';

-- Check allocations match selections
SELECT
    cua.id,
    cua.donor_project_id,
    cua.allocated_amount,
    cua.donor_department_id,
    cua.status
FROM cross_utilization_allocations cua
WHERE cua.request_id = '<request_id>'
ORDER BY cua.created_at DESC;
```

### Logs to Check
- `💰 Including X project selections in approval signal`
- `✅ Updated request.current_selections FIRST with X selections (resolver=source)`
- `✅ Found X unique donor departments from Y selections`

---

## Test Scenario 3: Conditional SPG Step (if shortfall exists)

### Steps
1. After Source HOD approval, if shortfall > 0
2. SPG opens approval dialog
3. View Source HOD selections (should be pre-populated)
4. Modify selections if needed
5. Approve

### Expected Results
- ✅ SPG step executes only if `remaining_shortfall > 0` (conditional step)
- ✅ `current_selections` updated with SPG selections
- ✅ `selection_history` has new entry with `resolver='strategic'`
- ✅ `selections_version` incremented
- ✅ Allocations updated to match SPG selections
- ✅ Donor HOD steps created based on updated `current_selections`

### Verification
- Check conditional evaluation: `remaining_shortfall` from context
- Verify SPG step status changes from `waiting` → `completed`
- Check donor departments read from `current_selections` (not allocations)

---

## Test Scenario 4: Donor HOD Expansion

### Steps
1. After Source HOD or SPG approval
2. Workflow expands donor HOD steps dynamically
3. Check donor HOD steps created

### Expected Results
- ✅ `ApprovalMatrixStrategy._get_donor_departments()` reads from `current_selections`
- ✅ Donor HOD steps created for departments in `current_selections`
- ✅ Each donor HOD step has correct `department_id` in metadata
- ✅ No fallback to `allocations` (removed backward compatibility)

### Verification Queries
```sql
-- Check departments from current_selections
SELECT DISTINCT
    jsonb_array_elements(current_selections->'selections')->>'department_id' as dept_id
FROM cross_utilization_requests
WHERE id = '<request_id>';

-- Check donor HOD steps created
SELECT
    id,
    name,
    metadata->>'department_id' as dept_id,
    metadata->>'resolver' as resolver,
    status
FROM workflow_step_runs
WHERE workflow_run_id = '<run_id>'
  AND metadata->>'resolver' = 'donors';
```

### Logs to Check
- `📋 Reading from current_selections: Found X selections`
- `✅ Found X unique donor departments from Y selections`
- Should NOT see: `falling back to allocations` (backward compatibility removed)

---

## Test Scenario 5: Donor HOD Approves

### Steps
1. Donor HOD opens approval dialog
2. View project selections for their department
3. Modify if allowed
4. Approve

### Expected Results
- ✅ `current_selections` updated with Donor HOD selections (if modified)
- ✅ `selection_history` has new entry with `resolver='donors'`
- ✅ Allocations updated for that donor department

---

## Test Scenario 6: Idempotency (Temporal Retry)

### Steps
1. Trigger a Temporal retry (simulate failure/recovery)
2. Same `project_selections` processed again

### Expected Results
- ✅ `SelectionUpdateService` detects no changes (idempotency check)
- ✅ `selections_version` NOT incremented if selections identical
- ✅ `selection_history` NOT appended if selections identical
- ✅ No duplicate allocations created

### Verification
- Check `_are_selections_different()` method logs
- Verify version number stays same on retry with identical data

---

## Test Scenario 7: Empty Selections (Clear All)

### Steps
1. HOD opens approval dialog
2. Removes all project selections (clear all)
3. Approves with empty selections

### Expected Results
- ✅ `current_selections` cleared (empty array)
- ✅ `selection_history` records the clear action
- ✅ `remaining_shortfall` = full requested amount
- ✅ No allocations created

### Verification
```sql
SELECT
    current_selections->'selections' as selections,
    jsonb_array_length(current_selections->'selections') as count
FROM cross_utilization_requests
WHERE id = '<request_id>';
-- Should return empty array []
```

---

## Test Scenario 8: API Response Format

### Steps
1. Fetch cross-utilization request via API
2. Check response structure

### Expected Results
- ✅ Response includes `current_selections` field
- ✅ Response includes `selection_history` field
- ✅ Selections structure matches expected format

### API Endpoint
```
GET /api/v1/playbooks/{slug}/cross-utilization/{request_id}
```

### Response Structure
```json
{
  "current_selections": {
    "selections": [...],
    "version": 2,
    "currency_unit": "Lacs"
  },
  "selection_history": [
    {
      "version": 1,
      "resolver": "initiator",
      "selections": [...],
      "updated_at": "..."
    },
    {
      "version": 2,
      "resolver": "source",
      "selections": [...],
      "updated_at": "..."
    }
  ]
}
```

---

## Test Scenario 9: Frontend UI Display

### Steps
1. Open cross-utilization request detail page
2. View current selections
3. View selection history

### Expected Results
- ✅ UI reads from `current_selections` (not `allocations`)
- ✅ Selection history displayed correctly
- ✅ Pre-populates dialog with `current_selections` when opening approval

---

## Test Scenario 10: Error Handling

### Steps
1. Send approval without `project_selections` (non-cross-util approval)
2. Send approval with invalid `project_selections` format

### Expected Results
- ✅ Non-cross-util approvals work without `project_selections` (optional field)
- ✅ Invalid format returns validation error
- ✅ Service handles missing `project_selections` gracefully

---

## Critical Path Verification

### End-to-End Flow Checkpoints

1. **UI → API**
   - [ ] `project_selections` in request body
   - [ ] API endpoint receives and validates

2. **API → Service**
   - [ ] Service method called with `project_selections`
   - [ ] Signal data includes `project_selections`

3. **Service → Temporal**
   - [ ] Temporal signal received
   - [ ] `ApprovalDecision` created with `project_selections`

4. **Temporal → Activity**
   - [ ] Activity receives `project_selections` in params
   - [ ] `SelectionUpdateService` called
   - [ ] `current_selections` updated FIRST

5. **Activity → Database**
   - [ ] `current_selections` saved
   - [ ] `selection_history` appended
   - [ ] Allocations derived from `current_selections`

6. **Expansion**
   - [ ] `_get_donor_departments()` reads from `current_selections`
   - [ ] Donor HOD steps created correctly

---

## Common Issues to Watch For

### Issue 1: `project_selections` Not Received
**Symptoms**: Empty selections in activity
**Debug**: Check API request body, service logs for signal data

### Issue 2: `current_selections` Not Updated
**Symptoms**: Selections stuck at initiator version
**Debug**: Check `SelectionUpdateService` logs, verify resolver type

### Issue 3: Allocations Don't Match Selections
**Symptoms**: Mismatch between `current_selections` and `CrossUtilizationAllocation`
**Debug**: Verify allocations derived from `current_selections` after update

### Issue 4: Donor Departments Wrong
**Symptoms**: Wrong donor HODs or missing departments
**Debug**: Check `_get_donor_departments()` logs, verify no fallback to allocations

### Issue 5: Idempotency Failure
**Symptoms**: Duplicate history entries on retry
**Debug**: Check `_are_selections_different()` comparison logic

---

## Success Criteria

✅ All test scenarios pass
✅ No backward compatibility fallbacks triggered
✅ `current_selections` is single source of truth throughout
✅ End-to-end flow works from UI to database
✅ Idempotency ensures safe retries
✅ Logs provide clear audit trail

---

## Rollback Plan (if needed)

If critical issues found:
1. Database: `current_selections` field remains, can rebuild from `selection_history`
2. API: `project_selections` is optional, existing approvals still work
3. Service: Signal handling graceful degradation if `project_selections` missing
4. Activity: Falls back to empty selections if not provided

