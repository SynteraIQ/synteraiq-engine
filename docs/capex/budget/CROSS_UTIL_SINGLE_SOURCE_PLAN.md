# Cross-Utilization Request as Single Source of Truth

**Date**: 2025-11-29
**Status**: Planning
**Goal**: Make `CrossUtilizationRequest.current_selections` the single source of truth for all reads and updates

---

## Current State

### Problem
Currently, we're reading and updating cross-utilization allocations in multiple ways:
1. **Reading from allocations directly**: `allocation_repo.find_by_request()`, `request.allocations`
2. **Creating allocations first, then updating request**: Allocations created via `allocation_repo.create()`, then `current_selections` updated separately
3. **Inconsistent source**: Some places read from `request.allocations`, some from `current_selections`

### Current Flow Issues

1. **`approval_matrix_strategy.py::_get_donor_departments()`**
   - Reads from `request.allocations` first (line 548)
   - Falls back to `current_selections` only if allocations don't exist
   - Should read from `current_selections` as PRIMARY source

2. **`save_cross_util_allocations` activity**
   - Creates `CrossUtilizationAllocation` records directly (line 231)
   - Then updates `request.current_selections` (line 318)
   - Should update `current_selections` FIRST, then derive allocations

3. **`cross_utilization_service.py`**
   - Multiple methods read directly from `allocation_repo.find_by_request()`
   - Should read from `request.current_selections` instead

4. **`cross_util_workflow_generator.py`**
   - Reads from `allocation_repo.find_by_request()` (line 559)
   - Should read from `request.current_selections`

5. **`cross_util_preview_service.py`**
   - Reads from `allocation_repo.find_by_request()` (line 71)
   - Should read from `request.current_selections`

---

## Target Architecture

### Single Source of Truth Principle
- **`CrossUtilizationRequest.current_selections`** = PRIMARY source of truth for all selection/allocation data
- **`CrossUtilizationAllocation`** records = Derived/synced from `current_selections` (for reporting, budget operations)
- All reads should come from `request.current_selections`
- All updates should go through `SelectionUpdateService.update_selections()`

### Flow

```
1. Step receives selections
   ↓
2. Update CrossUtilizationRequest.current_selections (via SelectionUpdateService)
   ↓
3. SelectionUpdateService records in selection_history
   ↓
4. Create/Update CrossUtilizationAllocation records (derived from current_selections)
   ↓
5. Budget operations (reserve, transfer) use allocations
```

---

## Implementation Plan

### Phase 1: Change Reading Strategy

**Goal**: Make all reads come from `CrossUtilizationRequest.current_selections` as PRIMARY source

#### 1.1 Update `approval_matrix_strategy.py::_get_donor_departments()`

**File**: `core_platform/services/workflow/strategies/approval_matrix_strategy.py`

**Changes**:
- Change priority: Read from `request.current_selections` FIRST
- Fallback to `request.allocations` only if `current_selections` is empty
- Update docstring to reflect this priority

**Current** (line 548):
```python
allocations = request.allocations or []
# ... filter active allocations ...
# Fallback to current_selections if no allocations
```

**New**:
```python
# PRIMARY: Read from current_selections (single source of truth)
if request.current_selections and request.current_selections.get('selections'):
    selections = request.current_selections.get('selections', [])
    # Extract donor departments from selections
    # Return departments
else:
    # FALLBACK: Read from allocations (for backward compatibility only)
    allocations = request.allocations or []
    # Filter and extract departments
```

#### 1.2 Update `cross_util_workflow_generator.py`

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

**Change**: Read from `request.current_selections` instead of `allocation_repo.find_by_request()`

**Current** (line 559):
```python
allocations = await self.allocation_repo.find_by_request(request_id)
```

**New**:
```python
request = await request_repo.get_by_id(request_id)
# Read from current_selections (single source of truth)
selections = request.current_selections.get('selections', []) if request.current_selections else []
# Convert selections to allocation-like structure for processing
```

#### 1.3 Update `cross_util_preview_service.py`

**File**: `core_platform/services/finance/capex/workflow/cross_util_preview_service.py`

**Change**: Read from `request.current_selections` instead of allocations

**Current** (line 71):
```python
allocations = await self.allocation_repo.find_by_request(request_id)
```

**New**:
```python
request = await request_repo.get_by_id(request_id)
selections = request.current_selections.get('selections', []) if request.current_selections else []
# Use selections for preview generation
```

