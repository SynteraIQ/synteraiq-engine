# Cross-Utilization Single Source of Truth - Testable TODOs

**Date**: 2025-11-29  
**Status**: Ready for Implementation  
**Based On**: `CROSS_UTIL_SINGLE_SOURCE_IMPLEMENTATION.md`

---

## Overview

This document breaks down the implementation plan into **granular, testable TODO items**. Each TODO includes:
- ✅ Specific code change
- ✅ Test criteria
- ✅ Verification steps
- ✅ Expected outcome

---

## Phase 1: Change Reading Strategy

### Task 1.1: Update `_get_donor_departments()` to Read from `current_selections` FIRST

**File**: `core_platform/services/workflow/strategies/approval_matrix_strategy.py`  
**Method**: `_get_donor_departments()` (lines 502-705)

#### TODO 1.1.1: Refactor Reading Priority

**Action**: Move `current_selections` reading logic to be PRIMARY source

**Code Change**:
- Move lines 557-609 (current_selections fallback logic) to be the primary logic (before line 548)
- Keep lines 547-625 as fallback only (backward compatibility)
- Update method docstring to reflect this priority

**Test Criteria**:
- [ ] Method reads from `request.current_selections` FIRST
- [ ] Fallback to `request.allocations` only if `current_selections` is empty/null
- [ ] Logging indicates which source is being used

**Verification Steps**:
1. Add breakpoint at method entry
2. Call with request having `current_selections` populated
3. Verify code path goes through `current_selections` branch
4. Call with request having only `allocations` (no `current_selections`)
5. Verify code path falls back to `allocations` branch

**Expected Outcome**: Method always reads from `current_selections` when available

---

#### TODO 1.1.2: Test with Initiator Selections

**Test Scenario**: Request has initiator selections in `current_selections`, but no allocations yet

**Setup**:
- Create cross-util request with `current_selections` populated (initiator selections)
- No `CrossUtilizationAllocation` records exist yet

**Action**: Call `_get_donor_departments()` during approval chain expansion

**Expected Result**:
- Returns list of donor departments extracted from `current_selections['selections']`
- Each selection's `department_id` is used to identify departments
- No fallback to allocations

**Verification**:
```python
# In test or debugger:
request = await request_repo.get_by_id(request_id)
assert request.current_selections is not None
assert len(request.current_selections.get('selections', [])) > 0

departments = await strategy._get_donor_departments(context)
assert len(departments) > 0
assert all('id' in dept for dept in departments)
```

---

#### TODO 1.1.3: Test with Source HOD Updated Selections

**Test Scenario**: Source HOD has updated selections in `current_selections`

**Setup**:
- Source HOD (resolver='source') has updated `current_selections` via `save_cross_util_allocations`
- `current_selections` contains updated selections with `department_id`
- Allocations may or may not exist

**Action**: Call `_get_donor_departments()` during approval chain expansion

**Expected Result**:
- Returns departments from updated `current_selections`
- Departments match those in Source HOD's selections
- Selection history shows resolver='source'

**Verification**:
```python
# Check selection history shows Source HOD update
assert request.selection_history[-1]['resolver'] == 'source'
assert request.selections_updated_by == source_hod_user_id

# Get donor departments
departments = await strategy._get_donor_departments(context)
# Should match departments in current_selections
```

---

#### TODO 1.1.4: Test with SPG Updated Selections

**Test Scenario**: SPG has updated selections in `current_selections`

**Setup**:
- SPG (resolver='strategic') has updated `current_selections` via `save_cross_util_allocations`
- `current_selections` contains SPG's allocations (may span multiple departments)
- Allocations exist

**Action**: Call `_get_donor_departments()` during approval chain expansion

