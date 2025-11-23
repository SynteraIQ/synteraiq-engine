# Allocation Amount Conversion Review

**Issue:** Cross-utilization allocations are stored with amounts in display units (Lakhs) instead of absolute rupees, causing unit mismatch with budget tables.

**Date:** 2025-11-22

---

## Problem Statement

### Current State (Incorrect)

1. **UI shows amounts in Lakhs ("L")**
   - User selects projects with amounts like `5.0` (meaning ₹5L = ₹500,000)
   - Amounts are stored in `cross_util_initiator_selections` as display units

2. **Allocations stored in display units (WRONG!)**
   ```python
   # In save_hod_cross_util_allocations (capex_activities.py)
   amount = Decimal(str(selection["amount"]))  # 5.0 (Lacs)

   allocation = CrossUtilizationAllocation(
       allocated_amount=amount,  # ❌ Storing 5.0 instead of 500000
       ...
   )
   ```

3. **Budget tables use absolute rupees**
   ```python
   # BudgetAllocation.allocated_amount is in absolute rupees
   budget.allocated_amount = 500000  # ✅ Absolute rupees
   ```

4. **Unit mismatch causes errors**
   - Comparing `allocation.allocated_amount` (5.0 Lacs) with `budget.available_budget` (500000 rupees)
   - Budget reservation fails because `5.0 < 500000` but they're in different units

---

## Root Cause

The `save_hod_cross_util_allocations` activity does not convert amounts from display units (Lakhs) to absolute rupees before storing in allocations.

### Affected Code

**File:** `flow/temporal/activities/capex_activities.py`

```python
@activity.defn(name="save_hod_cross_util_allocations")
async def save_hod_cross_util_allocations(params: Dict[str, Any]) -> Dict[str, Any]:
    # ...
    for selection in project_selections:
        amount = Decimal(str(selection["amount"]))  # ❌ In display units (Lacs)

        allocation = CrossUtilizationAllocation(
            allocated_amount=amount,  # ❌ Should be in absolute rupees
            ...
        )

        # Reserve budget - expects absolute rupees
        await budget_mutation_service.reserve_budget(
            amount=amount,  # ❌ Passing Lacs to method expecting rupees
            ...
        )
```

---

## Solution

### Target State (Correct)

1. **Convert amounts to absolute rupees before storing**
   ```python
   # Get proposal currency from context
   proposal_currency = context.get("proposal_currency", "Lacs")

   # Convert display amount to absolute rupees
   amount_lacs = Decimal(str(selection["amount"]))
   amount_rupees = convert_to_absolute_rupees(amount_lacs, proposal_currency)

   allocation = CrossUtilizationAllocation(
       allocated_amount=amount_rupees,  # ✅ Storing 500000 (rupees)
       ...
   )
   ```

2. **Allocations always in absolute rupees**
   - `CrossUtilizationAllocation.allocated_amount` → Absolute rupees (consistent with `BudgetAllocation`)
   - `CrossUtilizationRequest.requested_amount` → Absolute rupees
   - `CrossUtilizationRequest.total_allocated` → Absolute rupees

3. **Consistent unit throughout**
   - Budget tables: Absolute rupees ✅
   - Allocations: Absolute rupees ✅
   - Proposals: Display units (Lacs) ✅ (for UI display only)

---

## Implementation Plan

### Step 1: Add Currency Conversion Helper

**File:** `flow/temporal/activities/capex_activities.py`

Add helper function:
```python
def _convert_to_absolute_rupees(amount: Decimal, currency: str) -> Decimal:
    """Convert amount from display unit to absolute rupees."""
    normalized = currency.strip().upper() if currency else 'INR'

    if normalized in ['LACS', 'L', 'LAC', 'LAKHS', 'LAKH']:
        return amount * Decimal('100000')  # 1 Lakh = 1,00,000
    elif normalized in ['CR', 'CRORES', 'CRORE']:
        return amount * Decimal('10000000')  # 1 Crore = 1,00,00,000
    else:
        return amount  # Already in rupees
```

### Step 2: Get Proposal Currency from Context

**File:** `core_platform/services/finance/capex/workflow/cross_util_metadata_enricher.py`

Ensure proposal currency is passed to workflow context:
```python
# In enrich_step_with_cross_util_metadata
step['metadata']['proposal_currency'] = proposal.currency  # "Lacs" or "Crores"
```

### Step 3: Convert Amounts in save_hod_cross_util_allocations

**File:** `flow/temporal/activities/capex_activities.py`

Update activity to convert amounts:
```python
# Get proposal currency from context
proposal_currency = context.get("proposal_currency", "Lacs")

for selection in project_selections:
    amount_display = Decimal(str(selection["amount"]))  # In Lacs

    # Convert to absolute rupees
    amount_rupees = _convert_to_absolute_rupees(amount_display, proposal_currency)

    allocation = CrossUtilizationAllocation(
        allocated_amount=amount_rupees,  # ✅ Absolute rupees
        ...
    )

    # Reserve budget - now in correct unit
    await budget_mutation_service.reserve_budget(
        amount=amount_rupees,  # ✅ Absolute rupees
        ...
    )
```

### Step 4: Update CrossUtilizationRequest Creation

**File:** `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

Ensure `requested_amount` is in absolute rupees:
```python
# When creating CrossUtilizationRequest
shortfall_amount = proposal.budget_shortfall  # Already in display units
proposal_currency = proposal.currency  # "Lacs"

# Convert to absolute rupees
requested_amount_rupees = _convert_to_absolute_rupees(
    Decimal(str(shortfall_amount)),
    proposal_currency
)

cross_util_request = CrossUtilizationRequest(
    requested_amount=requested_amount_rupees,  # ✅ Absolute rupees
    ...
)
```

---

## Files to Modify

1. ✅ `flow/temporal/activities/capex_activities.py`
   - Add `_convert_to_absolute_rupees()` helper
   - Update `save_hod_cross_util_allocations()` to convert amounts

2. ✅ `core_platform/services/finance/capex/workflow/cross_util_metadata_enricher.py`
   - Add `proposal_currency` to step metadata

3. ✅ `core_platform/services/finance/capex/workflow/workflow_submission_service.py`
   - Ensure `requested_amount` is converted to absolute rupees

---

## Testing Checklist

- [ ] Test HOD allocation save with Lacs currency
- [ ] Test HOD allocation save with Crores currency
- [ ] Verify `allocated_amount` is stored in absolute rupees
- [ ] Verify budget reservation uses correct amounts
- [ ] Verify `requested_amount` vs `total_allocated` comparison works
- [ ] Verify UI displays amounts correctly (converts back to display units)

---

## Notes

- **Proposal amounts** remain in display units (for UI display)
- **Allocation amounts** must be in absolute rupees (consistent with budget tables)
- **Conversion happens** at the boundary (when saving allocations, when creating requests)
- **UI converts back** to display units for user-friendly display

