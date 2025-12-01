# Cross-Utilization Single Source of Truth - Implementation Plan

**Date**: 2025-11-29
**Status**: Ready for Implementation
**Based On**: `CROSS_UTIL_SINGLE_SOURCE_PLAN.md`

---

## Overview

This document provides a detailed, step-by-step implementation plan to make `CrossUtilizationRequest.current_selections` the single source of truth for all cross-utilization reads and updates.

---

## Phase 1: Change Reading Strategy

**Goal**: Make all reads come from `CrossUtilizationRequest.current_selections` as PRIMARY source

### Task 1.1: Update `_get_donor_departments()` to Read from `current_selections` FIRST

**File**: `core_platform/services/workflow/strategies/approval_matrix_strategy.py`
**Method**: `_get_donor_departments()` (lines 502-705)

**Context**: This method is called during **Approval Chain Expansion** for donor HOD steps.
It reads from `current_selections` (updated by Source HOD or SPG) to determine which departments need donor HOD approval.

**Steps**:
1. Move the `current_selections` reading logic (currently in fallback) to be the PRIMARY source
2. Change the priority: Read from `request.current_selections` FIRST
3. Fallback to `request.allocations` only if `current_selections` is empty/null
4. Update docstring to reflect this priority
5. Update logging to indicate which source is being used

**Code Changes**:
- Move lines 557-609 (current_selections fallback logic) to be the primary logic (before line 548)
- Keep lines 547-625 as fallback only
- Update method docstring

**Testing**:
- Test with initiator selections (no allocations yet) → should read from `current_selections`
- Test with Source HOD approved allocations → should read from `current_selections`
- Test with old data (no `current_selections`) → should fallback to `allocations`

---

### Task 1.2: Update `cross_util_workflow_generator.py` to Read from `current_selections`

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`
**Method**: `_generate_donor_hod_steps()` (around line 559)

**Steps**:
1. Remove dependency on `allocation_repo.find_by_request()`
2. Load `CrossUtilizationRequest` instead
3. Read from `request.current_selections.get('selections', [])`
4. Convert selections to the format needed for workflow generation
5. Update method docstring

**Code Changes**:
```python
# OLD:
allocations = await self.allocation_repo.find_by_request(request_id)

# NEW:
request = await self.request_repo.get_by_id(request_id)
if not request:
    logger.warning(f"Request {request_id} not found")
    return []

# Read from current_selections (single source of truth)
selections = request.current_selections.get('selections', []) if request.current_selections else []

if not selections:
    logger.warning(f"No selections found in current_selections for request {request_id}")
    return []

# Convert selections to allocation-like structure for processing
allocations_data = [
    {
        'donor_department_id': UUID(sel.get('department_id')),
        'donor_project_id': UUID(sel.get('project_id')),
        'allocated_amount': Decimal(str(sel.get('amount_abs', sel.get('amount', 0)))),
        # ... other fields
    }
    for sel in selections
    if sel.get('department_id') and sel.get('project_id')
]
```

**Testing**:
- Test workflow generation with selections from `current_selections`
- Verify donor HOD steps are created correctly

---

### Task 1.3: Update `cross_util_preview_service.py` to Read from `current_selections`

**File**: `core_platform/services/finance/capex/workflow/cross_util_preview_service.py`
**Method**: `generate_preview()` (around line 71)

**Steps**:
1. Remove dependency on `allocation_repo.find_by_request()`
2. Load `CrossUtilizationRequest`
3. Read selections from `request.current_selections`
4. Use selections for preview generation
5. Update method docstring

**Code Changes**:
```python
# OLD:
allocations = await self.allocation_repo.find_by_request(request_id)

# NEW:
request = await self.request_repo.get_by_id(request_id)
if not request:
    return None

# Read from current_selections (single source of truth)
selections = request.current_selections.get('selections', []) if request.current_selections else []

# Use selections for preview generation instead of allocations
```

**Testing**:
- Test preview generation with selections from `current_selections`
- Verify preview shows correct project information

---

### Task 1.4: Update `cross_utilization_service.py::get_request_with_allocations()`

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`
**Method**: `get_request_with_allocations()` (lines 473-492)

**Steps**:
1. Keep the method for backward compatibility
2. Add a comment indicating that `current_selections` is the primary source
3. Consider deprecating this method in favor of just `get_request()` if allocations are not needed
4. Or, update to return selections from `current_selections` instead of allocations

