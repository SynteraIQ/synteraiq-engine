# Currency-Aware AOP Upload System

## Overview

The AOP (Annual Operating Plan) upload system now supports currency-aware parsing and formatting based on account settings. This eliminates hardcoded assumptions about Indian Rupees (INR) and Lakhs, enabling international accounts (USD, EUR, GBP) to upload and view data in their native currency units.

## Architecture

### Key Principle: Single Source of Truth

**Account.currency** is the single source of truth that determines:
1. **Currency Symbol**: ₹ vs $ vs € vs £
2. **Number Format**: Indian (12,34,567) vs International (1,234,567)
3. **Currency Unit**: Lakhs/Crores vs Absolute vs Millions

### Data Flow

```
Account Settings (currency: "INR")
    ↓
CurrentUser (currency_unit: "lakhs")
    ↓
Upload Router (passes currency_unit)
    ↓
Upload Service (uses currency_unit for parsing)
    ↓
Database (stores absolute values)
    ↓
Display Layer (formats with currency_unit)
    ↓
UI (shows ₹50L or $50,000)
```

## Upload Behavior by Currency

### INR Accounts (currency_unit: "lakhs")

**Excel Input:**
- User enters: `10.5` (meaning 10.5 Lakhs)
- Column header: "Budget (in Lakhs)"

**Upload Processing:**
```python
excel_value = 10.5  # User entered 10.5 Lakhs
currency_unit = "lakhs"  # From account settings
absolute_value = 10.5 * 100,000 = 1,050,000  # Stored in DB
```

**Database Storage:**
```sql
planned = 1050000.00  -- Always absolute value
upload_unit = 'lakhs'  -- Metadata: what unit was used
```

**Display Output:**
```
₹10.50 L  -- Formatted with symbol and unit
```

### USD Accounts (currency_unit: "absolute")

**Excel Input:**
- User enters: `50000` (meaning $50,000)
- Column header: "Budget (USD)"

**Upload Processing:**
```python
excel_value = 50000  # User entered $50,000
currency_unit = "absolute"  # From account settings
absolute_value = 50000  # No conversion needed
```

**Database Storage:**
```sql
planned = 50000.00  -- Absolute value
upload_unit = 'absolute'  -- Metadata: uploaded in absolute
```

**Display Output:**
```
$50,000  -- Formatted with commas, no abbreviation
```

## Code Changes

### 1. Upload Service (`aop_upload_service.py`)

**Method: `_parse_amount()`**
```python
def _parse_amount(self, value: Any, currency_unit: str = 'lakhs') -> Decimal:
    """
    Parse amount value from AOP Excel to absolute value.

    Currency-aware conversion based on account settings:
    - INR accounts (lakhs): Excel values in Lakhs → multiply by 100,000
    - INR accounts (crores): Excel values in Crores → multiply by 10,000,000
    - International (absolute): Excel values as-is (no conversion)
    """
    if currency_unit == 'lakhs':
        absolute_value = parsed_value * Decimal('100000')
    elif currency_unit == 'crores':
        absolute_value = parsed_value * Decimal('10000000')
    else:  # absolute (USD, EUR, GBP)
        absolute_value = parsed_value

    return absolute_value
```

**Method: `upload_aop()`**
- Now accepts `currency_unit` parameter from router
- Stores as `self.currency_unit` for use in parsing methods
- Passes to all `_parse_amount()` calls

**Method: `_validate_row()`**
- Adds `upload_unit` to final project data
- Used for tracking metadata in database

### 2. Upload Router (`aop.py`)

**Endpoint: `POST /upload`**
```python
result = await handler.execute_service(
    service_class=AOPUploadService,
    method_name="upload_aop",
    # ... other params ...
    currency_unit=current_user.currency_unit  # Currency unit from account settings
)
```

### 3. Project Service (`aop_project_service.py`)

**Method: `create_project()`**
```python
# Get upload_unit from project_data (currency-aware: lakhs/crores/absolute)
upload_unit = project_data.get('upload_unit', 'lakhs')

year_entity = AOPProjectYear(
    # ... other fields ...
    upload_unit=upload_unit,  # Dynamic from account settings
)
```

### 4. Entity Definition (`aop_project.py`)

**Column: `upload_unit`**
```python
upload_unit = Column(
    String(10),
    nullable=False,
    default='L',
    comment="Unit used during upload: lakhs/crores (INR) or absolute (USD/EUR/GBP) - derived from account currency"
)
```

## Database Schema

### AOPProjectYear Table

