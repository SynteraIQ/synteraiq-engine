# AOP Amount Fields Audit - Display Fields Mapping

**Date:** 2025-11-20
**Purpose:** Ensure every amount field has a corresponding _display field for UI consumption

## Summary

✅ **ALL AMOUNT FIELDS NOW HAVE DISPLAY COUNTERPARTS**

## Field Mapping by Response Type

### 1. AOPProjectYearResponse (Per Fiscal Year)

**File:** `api_gateway/contracts/v1/finance/capex/aop.py:301-344`

| Amount Field | Display Field | Description | Line |
|-------------|---------------|-------------|------|
| ✅ `planned` | ✅ `planned_display` | Planned budget for the year | 327 |
| ✅ `actuals_till_date` | ✅ `actuals_till_date_display` | Actual spend till date | 328 |
| ✅ `estimate` | ✅ `estimate_display` | Estimated remaining | 329 |
| ✅ `likely` | ✅ `likely_display` | Likely total amount | 330 |
| ✅ `approved` | ✅ `approved_display` | Approved amount (historical only) | 331 |
| ✅ `reserved` | ✅ `reserved_display` | Reserved for pending proposals | 334 |
| ✅ `allocated` | ✅ `allocated_display` | Allocated to approved proposals | 335 |
| ✅ `available_budget` | ✅ `available_budget_display` | Available for new proposals | 336 |

**Mapper:** `api_gateway/mappers/finance/capex/aop_mapper.py:to_year_response()` (Lines 110-117)

All display fields are set using `cls.format_currency(amount, currency)` which:
- Formats in Indian currency notation (Lakhs/Crores)
- Shows ₹ symbol for INR
- Auto-scales (e.g., "₹10.5 L", "₹2.3 Cr")

### 2. AOPProjectResponse (Project Totals)

**File:** `api_gateway/contracts/v1/finance/capex/aop.py:352-450`

#### Core Budget Fields

| Amount Field | Display Field | Description | Line |
|-------------|---------------|-------------|------|
| ✅ `total_budget` | ✅ `total_budget_display` | Total budget across years | 394 |
| ✅ `total_planned` | ✅ `total_planned_display` | Sum of planned amounts | 415 |
| ✅ `total_approved` | ✅ `total_approved_display` | Sum of approved amounts | 416 |
| ✅ `total_likely` | ✅ `total_likely_display` | Sum of likely amounts (for board approval) | 405 |
| ✅ `total_actuals` | ✅ `total_actuals_display` | Sum of actual spend | 420 |
| ✅ `balance` | ✅ `balance_display` | Remaining budget (planned - actuals) | 407 |

#### Budget Breakdown Fields

| Amount Field | Display Field | Description | Line |
|-------------|---------------|-------------|------|
| ✅ `total_allocated` | ✅ `total_allocated_display` | Total allocated to proposals | 417 |
| ✅ `total_reserved` | ✅ `total_reserved_display` | Total reserved by pending proposals | 418 |
| ✅ `total_available` | ✅ `total_available_display` | Total available for new proposals | 419 |

#### Other Amount Fields

| Amount Field | Display Field | Description | Line |
|-------------|---------------|-------------|------|
| ✅ `project_cost` | ✅ `project_cost_display` | Original cost from Excel (reference only) | 382 |

**Mapper:** `api_gateway/mappers/finance/capex/aop_mapper.py:to_project_response()` (Lines 307-320)

All project-level display fields use `cls.format_currency(amount, currency)`.

### 3. Array Fields

| Field | Type | Description |
|-------|------|-------------|
| ✅ `years` | `List[AOPProjectYearResponse]` | Array of year allocations with all display fields |

**Mapper:** Lines 207-210 - Each year in the array has all 8 display fields populated

## Naming Conventions

### Consistent Pattern

**Raw Value Fields:**
```python
planned: Decimal = Decimal("0")
total_budget: float = 0.0
```

**Display Fields:**
```python
planned_display: Optional[str] = Field(None, description="...")
total_budget_display: Optional[str] = Field(None, description="...")
```

### Format Examples

**Lakhs (1-99 lakhs):**
```json
{
  "planned": 5000000.0,
  "planned_display": "₹50 L"
}
```

**Crores (1 crore+):**
```json
{
  "total_budget": 125000000.0,
  "total_budget_display": "₹12.5 Cr"
}
```

**Small amounts (< 1 lakh):**
```json
{
  "estimate": 50000.0,
  "estimate_display": "₹50,000"
}
```

**Zero:**
```json
{
  "reserved": 0.0,
  "reserved_display": "₹0"
}
```

## UI Integration Guidelines

### 1. Always Use Display Fields for UI

❌ **WRONG:**
```typescript
// Don't format in UI
<Text>{`₹${project.total_budget.toLocaleString()}`}</Text>
```

✅ **CORRECT:**
```typescript
// Use pre-formatted display field
<Text>{project.total_budget_display}</Text>
```

### 2. Use Raw Values for Calculations

❌ **WRONG:**
```typescript
// Don't parse display strings
const budget = parseFloat(project.total_budget_display.replace(/[₹,L Cr]/g, ''))
```

✅ **CORRECT:**
```typescript
// Use raw values for calculations
const budget = project.total_budget
const available = project.total_available
const percentage = (available / budget) * 100
```

### 3. Conditional Display