**Decision Needed**:
- Should we keep allocations for backward compatibility?
- Or should we return selections from `current_selections`?

**Testing**:
- Test that existing code using this method still works
- Test that selections are available via `request.current_selections`

---

### Task 1.5: Update `cross_utilization_service.py::validate_allocations()`

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`
**Method**: `validate_allocations()` (lines 494-522)

**Steps**:
1. Change to validate based on `request.current_selections` instead of allocations
2. Calculate total from selections in `current_selections`
3. Compare with `request.requested_amount`
4. Update method docstring

**Code Changes**:
```python
# OLD:
request, allocations = await self.get_request_with_allocations(request_id)
total = sum(alloc.allocated_amount for alloc in allocations)

# NEW:
request = await self.request_repo.get_by_id(request_id)
if not request:
    raise ResourceNotFoundException(f"Request not found: {request_id}")

# Validate based on current_selections (single source of truth)
selections = request.current_selections.get('selections', []) if request.current_selections else []
if not selections:
    return False, "No selections found in current_selections"

total = Decimal("0")
for sel in selections:
    amount_abs = sel.get('amount_abs') or sel.get('amount', 0)
    total += Decimal(str(amount_abs))
```

**Testing**:
- Test validation with selections from `current_selections`
- Test shortfall detection
- Test excess allocation detection

---

### Task 1.6: Update `capex_workflow_lifecycle_handler.py::_release_cross_util_allocations()`

**File**: `core_platform/services/finance/capex/workflow/capex_workflow_lifecycle_handler.py`
**Method**: `_release_cross_util_allocations()` (lines 694-728)

**Note**: This method reads allocations for releasing budget reservations. This is acceptable because:
- It's reading allocations for BUDGET OPERATIONS (reserve/release), not for selection data
- Allocations are still needed for budget tracking
- We're only changing SELECTION reads, not allocation reads for budget operations

**Decision**: Keep this as-is (reading from allocations is fine for budget operations)

**Testing**: No changes needed for this method

---

## Phase 2: Change Update Strategy

**Goal**: Make all updates go through `CrossUtilizationRequest.current_selections` FIRST, then derive allocations

### Update Points

Updates to `current_selections` happen at **two key levels**:

1. **Requesting Department Level** (resolver='source')
   - **Who**: Source HOD (Requesting Department HOD)
   - **What**: Can edit/adjust initiator selections
   - **When**: During Source HOD approval step
   - **How**: Updates `current_selections` via `save_cross_util_allocations` activity
   - **Resolver type**: `'source'` (from step metadata)
   - **Location**: `flow/temporal/activities/capex_activities.py::save_cross_util_allocations()`

2. **Central Strategy Level** (resolver='strategic')
   - **Who**: SPG (Strategic Planning Group)
   - **What**: Can allocate/adjust selections (especially for shortfall scenarios)
   - **When**: During SPG approval step (conditional - only if shortfall exists)
   - **How**: Updates `current_selections` via `save_cross_util_allocations` activity
   - **Resolver type**: `'strategic'` (from step metadata)
   - **Location**: `flow/temporal/activities/capex_activities.py::save_cross_util_allocations()`

Both update `CrossUtilizationRequest.current_selections` via `SelectionUpdateService.update_selections()` with the appropriate resolver type for history tracking.

### Expansion Logic After Updates

**Critical Flow**: After Source HOD or SPG updates `current_selections`, the approval chain expansion logic must read from `current_selections` to determine donor departments for Donor HOD steps.

#### Expansion Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│ 1. Source HOD or SPG Updates Selections                     │
│    - User approves/adjusts selections in UI                 │
│    - Calls save_cross_util_allocations activity             │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. Update current_selections (via SelectionUpdateService)   │
│    - Resolver: 'source' (Source HOD) or 'strategic' (SPG)  │
│    - Updates request.current_selections                     │
│    - Records in selection_history                           │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. Create Allocations Based on current_selections           │
│    - Derive allocations from selections                     │
│    - Reserve budget for each allocation                     │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. Approval Chain Expansion Triggers                        │
│    - Workflow executor detects approval_chain step          │
│    - resolver='donors' for donor HOD expansion              │
│    - Calls expand_approval_chain activity                   │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. Read Donor Departments from current_selections           │
│    - _get_donor_departments() called                        │
│    - PRIMARY: Reads from request.current_selections         │
│    - Extracts unique department_id from each selection      │
│    - Returns list of donor departments                      │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 6. Create Donor HOD Steps Dynamically                       │
│    - One ApprovalStep per unique donor department           │
│    - Steps assigned to respective department HODs           │
│    - Steps can execute in parallel or sequentially          │
└─────────────────────────────────────────────────────────────┘
```