```sql
CREATE TABLE aop_project_years (
    id UUID PRIMARY KEY,
    project_id UUID NOT NULL,
    fiscal_year INTEGER NOT NULL,

    -- Budget values (ALWAYS in absolute currency units)
    planned DECIMAL(15,2) NOT NULL DEFAULT 0,
    approved DECIMAL(15,2) NOT NULL DEFAULT 0,
    actuals_till_date DECIMAL(15,2) NOT NULL DEFAULT 0,
    likely DECIMAL(15,2) NOT NULL DEFAULT 0,

    -- Upload metadata
    upload_unit VARCHAR(10) NOT NULL DEFAULT 'L',
    -- ^ Tracks what unit Excel was uploaded in
    --   Values: 'lakhs', 'crores', 'absolute'
    --   Used for auditing and potential re-parsing

    created_at TIMESTAMP DEFAULT NOW(),
    created_by UUID NOT NULL
);
```

## Migration Path

### No Database Migration Needed ✅

All changes work with existing database structure:
- `upload_unit` column already exists (default: 'L')
- New uploads will use currency-aware values
- Old data remains valid (assumes Lakhs)
- Backward compatible with existing data

### For Existing Data

Existing data with `upload_unit='L'` will continue to work:
- Database values are already absolute
- Display layer will format correctly
- No data conversion needed

## Currency Configuration

### Currency Mapping (`currency.py`)

```python
CURRENCY_UNIT_MAPPING = {
    "INR": {
        "number_format": "indian",      # 12,34,567 format
        "currency_unit": "lakhs"         # Upload in Lakhs
    },
    "USD": {
        "number_format": "absolute",     # 1,234,567 format
        "currency_unit": "absolute"      # Upload absolute values
    },
    "EUR": {
        "number_format": "absolute",
        "currency_unit": "absolute"
    },
    "GBP": {
        "number_format": "absolute",
        "currency_unit": "absolute"
    }
}
```

## Testing Scenarios

### Test Case 1: INR Account Upload

**Setup:**
- Account currency: INR
- CurrentUser.currency_unit: "lakhs"

**Excel Data:**
```
Project Name | Budget (in Lakhs)
Project A    | 50
Project B    | 100.5
```

**Expected Results:**
- Project A: `planned = 5,000,000`, `upload_unit = 'lakhs'`
- Project B: `planned = 10,050,000`, `upload_unit = 'lakhs'`
- Display: "₹50.00 L", "₹100.50 L"

### Test Case 2: USD Account Upload

**Setup:**
- Account currency: USD
- CurrentUser.currency_unit: "absolute"

**Excel Data:**
```
Project Name | Budget (USD)
Project A    | 50000
Project B    | 100500
```

**Expected Results:**
- Project A: `planned = 50,000`, `upload_unit = 'absolute'`
- Project B: `planned = 100,500`, `upload_unit = 'absolute'`
- Display: "$50,000", "$100,500"

## Benefits

### 1. International Support
- USD, EUR, GBP accounts work natively
- No need to convert to Lakhs

### 2. No Database Changes
- Works with existing schema
- Zero downtime deployment

### 3. Backward Compatible
- Existing data continues to work
- Old uploads remain valid

### 4. Consistent UX
- Upload units match display units
- No confusion about conversion

### 5. Audit Trail
- `upload_unit` tracks metadata
- Can verify data integrity

## Future Enhancements

### Account-Level Override
Add optional override fields to Account table:
```python
preferred_upload_unit = Column(String(10), nullable=True)
preferred_display_unit = Column(String(10), nullable=True)
```

### Playbook-Level Override
Add optional override fields to Playbook table:
```python
upload_unit_override = Column(String(10), nullable=True)
```

### Multi-Currency Budgets
Support for projects with mixed currencies:
```python
source_currency = Column(String(3), nullable=False)
exchange_rate = Column(DECIMAL(10,4), nullable=False, default=1.0)
```

## Related Documentation

- [Currency Constants](../../core_platform/constants/currency.py)
- [Display Formatting Mixin](../../core_platform/entities/mixins/display_formatting.py)
- [Budget Tracking Refactoring](./BUDGET_TRACKING_REFACTORING.md)
- [Frontend Format Utils](../../synteraiq-ui/apps/admin/src/shared/utils/format.ts)

## Summary

The currency-aware upload system:
1. **Derives** currency_unit from Account.currency (no new fields)
2. **Parses** Excel values using appropriate multiplier
3. **Stores** absolute values in database (currency-agnostic)
4. **Tracks** upload_unit metadata for auditing
5. **Displays** values with appropriate formatting per currency

This ensures that INR accounts work in Lakhs/Crores while international accounts work in absolute values, all without requiring database migrations or breaking existing functionality.