#### 1.4 Update `cross_utilization_service.py`

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`

**Changes**: Update all methods that read from `allocation_repo.find_by_request()`:

- `get_request()` (line 380) - Already reads from request, but should expose `current_selections` prominently
- `validate_allocations()` (line 490) - Should validate based on `current_selections`
- Any other methods reading allocations directly

---

### Phase 2: Change Update Strategy

**Goal**: Make all updates go through `CrossUtilizationRequest.current_selections` FIRST, then derive allocations

#### 2.1 Update `save_cross_util_allocations` activity

**File**: `flow/temporal/activities/capex_activities.py`

**Changes**:
- Update `request.current_selections` FIRST via `SelectionUpdateService.update_selections()`
- THEN create/update `CrossUtilizationAllocation` records based on `current_selections`
- Allocations become derived/synced data, not primary source

**Current Flow** (lines 155-331):
```
1. Create allocations directly (line 231)
2. Reserve budget (line 237)
3. Update current_selections (line 318)
```

**New Flow**:
```
1. Update current_selections FIRST via SelectionUpdateService.update_selections() (line 318)
2. THEN create/update allocations based on current_selections (line 231)
3. Reserve budget using allocations (line 237)
```

#### 2.2 Update `cross_utilization_service.py::allocate_from_projects()`

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`

**Changes**:
- Update `request.current_selections` FIRST
- THEN create allocations based on selections

---

### Phase 3: Update API Responses

**Goal**: Ensure API responses read from `current_selections` for selection data

#### 3.1 Update Mapper

**File**: `api_gateway/mappers/finance/capex/cross_utilization.py`

**Changes**:
- Read selections from `request.current_selections` instead of building from allocations
- Expose `current_selections` prominently in response

#### 3.2 Update Frontend

**Files**:
- `synteraiq-ui/apps/admin/src/features/playbooks/capex/cross-utilization/...`

**Changes**:
- Ensure frontend reads from `current_selections` field in API response
- Display selection history if needed

---

## Key Changes Summary

### Reading (Phase 1)
1. ✅ `approval_matrix_strategy.py::_get_donor_departments()` - Read from `current_selections` FIRST
2. ✅ `cross_util_workflow_generator.py` - Read from `current_selections`
3. ✅ `cross_util_preview_service.py` - Read from `current_selections`
4. ✅ `cross_utilization_service.py` - All methods read from `current_selections`

### Updating (Phase 2)
1. ✅ `save_cross_util_allocations` activity - Update `current_selections` FIRST
2. ✅ `cross_utilization_service.py::allocate_from_projects()` - Update `current_selections` FIRST

### API/Frontend (Phase 3)
1. ✅ Update mappers to expose `current_selections` prominently
2. ✅ Update frontend to read from `current_selections`

---

## Benefits

1. **Single Source of Truth**: `CrossUtilizationRequest.current_selections` is always authoritative
2. **Consistency**: All reads come from same place
3. **History Tracking**: `selection_history` tracks all changes automatically
4. **Audit Trail**: Full history of who changed what, when, and why
5. **Simplicity**: Donor HOD expansion reads from `current_selections` directly

---

## Migration Strategy

### Backward Compatibility
- Keep `allocations` relationship for backward compatibility
- Keep reading from allocations as FALLBACK if `current_selections` is empty
- Gradually migrate all code to use `current_selections` as primary

### Testing
1. Test initiator selections are stored in `current_selections`
2. Test Source HOD updates `current_selections`
3. Test SPG updates `current_selections`
4. Test Donor HOD expansion reads from `current_selections`
5. Test allocations are derived correctly from `current_selections`

---

## Files to Modify

### Phase 1 (Reading)
1. `core_platform/services/workflow/strategies/approval_matrix_strategy.py`
   - `_get_donor_departments()` - Change priority to read from `current_selections` FIRST

2. `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`
   - Replace `allocation_repo.find_by_request()` with `request.current_selections`

3. `core_platform/services/finance/capex/workflow/cross_util_preview_service.py`
   - Replace `allocation_repo.find_by_request()` with `request.current_selections`

4. `core_platform/services/finance/capex/budget/cross_utilization_service.py`
   - Update all methods to read from `request.current_selections`

### Phase 2 (Updating)
1. `flow/temporal/activities/capex_activities.py`
   - Reorder: Update `current_selections` FIRST, then create allocations

2. `core_platform/services/finance/capex/budget/cross_utilization_service.py`
   - `allocate_from_projects()` - Update `current_selections` FIRST

### Phase 3 (API/Frontend)
1. `api_gateway/mappers/finance/capex/cross_utilization.py`
   - Expose `current_selections` prominently

2. Frontend components (if needed)
   - Ensure they read from `current_selections` field

---

## Success Criteria

- ✅ All reads come from `CrossUtilizationRequest.current_selections` as PRIMARY source
- ✅ All updates go through `SelectionUpdateService.update_selections()` FIRST
- ✅ Allocations are derived/synced from `current_selections`, not created independently
- ✅ Donor HOD expansion reads from `current_selections` directly
- ✅ No direct reads from `allocation_repo.find_by_request()` for selection data
- ✅ `selection_history` tracks all changes correctly

