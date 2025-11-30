# Diagnosis: CrossUtilizationRequest Not Storing Initiator Selections

## Issue
The `CrossUtilizationRequest` entity does not have a field to store initiator selections. Initiator selections are currently only stored on `CapExProposal`.

## Current State

### CapExProposal Entity
- ✅ Has `cross_util_initiator_selections` (JSONB field)
- Stores initiator's project selections in account currency units

### CrossUtilizationRequest Entity
- ❌ Does NOT have `initiator_selections` field
- Only has:
  - `allocations` relationship (CrossUtilizationAllocation records)
  - `total_allocated` (sum of allocations)
  - Other metadata fields

## Impact

1. **Source of Truth Issue**: Currently, initiator selections live on the proposal, but the request should be the single source of truth for all allocation-related data.

2. **Step Updates**: When Source HOD or SPG adjust allocations, they update `CrossUtilizationAllocation` records, but there's no field to store the "current selections" state on the request itself.

3. **Donor HOD Expansion**: The `_get_donor_departments` method tries to read from `request.allocations`, but if no allocations exist yet (before Source HOD approval), there's no way to get the initial initiator selections.

## Recommended Solution

### Option 1: Add `initiator_selections` field to CrossUtilizationRequest (Recommended)
- Add JSONB field `initiator_selections` to store current project selections
- Copy from proposal when request is created
- Update this field when Source HOD/SPG modify allocations
- Use as source of truth for all steps

### Option 2: Use allocations as source of truth
- Only rely on `CrossUtilizationAllocation` records
- Create initial allocations from initiator selections when request is created
- All steps update allocations only

## Database Schema Check

To verify in database:
```sql
-- Check if field exists
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_name = 'cross_utilization_requests'
  AND column_name LIKE '%selection%';

-- Check proposal selections
SELECT id, cross_util_initiator_selections
FROM capex_proposals
WHERE cross_util_type IS NOT NULL
LIMIT 5;

-- Check request structure
\d cross_utilization_requests
```

## Files to Modify (if implementing Option 1)

1. `core_platform/entities/finance/capex/cross_utilization_request.py`
   - Add `initiator_selections: Mapped[Optional[dict]]` field (JSONB)

2. `core_platform/services/finance/capex/budget/cross_utilization_service.py`
   - Update `create_request()` to accept and store `initiator_selections`

3. `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
   - Copy `proposal.cross_util_initiator_selections` to request when creating request

4. `flow/temporal/activities/capex_activities.py`
   - Update `save_cross_util_allocations` to update `request.initiator_selections` when allocations change

5. Create migration to add the field to database