#### Detailed Expansion Steps

1. **Source HOD or SPG Updates Selections**
   - **Requesting Department Level** (Source HOD, resolver='source'):
     - Source HOD approves/adjusts initiator selections
     - Can modify amounts or projects
     - Updates affect same department (internal) or other departments (external)
   - **Central Strategy Level** (SPG, resolver='strategic'):
     - SPG allocates for shortfall scenarios
     - Can select projects from ANY department
     - Updates often span multiple departments
   - Both call `save_cross_util_allocations` activity
   - Activity updates `current_selections` via `SelectionUpdateService.update_selections()`
   - Selection history is recorded with resolver type (`'source'` or `'strategic'`)

2. **Approval Chain Expansion Triggers**
   - Workflow executor detects `approval_chain` step (resolver='donors')
   - Location: `definition_executor_workflow.py::_execute_step()` (line 591)
   - Calls `expand_approval_chain` activity
   - Activity: `workflow_persistence.py::expand_approval_chain()`
   - Executes: `ApprovalChainExecutor.expand_and_create_steps()`

3. **Expansion Reads from `current_selections`**
   - `ApprovalMatrixStrategy._get_donor_departments()` is called (line 373)
   - **PRIMARY**: Reads from `request.current_selections` (updated by Source HOD/SPG)
   - **Method**: `approval_matrix_strategy.py::_get_donor_departments()` (line 502)
   - Extracts `department_id` from each selection in `current_selections['selections']`
   - Gets unique donor departments
   - Returns list of departments with `id`, `code`, `name`

4. **Donor HOD Steps Created**
   - Location: `approval_matrix_strategy.py::_generate_steps_for_level()` (line 371)
   - One `ApprovalStep` per unique donor department from `current_selections`
   - Steps created dynamically based on departments in selections
   - Steps are assigned to respective department HODs via assignment_path
   - Steps can execute in parallel or sequentially based on strategy config

#### Key Files in Expansion Logic

- **Expansion Trigger**: `flow/temporal/workflows/definition_executor_workflow.py::_execute_step()` (line 591)
- **Expansion Activity**: `flow/temporal/activities/workflow_persistence.py::expand_approval_chain()`
- **Strategy Execution**: `core_platform/services/workflow/approval_chain_executor.py::expand_and_create_steps()`
- **Donor Department Reading**: `core_platform/services/workflow/strategies/approval_matrix_strategy.py::_get_donor_departments()` (line 502)
- **Step Generation**: `core_platform/services/workflow/strategies/approval_matrix_strategy.py::_generate_steps_for_level()` (line 371 - resolver='donors')

#### Critical Dependency

The expansion logic **depends on** `current_selections` being updated FIRST:
- If `current_selections` is not updated, expansion cannot determine donor departments
- Donor HOD steps will not be created
- Workflow will fail or skip donor approvals

Therefore, Task 2.1 (refactoring `save_cross_util_allocations`) must ensure `current_selections` is updated BEFORE allocations are created.

### Task 2.1: Refactor `save_cross_util_allocations` Activity

**File**: `flow/temporal/activities/capex_activities.py`
**Method**: `save_cross_util_allocations()` (lines 21-347)

**Context**: This activity is called by:
- **Source HOD** (resolver='source') - Requesting Department level
- **SPG** (resolver='strategic') - Central Strategy level

**Steps**:
1. Move `SelectionUpdateService.update_selections()` call to happen BEFORE creating allocations
2. Create allocations based on the updated `current_selections` instead of creating them independently
3. Update the flow order:
   - Step 1: Update `current_selections` FIRST (via SelectionUpdateService)
   - Step 2: Create/update allocations based on `current_selections`
   - Step 3: Reserve budget using allocations

**Detailed Changes**:

**Current Flow** (lines 155-331):
```
1. Loop through project_selections (line 165)
2. Create allocations directly (line 231)
3. Reserve budget (line 237)
4. Update current_selections (line 318)
```