```typescript
// Show different UI based on availability
if (year.available_budget > 0) {
  return (
    <Badge color="success">
      Available: {year.available_budget_display}
    </Badge>
  )
} else {
  return (
    <Badge color="warning">
      Fully Allocated: {year.allocated_display}
    </Badge>
  )
}
```

## Backend Formatting Logic

**File:** `api_gateway/mappers/base_display_mapper.py:format_currency()`

### Indian Currency Format Rules

```python
def format_currency(amount: float, currency: str = "INR") -> str:
    if amount >= 10000000:  # 1 Crore or more
        value = f"{amount / 10000000:.4f}".rstrip('0').rstrip('.')
        return f"₹{value} Cr"

    elif amount >= 100000:  # 1 Lakh or more
        value = f"{amount / 100000:.4f}".rstrip('0').rstrip('.')
        return f"₹{value} L"

    elif amount >= 1000:  # 1 Thousand or more
        value = f"{amount / 1000:.2f}".rstrip('0').rstrip('.')
        return f"₹{value}K"

    else:
        return f"₹{amount:,.0f}"
```

### Precision Rules

- **Crores & Lakhs:** Up to 4 decimal places, trailing zeros removed
- **Thousands:** Up to 2 decimal places, trailing zeros removed
- **Below 1000:** Whole number with comma separators

### Examples

| Raw Amount | Formatted Display | Notes |
|-----------|------------------|-------|
| 330000000 | ₹33 Cr | 33 Crores |
| 125000000 | ₹12.5 Cr | 12.5 Crores |
| 5000000 | ₹50 L | 50 Lakhs |
| 1050000 | ₹10.5 L | 10.5 Lakhs |
| 50000 | ₹50K | 50 Thousand |
| 999 | ₹999 | Below 1K |
| 0 | ₹0 | Zero |

## API Response Structure

### Complete Example

```json
{
  "id": "uuid",
  "name": "IT Infrastructure Upgrade",
  "fiscal_year": 2025,

  // Project-level totals (raw values)
  "total_budget": 330000000.0,
  "total_planned": 330000000.0,
  "total_approved": 0.0,
  "total_likely": 300000000.0,
  "total_actuals": 0.0,
  "balance": 330000000.0,
  "total_allocated": 0.0,
  "total_reserved": 0.0,
  "total_available": 330000000.0,

  // Project-level display fields (UI-ready)
  "total_budget_display": "₹33 Cr",
  "total_planned_display": "₹33 Cr",
  "total_approved_display": "₹0",
  "total_likely_display": "₹30 Cr",
  "total_actuals_display": "₹0",
  "balance_display": "₹33 Cr",
  "total_allocated_display": "₹0",
  "total_reserved_display": "₹0",
  "total_available_display": "₹33 Cr",

  // Year-by-year breakdown
  "years": [
    {
      "fiscal_year": 2025,

      // Year-level raw values
      "planned": 150000000.0,
      "actuals_till_date": 0.0,
      "estimate": 0.0,
      "likely": 140000000.0,
      "approved": 0.0,
      "reserved": 0.0,
      "allocated": 0.0,
      "available_budget": 150000000.0,

      // Year-level display fields
      "planned_display": "₹15 Cr",
      "actuals_till_date_display": "₹0",
      "estimate_display": "₹0",
      "likely_display": "₹14 Cr",
      "approved_display": "₹0",
      "reserved_display": "₹0",
      "allocated_display": "₹0",
      "available_budget_display": "₹15 Cr"
    },
    {
      "fiscal_year": 2026,
      "planned": 180000000.0,
      "planned_display": "₹18 Cr",
      // ... all other fields
    }
  ]
}
```

## Validation

### Backend (Pydantic)

All contracts validated via Pydantic:
- Raw values: `float` or `Decimal` types
- Display fields: `Optional[str]` (can be null if not computed)

### Frontend

```typescript
interface AOPProjectYear {
  // Raw values for calculations
  planned: number
  actuals_till_date: number
  estimate: number
  likely: number
  approved: number
  reserved: number
  allocated: number
  available_budget: number

  // Display strings for UI
  planned_display: string | null
  actuals_till_date_display: string | null
  estimate_display: string | null
  likely_display: string | null
  approved_display: string | null
  reserved_display: string | null
  allocated_display: string | null
  available_budget_display: string | null
}
```

## Testing Checklist

- [ ] All year-level amount fields have _display fields
- [ ] All project-level amount fields have _display fields
- [ ] Display fields show correct currency symbol (₹)
- [ ] Display fields use correct scale (L for lakhs, Cr for crores)
- [ ] Display fields handle zero values correctly ("₹0")
- [ ] Display fields handle large numbers (> 1000 Cr)
- [ ] Display fields handle small numbers (< 1000)
- [ ] UI consumes display fields (not raw values for display)
- [ ] Calculations use raw values (not display strings)
- [ ] API responses include both raw and display fields

## Status

✅ **ALL AMOUNT FIELDS HAVE DISPLAY COUNTERPARTS**

- Total fields audited: 18
- Missing display fields: 0
- Fixed in this update: 5 (planned, actuals_till_date, estimate, likely, approved for year response)
- Pre-existing: 13

## Related Files

1. `/api_gateway/contracts/v1/finance/capex/aop.py` - Response contracts
2. `/api_gateway/mappers/finance/capex/aop_mapper.py` - Mapper logic
3. `/api_gateway/mappers/base_display_mapper.py` - Currency formatting
4. `/docs/aop/BUDGET_FIELDS_FIX.md` - Budget fields architecture
