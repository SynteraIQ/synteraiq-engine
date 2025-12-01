# Idempotent Selection Update - Complete Flow

## 🎯 Complete Selection Journey

The CrossUtilizationRequest tracks the complete selection lifecycle:

```
┌─────────────────────────────────────────────────────┐
│ Version 1: Initiator Selections                    │
│ ─────────────────────────────────────────────────── │
│ Trigger:   Proposal creation                        │
│ Service:   SelectionUpdateService.initialize_       │
│            selections()                              │
│ Resolver:  'initiator'                              │
│ Storage:   current_selections (v1)                  │
│            selection_history = [v1]                  │
└─────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────┐
│ Version 2: Source HOD Reviews/Modifies              │
│ ─────────────────────────────────────────────────── │
│ Trigger:   Source HOD approval step                 │
│ Activity:  save_cross_util_allocations              │
│ Service:   SelectionUpdateService.update_           │
│            selections()                              │
│ Resolver:  'source'                                 │
│ Storage:   current_selections (v2)                  │
│            selection_history = [v1, v2]              │
│ Action:    v1 moves to history                       │
│                                                       │
│ Side Effect: Creates CrossUtilizationAllocation     │
│              records (derived from v2)               │
└─────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────┐
│ Version 3: Central Strategy (SPG) Reviews/Modifies  │
│ ─────────────────────────────────────────────────── │
│ Trigger:   SPG allocation step (if shortfall)       │
│ Activity:  save_cross_util_allocations              │
│ Service:   SelectionUpdateService.update_           │
│            selections()                              │
│ Resolver:  'strategic'                              │
│ Storage:   current_selections (v3)                  │
│            selection_history = [v1, v2, v3]          │
│ Action:    v2 moves to history                       │
│                                                       │
│ Side Effect: Supersedes old allocations, creates    │
│              new CrossUtilizationAllocation records  │
│              (derived from v3)                       │
└─────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────┐
│ Donor HOD Approvals (No Version Change)             │
│ ─────────────────────────────────────────────────── │
│ Trigger:   Donor HOD approval steps                 │
│ Resolver:  'donors'                                 │
│ Action:    Approve/reject v3 selections              │
│ Storage:   current_selections unchanged (still v3)   │
│            selection_history unchanged               │
│                                                       │
│ Note:      Donor HODs don't modify selections,       │
│            they only approve/reject                  │
└─────────────────────────────────────────────────────┘
```

## 🔄 Idempotency Guarantees

### Problem Before Fix

**SelectionUpdateService.update_selections()** was NOT idempotent:

```python
# BEFORE (❌ Not Idempotent)
async def update_selections(...):
    # Always increments version, even if selections unchanged!
    new_version = request.selections_version + 1
    history.append(history_entry)  # Always appends!
```

**Impact of Temporal Retries**:
- Call 1: v1 → v2, add history entry
- Retry:  v2 → v3, add **duplicate** history entry!

Result:
- ❌ Incorrect version numbers
- ❌ Duplicate history entries
- ❌ Audit trail pollution

### Solution After Fix

**SelectionUpdateService.update_selections()** is NOW idempotent:

```python
# AFTER (✅ Idempotent)
async def update_selections(...):
    # Check if selections actually changed
    selections_changed = self._are_selections_different(
        current_selections_list,
        selections
    )

    if not selections_changed:
        logger.info("⏭️  Selections unchanged - skipping update (idempotent)")
        return  # Early return, no version increment!

    # Only update if selections changed
    new_version = request.selections_version + 1
    history.append(history_entry)
```

**Impact of Temporal Retries**:
- Call 1: v1 → v2 (different), add history entry
- Retry:  v2 == v2 (identical), **skip** update!

Result:
- ✅ Correct version numbers
- ✅ No duplicate history entries
- ✅ Clean audit trail

### Idempotency Test

The `_are_selections_different()` method compares selections by:
1. Number of selections
2. Sorted list of `(project_id, amount_abs)` tuples

```python
def _are_selections_different(current, new):
    if len(current) != len(new):
        return True

    # Compare sorted (project_id, amount_abs) tuples
    current_sorted = sorted([(s['project_id'], s['amount_abs']) for s in current])
    new_sorted = sorted([(s['project_id'], s['amount_abs']) for s in new])

    return current_sorted != new_sorted
```

This ensures:
- ✅ Same projects + same amounts = identical (skip)
- ✅ Different projects = different (update)
- ✅ Same projects, different amounts = different (update)
- ✅ Different number of projects = different (update)

## 🔧 save_cross_util_allocations Idempotency

### Problem Before Fix

Early return on empty selections bypassed `SelectionUpdateService`:

```python
# BEFORE (❌ Not Idempotent for Empty Selections)
if not project_selections:
    logger.info("HOD cleared all selections")
    return {  # ← Early return, no update to current_selections!
        "total_allocated": 0,
        "remaining_shortfall": float(requested_amount_rupees),
        ...
    }
```

**Impact**:
- ❌ Empty selections not recorded in `current_selections`
- ❌ Approval chain expansion reads stale data
- ❌ Donor HOD steps created incorrectly

### Solution After Fix

Removed early return, let flow continue to `SelectionUpdateService`:

```python
# AFTER (✅ Idempotent for All Cases)
# No early return!
logger.info(f"💰 Saving allocations | projects={len(project_selections)}")

# Normal flow continues...
# STEP 2: Build enriched_selections (empty list if no projects)
# STEP 3: Update current_selections (even if empty!)
if enriched_selections:
    await selection_service.update_selections(...)
else:
    await selection_service.update_selections(
        new_selections=[],  # ← Empty array clears selections!
        ...
    )
```