**New Flow**:
```
1. Update current_selections FIRST (move line 318 to before line 165)
   - Build enriched_selections from project_selections
   - Call SelectionUpdateService.update_selections()

2. THEN read from updated current_selections and create allocations
   - Reload request to get updated current_selections
   - Create allocations based on selections in current_selections

3. Reserve budget using allocations (keep as-is)
```

**Code Structure**:
```python
# STEP 1: Update current_selections FIRST (single source of truth)
# This is the PRIMARY update point for both Source HOD and SPG
enriched_selections = []
# ... build enriched_selections from project_selections ...

from core_platform.services.finance.capex.budget.selection_update_service import SelectionUpdateService
selection_service = SelectionUpdateService(session)
await selection_service.update_selections(
    request_id=cross_util_request_id,
    new_selections=enriched_selections,
    currency_unit=proposal_currency,
    updated_by=allocated_by,
    resolver=resolver,  # 'source' for Source HOD, 'strategic' for SPG
    action='updated'
)

# Reload request to get updated current_selections
await session.refresh(cross_util_request)
selections = cross_util_request.current_selections.get('selections', [])

# STEP 2: Create allocations based on current_selections
# Allocations are derived from current_selections (not the other way around)
allocations_created = []
for selection in selections:
    # Create allocation based on selection
    # ... allocation creation logic ...

# STEP 3: Reserve budget (keep existing logic)
# Budget operations still use allocations, but allocations come from current_selections

# NOTE: After this update, approval chain expansion will read from current_selections
# to determine donor departments for donor HOD step creation
```

**Testing**:
- Test that `current_selections` is updated before allocations are created
- Test that allocations match `current_selections`
- Test that selection_history is updated correctly

---

### Task 2.2: Update `cross_utilization_service.py::allocate_from_projects()`

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`
**Method**: `allocate_from_projects()` (lines 525-633)

**Steps**:
1. Update `request.current_selections` FIRST via `SelectionUpdateService`
2. THEN create allocations based on `current_selections`
3. Follow the same pattern as `save_cross_util_allocations`

**Code Changes**:
- Move selection update logic before allocation creation
- Create allocations based on updated `current_selections`

**Testing**:
- Test that selections are updated first
- Test that allocations are created based on selections

---

## Phase 3: Update API Responses

**Goal**: Ensure API responses read from `current_selections` for selection data

### Task 3.1: Update Cross-Utilization Mapper

**File**: `api_gateway/mappers/finance/capex/cross_utilization.py`

**Steps**:
1. Find the mapper method that converts `CrossUtilizationRequest` to response
2. Ensure it reads selections from `request.current_selections` instead of building from allocations
3. Expose `current_selections` prominently in response
4. Also expose `selection_history` for audit purposes

**Code Changes**:
```python
# OLD: Build selections from allocations
allocations = request.allocations or []
selections = [
    {
        'project_id': str(alloc.donor_project_id),
        'amount': float(alloc.allocated_amount),
        # ...
    }
    for alloc in allocations
]

# NEW: Read from current_selections (single source of truth)
selections = request.current_selections.get('selections', []) if request.current_selections else []
selection_history = request.selection_history or []

