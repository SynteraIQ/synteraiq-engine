# AOP Budget Fields Fix - Implementation Summary

**Date:** 2025-11-20
**Author:** Claude Code
**Status:** Completed

## Problem Statement

The AOP system had several issues with budget field semantics:

1. **Historical "approved" values not flowing correctly** - When uploading FY25 data with approved=₹33 Cr but planned=0, the available budget showed 0 instead of showing that the budget was already allocated.

2. **No constraints on "approved" field** - The "approved" field was intended for historical years only (FY ≤ 2025) but had no enforcement.

3. **Deprecated columns still in use** - `allocated_amount` and `reserved_amount` in `aop_project_years` table were deprecated in favor of `budget_allocations` table but not marked as such.

4. **Missing total_likely calculation** - The "likely" field (sum of FY likely values for board approval) was collected per year but never aggregated to show total.

## Changes Made

### 1. Fixed Historical Year Upload Logic

**File:** `core_platform/services/finance/capex/aop/aop_project_service.py`
**Lines:** 1067-1145

**Changes:**
- Added logic to detect historical vs current/future fiscal years
- For historical years (FY < current_fiscal_year):
  - Use `approved` as `total_budget` in budget_allocations
  - Set `allocated_amount = approved` (already allocated in the past)
- For current/future years (FY >= current_fiscal_year):
  - Use `planned` as `total_budget`
  - Set `allocated_amount = 0` (new allocations)

**Result:**
```python
# Before (FY25 historical):
budget_allocation(
    total_budget = 0,        # ← Wrong! from planned=0
    allocated_amount = 33Cr  # ← from approved
)
# available = 0 - 33Cr = -33Cr ❌

# After (FY25 historical):
budget_allocation(
    total_budget = 33Cr,     # ← Correct! from approved
    allocated_amount = 33Cr  # ← from approved
)
# available = 33Cr - 33Cr = 0 ✅ (already allocated)
```

### 2. Added Fiscal Year Constraints

**File:** `core_platform/entities/finance/capex/aop_project.py`
**Line:** 240

**Changes:**
- Updated `approved` column comment to clarify it's for **HISTORICAL YEARS ONLY (FY ≤ 2025)**
- Added documentation that current/future years should use `planned` instead

### 3. Deprecated allocated/reserved Columns

**File:** `core_platform/entities/finance/capex/aop_project.py`
**Lines:** 243-244

**Changes:**
- Marked `allocated_amount` and `reserved_amount` columns as **⚠️ DEPRECATED**
- Updated comments to direct developers to use `budget_allocations` table via `aop_project_years_with_budget` view
- These fields are computed from budget_allocations table, not written directly

**Architecture:**
```
Single Source of Truth: budget_allocations table
    ↓
View: aop_project_years_with_budget (computes allocated/reserved)
    ↓
Entity: AOPProjectYear (properties read from view)
    ↓
Mapper: Uses entity properties
    ↓
API Response: Returns computed values
```

### 4. Added total_likely Calculation

**Files Modified:**
- `api_gateway/mappers/finance/capex/aop_mapper.py` (Lines 233, 255, 279, 308, 314, 331, 338)
- `api_gateway/contracts/v1/finance/capex/aop.py` (Lines 390, 398, 408-409)

**Changes:**
- Added `raw_total_likely` calculation (sum of `year.likely` across all years)
- Added `total_likely` raw value field to response
- Added `total_likely_display` formatted display field
- Updated logging to include likely values

**Result:**
```json
{
  "total_likely": 330000000.0,
  "total_likely_display": "₹33 Cr"
}
```

### 5. Added Missing Display Fields

**File:** `api_gateway/contracts/v1/finance/capex/aop.py`
**Lines:** 408-413

**Changes:**
- Added `total_planned_display` (was missing, causing validation errors)
- Added `total_approved_display` (was missing, causing validation errors)
- These match what the mapper was already setting but contract was missing

## Field Semantics Summary

| Field | Scope | Purpose | Source |
|-------|-------|---------|--------|
| **planned** | Per year | Budget planned for the year | AOP Excel upload |
| **approved** | Per year (historical only) | Historical approved budget (FY ≤ 2025) | AOP Excel upload |
| **likely** | Per year | Expected/probable budget amount | AOP Excel upload |
| **total_likely** | Project total | Sum of likely across years (for board approval) | Calculated by mapper |
| **allocated_amount** | Per year | ⚠️ DEPRECATED - Use budget_allocations table | Computed from budget_allocations |
| **reserved_amount** | Per year | ⚠️ DEPRECATED - Use budget_allocations table | Computed from budget_allocations |
| **available_amount** | Per year | Available budget = planned - allocated - reserved - actuals | Computed property |

## Testing Recommendations

1. **Historical Year Upload (FY25)**
   - Upload AOP with "Previously Approved Value for FY25" = ₹33 Cr
   - Verify `budget_allocation` created with:
     - `total_budget = ₹33 Cr`
     - `allocated_amount = ₹33 Cr`
   - Verify `available_budget = ₹0` (already allocated)

2. **Current Year Upload (FY26)**
   - Upload AOP with "Value for FY26" = ₹50 Cr
   - Verify `budget_allocation` created with:
     - `total_budget = ₹50 Cr`
     - `allocated_amount = ₹0`
   - Verify `available_budget = ₹50 Cr`

3. **Total Likely Calculation**
   - Upload multi-year AOP with FY25 likely=₹10Cr, FY26 likely=₹8Cr
   - Verify API response includes:
     - `total_likely = 18000000`
     - `total_likely_display = "₹18 Cr"`

4. **Proposal Workflow**
   - Create and approve proposal for ₹5 Cr
   - Verify `budget_allocations.allocated_amount` increases by ₹5 Cr
   - Verify `aop_project_years.allocated_amount` is NOT updated directly
   - Verify view `aop_project_years_with_budget` reflects the change

## Migration Notes

**No database migration required** - All changes are application-level logic and documentation updates.

The deprecated columns (`allocated_amount`, `reserved_amount`) are kept for backwards compatibility but developers are warned not to write to them directly.

## Files Changed

1. `/core_platform/services/finance/capex/aop/aop_project_service.py` - Historical year logic
2. `/core_platform/entities/finance/capex/aop_project.py` - Field comments and deprecation
3. `/api_gateway/mappers/finance/capex/aop_mapper.py` - total_likely calculation
4. `/api_gateway/contracts/v1/finance/capex/aop.py` - Response fields

## Related Documentation

- `/docs/architecture/BUDGET_TRACKING_REFACTORING.md` - Budget tracking architecture
- `/docs/capex/budget/BUDGET_ARCHITECTURE.md` - Budget system overview
- Migration `983538b9bdbf` - Created `aop_project_years_with_budget` view

## Business Impact

### Before
- Historical approved budgets showed as "negative available" or zero
- Confusing semantics around approved vs allocated
- Missing total_likely for board approval process
- Two sources of truth for allocated/reserved amounts

### After
- ✅ Historical budgets correctly show as fully allocated
- ✅ Clear distinction: approved (historical) vs planned (current/future)
- ✅ Total likely displayed for board approval workflow
- ✅ Single source of truth: budget_allocations table
- ✅ View-based architecture ensures consistency