**Now**:
- ✅ Empty selections recorded in `current_selections`
- ✅ Approval chain expansion reads correct (empty) state
- ✅ No donor HOD steps created (correct behavior)

## 🎯 Complete Idempotent Flow

### save_cross_util_allocations Activity

```python
async def save_cross_util_allocations(params):
    """
    IDEMPOTENT: Can be called multiple times with same inputs.
    """

    # STEP 1: Determine resolver from step metadata
    resolver = 'source'  # or 'strategic'

    # STEP 2: Build enriched selections
    # (can be empty list if HOD cleared all)

    # STEP 3: Update current_selections FIRST
    # ✅ IDEMPOTENT: Skips if selections unchanged
    await selection_service.update_selections(
        request_id=cross_util_request_id,
        new_selections=enriched_selections,  # or []
        resolver=resolver,
        ...
    )

    # Reload request to get updated current_selections
    await session.refresh(cross_util_request)

    # STEP 4: Create allocations (derived from current_selections)
    # ✅ IDEMPOTENT: Supersedes old allocations first
    existing_allocations = await allocation_repo.find_by_request(...)
    for existing in existing_allocations:
        if existing.status in ['pending', 'approved']:
            existing.status = 'superseded'  # Mark old as superseded

    # Create new allocations from current_selections
    selections = cross_util_request.current_selections.get('selections', [])
    for selection in selections:
        allocation = CrossUtilizationAllocation(...)
        await allocation_repo.create(allocation)
```

### Idempotency Guarantees

1. **Selection Update** (STEP 3):
   - ✅ If called twice with same selections → skips second update
   - ✅ No duplicate history entries
   - ✅ No version increment on retry

2. **Allocation Creation** (STEP 4):
   - ✅ Supersedes old allocations before creating new ones
   - ✅ If called twice → old allocations marked 'superseded' (idempotent status update)
   - ✅ New allocations created from current_selections

3. **Budget Reservations**:
   - ✅ Releases old reservations before creating new ones
   - ✅ If release fails → logs warning, continues (safe)

## 📊 Data Structure

### CrossUtilizationRequest.current_selections (JSONB)

```json
{
  "selections": [
    {
      "project_id": "uuid",
      "project_name": "HR IT System",
      "project_no": "PROJ-001",
      "department_id": "uuid",
      "department_name": "HR",
      "department_code": "HR",
      "amount": 5.0,
      "amount_display": 5.0,
      "amount_abs": 500000.0,
      "currency_unit": "Lacs",
      "allocation_status": "pending"
    }
  ],
  "total_amount": 5.0,
  "total_amount_abs": 500000.0,
  "currency_unit": "Lacs",
  "status": "source",
  "version": 2
}
```

### CrossUtilizationRequest.selection_history (JSONB)

```json
[
  {
    "version": 1,
    "resolver": "initiator",
    "updated_by": "user-uuid",
    "updated_at": "2025-11-30T10:00:00Z",
    "selections": [...],
    "total_amount": 10.0,
    "action": "initialized"
  },
  {
    "version": 2,
    "resolver": "source",
    "updated_by": "hod-uuid",
    "updated_at": "2025-11-30T11:00:00Z",
    "selections": [...],
    "total_amount": 5.0,
    "action": "updated"
  }
]
```

## ✅ Testing Idempotency

### Test Case 1: Retry with Same Selections

```python
# First call
await save_cross_util_allocations({
    "project_selections": [{"project_id": "p1", "amount": 5.0}],
    "allocated_by": "user1",
    "resolver": "source",
    ...
})
# Result: v1 → v2, history entry added

# Retry (Temporal retry with SAME inputs)
await save_cross_util_allocations({
    "project_selections": [{"project_id": "p1", "amount": 5.0}],
    "allocated_by": "user1",
    "resolver": "source",
    ...
})
# Result: v2 == v2, **skipped** (idempotent)
```

### Test Case 2: Retry with Different Selections

```python
# First call
await save_cross_util_allocations({
    "project_selections": [{"project_id": "p1", "amount": 5.0}],
    ...
})
# Result: v1 → v2

# Second call (NOT a retry, different data)
await save_cross_util_allocations({
    "project_selections": [{"project_id": "p1", "amount": 3.0}],  # Different amount!
    ...
})
# Result: v2 → v3, history entry added (correct)
```

### Test Case 3: Empty Selections

```python
# HOD clears all selections
await save_cross_util_allocations({
    "project_selections": [],  # Empty!
    ...
})
# Result:
# - current_selections updated to empty
# - selection_history records the change
# - 0 allocations created
# - shortfall = full requested amount
```

## 🎯 Benefits

1. **True Idempotency**
   - ✅ Temporal can safely retry activities
   - ✅ No duplicate data in selection_history
   - ✅ Correct version numbers

2. **Complete Audit Trail**
   - ✅ Every actual change recorded
   - ✅ No false changes from retries
   - ✅ Clean version history

3. **Correct Expansion**
   - ✅ Approval chain reads current_selections
   - ✅ Empty selections handled correctly
   - ✅ Donor HOD steps created from latest data

4. **Data Integrity**
   - ✅ CrossUtilizationRequest is single source of truth
   - ✅ Allocations derived from current_selections
   - ✅ History preserves all versions