response = {
    'request': {
        # ... other fields ...
        'current_selections': selections,
        'selection_history': selection_history,
        'selections_version': request.selections_version,
        # ... allocations still exposed for backward compatibility ...
    }
}
```

**Testing**:
- Test API response includes `current_selections`
- Test API response includes `selection_history`
- Verify selections match what's in database

---

### Task 3.2: Update Frontend to Read from `current_selections`

**Files**:
- `synteraiq-ui/apps/admin/src/features/playbooks/capex/cross-utilization/...`

**Steps**:
1. Find all places where frontend reads allocations
2. Update to read from `current_selections` field instead
3. Display selection history if needed

**Files to Check**:
- `CrossUtilRequestDetail.tsx`
- `ProjectAllocationForm.tsx`
- Any other cross-util components

**Changes**:
- Update API hooks to read from `current_selections` field
- Update components to display selections from `current_selections`
- Optionally display `selection_history` for audit trail

**Testing**:
- Test frontend displays selections correctly from `current_selections`
- Test UI updates when selections change

---

## Implementation Order

### Week 1: Phase 1 (Reading Strategy)
1. ✅ Task 1.1: Update `_get_donor_departments()` (HIGHEST PRIORITY - affects donor expansion)
2. ✅ Task 1.2: Update `cross_util_workflow_generator.py`
3. ✅ Task 1.3: Update `cross_util_preview_service.py`
4. ✅ Task 1.4: Update `get_request_with_allocations()` (decision needed)
5. ✅ Task 1.5: Update `validate_allocations()`

### Week 2: Phase 2 (Update Strategy)
1. ✅ Task 2.1: Refactor `save_cross_util_allocations` activity (CRITICAL)
2. ✅ Task 2.2: Update `allocate_from_projects()`

### Week 3: Phase 3 (API/Frontend)
1. ✅ Task 3.1: Update mapper
2. ✅ Task 3.2: Update frontend

---

## Testing Checklist

### Phase 1 Testing
- [ ] Initiator selections stored in `current_selections` are read correctly
- [ ] Source HOD selections updated in `current_selections` are read correctly
- [ ] SPG selections updated in `current_selections` are read correctly
- [ ] Donor HOD expansion reads from `current_selections` correctly
- [ ] Fallback to allocations works for old data (backward compatibility)

### Phase 2 Testing
- [ ] `current_selections` is updated BEFORE allocations are created
- [ ] Allocations match `current_selections` after update
- [ ] Selection history is updated correctly with resolver type ('source' or 'strategic')
- [ ] Budget reservations work correctly after refactoring
- [ ] After Source HOD update, donor HOD expansion can read from `current_selections`
- [ ] After SPG update, donor HOD expansion can read from updated `current_selections`
- [ ] Expansion creates donor HOD steps correctly based on departments in `current_selections`

### Phase 3 Testing
- [ ] API response includes `current_selections`
- [ ] API response includes `selection_history`
- [ ] Frontend displays selections from `current_selections` correctly
- [ ] UI updates correctly when selections change

---

## Rollback Plan

If issues arise:

1. **Phase 1 Rollback**: Keep fallback to `allocations` - this is already built-in
2. **Phase 2 Rollback**: Revert to creating allocations first, then updating `current_selections`
3. **Phase 3 Rollback**: Keep reading from allocations in API responses

The backward compatibility fallbacks ensure we can roll back safely.

---

## Success Criteria

- ✅ All reads come from `CrossUtilizationRequest.current_selections` as PRIMARY source
- ✅ All updates go through `SelectionUpdateService.update_selections()` FIRST
- ✅ Updates happen at **Requesting Department level** (Source HOD, resolver='source') and **Central Strategy level** (SPG, resolver='strategic')
- ✅ Allocations are derived/synced from `current_selections`, not created independently
- ✅ Donor HOD expansion reads from `current_selections` directly via `_get_donor_departments()`
- ✅ Expansion logic correctly determines donor departments from `current_selections` after Source HOD/SPG updates
- ✅ No direct reads from `allocation_repo.find_by_request()` for selection data (only for budget operations)
- ✅ `selection_history` tracks all changes correctly with resolver types ('source', 'strategic')
- ✅ API responses expose `current_selections` prominently
- ✅ Frontend reads from `current_selections`

---

## Key Integration Points

### Update → Expansion Flow

1. **Source HOD (Requesting Department)** or **SPG (Central Strategy)** updates selections
   - Calls `save_cross_util_allocations` activity
   - Activity updates `current_selections` FIRST via `SelectionUpdateService`
   - Allocations are created based on updated `current_selections`

2. **Expansion reads from `current_selections`**
   - Approval chain expansion triggers (resolver='donors')
   - `_get_donor_departments()` reads from `current_selections` as PRIMARY source
   - Extracts donor departments from selections
   - Creates Donor HOD steps dynamically

3. **Critical Dependency Chain**
   - `current_selections` must be updated BEFORE expansion
   - Expansion depends on `current_selections` having `department_id` for each selection
   - Donor HOD steps cannot be created without reading from `current_selections`

### Resolver Types in Updates

- **`resolver='source'`**: Requesting Department level (Source HOD updates)
- **`resolver='strategic'`**: Central Strategy level (SPG updates)
- Both resolver types are tracked in `selection_history` for audit trail

---

## Notes

1. **Budget Operations**: Keep reading allocations for budget reserve/release operations - this is acceptable
2. **Backward Compatibility**: Always maintain fallback to `allocations` for old data
3. **Incremental Migration**: Can be done incrementally, one task at a time
4. **Testing**: Test each phase before moving to the next