**Expected Result**:
- Returns departments from updated `current_selections` (SPG's selections)
- Departments may span multiple departments (SPG can allocate from any)
- Selection history shows resolver='strategic'

**Verification**:
```python
# Check selection history shows SPG update
assert request.selection_history[-1]['resolver'] == 'strategic'

# Get donor departments - should match SPG's selections
departments = await strategy._get_donor_departments(context)
# Verify all departments from SPG selections are included
```

---

#### TODO 1.1.5: Test Backward Compatibility (Fallback)

**Test Scenario**: Old request has only allocations, no `current_selections`

**Setup**:
- Request exists from before migration
- `current_selections` is `None` or empty
- `allocations` relationship has active allocations

**Action**: Call `_get_donor_departments()` during approval chain expansion

**Expected Result**:
- Falls back to reading from `request.allocations`
- Extracts donor departments from allocations
- Returns departments successfully

**Verification**:
```python
# Setup old request
request.current_selections = None
# Or: request.current_selections = {}

departments = await strategy._get_donor_departments(context)
# Should use allocations fallback
assert len(departments) > 0
# Verify log shows fallback was used
```

---

### Task 1.2: Update `cross_util_workflow_generator.py` to Read from `current_selections`

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`  
**Method**: `_generate_donor_hod_steps()` (around line 559)

#### TODO 1.2.1: Replace Allocation Repository Call

**Action**: Replace `allocation_repo.find_by_request()` with reading from `request.current_selections`

**Code Change**:
```python
# OLD:
allocations = await self.allocation_repo.find_by_request(request_id)

# NEW:
request = await self.request_repo.get_by_id(request_id)
if not request:
    logger.warning(f"Request {request_id} not found")
    return []

selections = request.current_selections.get('selections', []) if request.current_selections else []
```

**Test Criteria**:
- [ ] No longer calls `allocation_repo.find_by_request()`
- [ ] Loads `CrossUtilizationRequest` directly
- [ ] Reads from `request.current_selections`
- [ ] Handles missing request gracefully
- [ ] Handles empty selections gracefully

**Verification Steps**:
1. Mock `request_repo.get_by_id()` to return request with `current_selections`
2. Call `_generate_donor_hod_steps()`
3. Verify no allocation_repo calls
4. Verify workflow steps generated from selections

**Expected Outcome**: Workflow generator uses `current_selections` as source

---

#### TODO 1.2.2: Test Workflow Generation with Selections

**Test Scenario**: Generate donor HOD steps from `current_selections`

**Setup**:
- Request has `current_selections` with 3 selections (3 different departments)
- Each selection has `department_id`, `project_id`, `amount`

**Action**: Call `_generate_donor_hod_steps()`

**Expected Result**:
- Returns 3 approval steps (one per unique department)
- Each step assigned to respective department HOD
- Step metadata includes department info from selections

**Verification**:
```python
steps = await generator._generate_donor_hod_steps(request_id)
assert len(steps) == 3  # 3 unique departments

# Verify each step has correct department assignment
for step in steps:
    assert step.assignment_path.startswith(f"departments.{dept_id}.head")
    assert step.metadata['department_id'] in department_ids_from_selections
```

---

### Task 1.3: Update `cross_util_preview_service.py` to Read from `current_selections`

**File**: `core_platform/services/finance/capex/workflow/cross_util_preview_service.py`  
**Method**: `generate_preview()` (around line 71)

#### TODO 1.3.1: Replace Allocation Repository Call

**Action**: Replace `allocation_repo.find_by_request()` with reading from `request.current_selections`

**Test Criteria**:
- [ ] No longer calls `allocation_repo.find_by_request()`
- [ ] Reads from `request.current_selections`
- [ ] Preview shows correct project information from selections

**Verification**:
```python
preview = await preview_service.generate_preview(request_id)
# Preview should show projects from current_selections
assert len(preview['allocations']) == len(request.current_selections['selections'])
```

---

### Task 1.4: Update `validate_allocations()` to Validate Based on `current_selections`

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`  
**Method**: `validate_allocations()` (lines 494-522)

#### TODO 1.4.1: Change Validation Logic

**Action**: Validate based on `request.current_selections` instead of allocations

**Test Criteria**:
- [ ] Calculates total from `current_selections['selections']`
- [ ] Compares with `request.requested_amount`
- [ ] Returns correct validation result

**Verification**:
```python
# Test shortfall
request.current_selections = {'selections': [{'amount_abs': 5.0}]}  # 5L
request.requested_amount = Decimal('10.0')  # 10L
is_valid, error = await service.validate_allocations(request_id)
assert is_valid == False
assert 'Shortfall' in error

# Test exact match
request.current_selections = {'selections': [{'amount_abs': 10.0}]}
is_valid, error = await service.validate_allocations(request_id)
assert is_valid == True
```

---

## Phase 2: Change Update Strategy

### Task 2.1: Refactor `save_cross_util_allocations` Activity

**File**: `flow/temporal/activities/capex_activities.py`  
**Method**: `save_cross_util_allocations()` (lines 21-347)

#### TODO 2.1.1: Move SelectionUpdateService Call to Beginning

**Action**: Move `SelectionUpdateService.update_selections()` call to happen BEFORE creating allocations

**Code Change**:
- Move lines 314-325 (selection update) to before line 155 (allocation creation loop)
- Ensure `current_selections` is updated FIRST

**Test Criteria**:
- [ ] `current_selections` is updated before any allocations are created
- [ ] Selection history is recorded with correct resolver type
- [ ] Version number increments

**Verification**:
```python
# Before activity call
request = await request_repo.get_by_id(request_id)
old_version = request.selections_version

# Call activity
await save_cross_util_allocations(params)

# After activity call - reload request
await session.refresh(request)
assert request.current_selections is not None
assert request.selections_version == old_version + 1
assert request.selection_history[-1]['resolver'] == resolver_type
```

---

#### TODO 2.1.2: Create Allocations Based on Updated `current_selections`

**Action**: Read from updated `current_selections` and create allocations based on selections

**Code Change**:
- After updating `current_selections`, reload request
- Loop through `request.current_selections['selections']` to create allocations
- Remove independent allocation creation logic

**Test Criteria**:
- [ ] Allocations are created from selections in `current_selections`
- [ ] Number of allocations matches number of selections
- [ ] Allocation amounts match selection amounts

**Verification**:
```python
# After activity
request = await request_repo.get_by_id(request_id)
selections = request.current_selections['selections']

allocations = await allocation_repo.find_by_request(request_id)
assert len(allocations) == len(selections)

# Verify amounts match
for selection, allocation in zip(selections, allocations):
    assert allocation.allocated_amount == Decimal(str(selection['amount_abs']))
```

---

#### TODO 2.1.3: Test Source HOD Update Flow

**Test Scenario**: Source HOD (resolver='source') updates selections

**Setup**:
- Proposal with cross-util request
- Source HOD approval step active
- Source HOD provides new selections (different from initiator)

**Action**: Call `save_cross_util_allocations` activity with resolver='source'

**Expected Result**:
1. `current_selections` updated FIRST with Source HOD's selections
2. Selection history records resolver='source'
3. Allocations created based on updated `current_selections`
4. Budget reserved for allocations

**Verification**:
```python
# Verify resolver in history
assert request.selection_history[-1]['resolver'] == 'source'
assert request.selections_updated_by == source_hod_user_id

# Verify selections match Source HOD's input
assert len(request.current_selections['selections']) == len(source_hod_selections)

# Verify allocations match
allocations = await allocation_repo.find_by_request(request_id)
assert len(allocations) == len(source_hod_selections)
```

---

#### TODO 2.1.4: Test SPG Update Flow

**Test Scenario**: SPG (resolver='strategic') updates selections

**Setup**:
- Proposal with shortfall after Source HOD allocation
- SPG approval step active (conditional)
- SPG provides additional selections from multiple departments

**Action**: Call `save_cross_util_allocations` activity with resolver='strategic'

**Expected Result**:
1. `current_selections` updated FIRST with SPG's selections
2. Selection history records resolver='strategic'
3. Allocations created based on updated `current_selections`
4. Budget reserved for allocations

**Verification**:
```python
# Verify resolver in history
assert request.selection_history[-1]['resolver'] == 'strategic'
assert request.selections_updated_by == spg_user_id

# Verify selections include SPG's additions
selections = request.current_selections['selections']
# Should have Source HOD selections + SPG additions
assert len(selections) >= len(initial_selections)
```

---

#### TODO 2.1.5: Test Expansion After Source HOD Update

**Test Scenario**: After Source HOD updates, expansion reads from `current_selections`

**Setup**:
- Source HOD updates selections
- Approval chain expansion triggers for donor HODs

**Action**: 
1. Source HOD updates via `save_cross_util_allocations`
2. Approval chain expansion executes
3. `_get_donor_departments()` is called

**Expected Result**:
- Expansion reads from `current_selections` (updated by Source HOD)
- Donor departments extracted from Source HOD's selections
- Donor HOD steps created correctly

**Verification**:
```python
# After Source HOD update
request = await request_repo.get_by_id(request_id)
assert request.current_selections is not None

# Expansion reads from current_selections
departments = await strategy._get_donor_departments(context)
# Should match departments in Source HOD's updated selections
assert len(departments) > 0

# Donor HOD steps created
donor_steps = await strategy._generate_steps_for_level(level_config, ...)
assert len(donor_steps) == len(departments)
```

---

#### TODO 2.1.6: Test Expansion After SPG Update

**Test Scenario**: After SPG updates, expansion reads from updated `current_selections`

**Setup**:
- SPG updates selections (may add new departments)
- Approval chain expansion triggers for donor HODs

**Action**:
1. SPG updates via `save_cross_util_allocations`
2. Approval chain expansion executes
3. `_get_donor_departments()` is called

**Expected Result**:
- Expansion reads from `current_selections` (updated by SPG)
- Donor departments include all departments from SPG's selections
- Donor HOD steps created for all departments

**Verification**:
```python
# After SPG update
request = await request_repo.get_by_id(request_id)
selections = request.current_selections['selections']

# Get unique departments from selections
expected_dept_ids = {sel['department_id'] for sel in selections}

# Expansion reads from current_selections
departments = await strategy._get_donor_departments(context)
actual_dept_ids = {dept['id'] for dept in departments}

# Should match all departments from selections
assert expected_dept_ids == actual_dept_ids
```

---

### Task 2.2: Update `allocate_from_projects()`

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`  
**Method**: `allocate_from_projects()` (lines 525-633)

#### TODO 2.2.1: Update `current_selections` FIRST

**Action**: Update `request.current_selections` FIRST via `SelectionUpdateService` before creating allocations

**Test Criteria**:
- [ ] `current_selections` updated before allocations created
- [ ] Allocations created based on updated `current_selections`

**Verification**: Same as TODO 2.1.1 - 2.1.2

---

## Phase 3: Update API Responses

### Task 3.1: Update Cross-Utilization Mapper

**File**: `api_gateway/mappers/finance/capex/cross_utilization.py`

#### TODO 3.1.1: Read Selections from `current_selections`

**Action**: Change mapper to read selections from `request.current_selections` instead of building from allocations

**Test Criteria**:
- [ ] API response includes `current_selections` field
- [ ] Selections match `request.current_selections['selections']`
- [ ] API response includes `selection_history`
- [ ] API response includes `selections_version`

**Verification**:
```python
# Test API endpoint
response = await client.get(f"/cross-utilization-requests/{request_id}")
data = response.json()

assert 'current_selections' in data
assert data['current_selections'] == request.current_selections['selections']
assert 'selection_history' in data
assert 'selections_version' in data
```

---

#### TODO 3.1.2: Test API Response Format

**Test Scenario**: Verify API response structure

**Expected Response**:
```json
{
  "request": {
    "id": "...",
    "current_selections": {
      "selections": [
        {
          "project_id": "...",
          "project_name": "...",
          "department_id": "...",
          "amount": 5.0,
          "amount_abs": 500000,
          "currency_unit": "Lacs"
        }
      ],
      "total_amount": 5.0,
      "total_amount_abs": 500000,
      "currency_unit": "Lacs"
    },
    "selection_history": [...],
    "selections_version": 2,
    "allocations": [...] // For backward compatibility
  }
}
```

---

### Task 3.2: Update Frontend

#### TODO 3.2.1: Update API Hooks

**Action**: Update frontend API hooks to read from `current_selections` field

**Files**: 
- API hooks in `synteraiq-ui/apps/admin/src/features/playbooks/capex/cross-utilization/api/`

**Test Criteria**:
- [ ] API hooks read from `response.current_selections`
- [ ] Components receive selections from `current_selections`
- [ ] UI displays selections correctly

---

#### TODO 3.2.2: Update Components

**Action**: Update components to use `current_selections` from API response

**Files**:
- `CrossUtilRequestDetail.tsx`
- `ProjectAllocationForm.tsx`
- Any other cross-util components

**Test Criteria**:
- [ ] Components read from `current_selections` field
- [ ] UI displays all selections from `current_selections`
- [ ] Amounts displayed correctly (currency units)

**Verification**:
```typescript
// In component
const { data } = useFetchCrossUtilRequest(requestId);
const selections = data?.current_selections?.selections || [];

// Verify UI renders selections
expect(screen.getByText('Project Name')).toBeInTheDocument();
expect(screen.getByText('₹5.0 L')).toBeInTheDocument();
```

---

## Expansion Logic Integration Tests

### TODO EXP-1: End-to-End Expansion Test (Source HOD)

**Test Scenario**: Complete flow from Source HOD update to donor HOD expansion

**Steps**:
1. Create proposal with cross-util request
2. Initiator selections stored in `current_selections`
3. Source HOD updates selections via `save_cross_util_allocations`
4. Approval chain expansion triggers
5. `_get_donor_departments()` reads from `current_selections`
6. Donor HOD steps created

**Verification**:
```python
# 1. Verify Source HOD update
request = await request_repo.get_by_id(request_id)
assert request.selection_history[-1]['resolver'] == 'source'

# 2. Verify expansion reads from current_selections
departments = await strategy._get_donor_departments(context)
assert len(departments) > 0

# 3. Verify donor HOD steps created
step_runs = await step_run_repo.find_by_workflow_run(workflow_run_id)
donor_steps = [s for s in step_runs if s.step_type == 'approval' and s.parent_group_id]
assert len(donor_steps) == len(departments)
```

---

### TODO EXP-2: End-to-End Expansion Test (SPG)

**Test Scenario**: Complete flow from SPG update to donor HOD expansion

**Steps**:
1. Source HOD has already updated (partial allocation)
2. SPG updates selections to cover shortfall
3. Approval chain expansion triggers
4. `_get_donor_departments()` reads from updated `current_selections`
5. Donor HOD steps created for all departments

**Verification**:
```python
# Verify SPG update
assert request.selection_history[-1]['resolver'] == 'strategic'

# Verify expansion includes all departments (Source HOD + SPG)
departments = await strategy._get_donor_departments(context)
expected_depts = set()
for sel in request.current_selections['selections']:
    expected_depts.add(sel['department_id'])
assert len(departments) == len(expected_depts)
```

---

## Test Summary Checklist

### Phase 1 Tests
- [ ] TODO 1.1.1: Refactor reading priority
- [ ] TODO 1.1.2: Test with initiator selections
- [ ] TODO 1.1.3: Test with Source HOD updated selections
- [ ] TODO 1.1.4: Test with SPG updated selections
- [ ] TODO 1.1.5: Test backward compatibility (fallback)
- [ ] TODO 1.2.1: Replace allocation repository call
- [ ] TODO 1.2.2: Test workflow generation with selections
- [ ] TODO 1.3.1: Replace allocation repository call (preview)
- [ ] TODO 1.4.1: Change validation logic

### Phase 2 Tests
- [ ] TODO 2.1.1: Move SelectionUpdateService call to beginning
- [ ] TODO 2.1.2: Create allocations based on updated current_selections
- [ ] TODO 2.1.3: Test Source HOD update flow
- [ ] TODO 2.1.4: Test SPG update flow
- [ ] TODO 2.1.5: Test expansion after Source HOD update
- [ ] TODO 2.1.6: Test expansion after SPG update
- [ ] TODO 2.2.1: Update allocate_from_projects()

### Phase 3 Tests
- [ ] TODO 3.1.1: Read selections from current_selections (mapper)
- [ ] TODO 3.1.2: Test API response format
- [ ] TODO 3.2.1: Update API hooks (frontend)
- [ ] TODO 3.2.2: Update components (frontend)

### Integration Tests
- [ ] TODO EXP-1: End-to-end expansion test (Source HOD)
- [ ] TODO EXP-2: End-to-end expansion test (SPG)

---

## Test Data Setup

### Test Request with Initiator Selections
```python
request = CrossUtilizationRequest(
    ...,
    current_selections={
        'selections': [
            {
                'project_id': 'project-1',
                'project_name': 'Project A',
                'department_id': 'dept-1',
                'amount': 5.0,
                'amount_abs': 500000,
                'currency_unit': 'Lacs'
            },
            {
                'project_id': 'project-2',
                'project_name': 'Project B',
                'department_id': 'dept-2',
                'amount': 3.0,
                'amount_abs': 300000,
                'currency_unit': 'Lacs'
            }
        ],
        'total_amount': 8.0,
        'total_amount_abs': 800000,
        'currency_unit': 'Lacs'
    },
    selections_version=1
)
```

---

## Notes

- Each TODO is independent and can be tested in isolation
- Tests should verify both happy path and edge cases
- Backward compatibility tests ensure old data still works
- Integration tests verify end-to-end flow

