# AOP Currency Units - Lakhs Upload Design ✅

**Date:** 2025-10-31  
**Status:** ✅ IMPLEMENTED  
**Design:** Currency-aware with unit tracking

---

## 🎯 Requirement

**Customer uploads AOP in Lakhs (L)**  
**Backend converts & stores absolute values**  
**Backend calculates & provides Crores (Cr) for display**

---

## ✅ Implementation

### Upload Flow

```
Excel Column: Planned
Value: 10.5  (meaning 10.5 Lakhs)

↓ Upload to backend

_parse_amount() converts:
10.5 × 100,000 = 1,050,000

↓ Storage

Database:
- planned: 1050000.00 (absolute ₹)
- upload_unit: 'L' (tracks original unit)
```

---

### Storage Design

**Table:** `aop_project_years`

**Columns:**
```sql
planned          DECIMAL(15,2)  -- Absolute value: ₹1,050,000
actuals_till_date DECIMAL(15,2)  -- Absolute value
estimate         DECIMAL(15,2)  -- Absolute value
likely           DECIMAL(15,2)  -- Absolute value
approved         DECIMAL(15,2)  -- Absolute value
upload_unit      VARCHAR(10)    -- 'L' or 'Cr' (tracks upload format)
```

**Benefits:**
- ✅ Precise calculations (no rounding errors)
- ✅ Supports any currency operations
- ✅ Tracks upload unit for audit
- ✅ Clean design (no duplicate fields)

---

### Display Flow

**Backend uses existing `format_currency_display()` method:**

```python
# Automatic formatting based on amount:
amount = 1050000  # ₹10.5L

format_currency_display('planned', 'INR')
→ "INR 10.50 L"  # Automatically shows in Lakhs

amount = 15000000  # ₹1.5Cr

format_currency_display('planned', 'INR')
→ "INR 1.50 Cr"  # Automatically shows in Crores
```

**No custom properties needed!** Uses existing infrastructure.

---

## 📊 Examples

### Example 1: Small Project

**Upload:**
```
Excel: Planned = 5.2 (Lakhs)
```

**Storage:**
```sql
planned = 520000.00
upload_unit = 'L'
```

**Display:**
```
format_currency_display() → "INR 5.20 L"
```

---

### Example 2: Large Project

**Upload:**
```
Excel: Planned = 150.0 (Lakhs = 15 million)
```

**Storage:**
```sql
planned = 15000000.00
upload_unit = 'L'
```

**Display:**
```
format_currency_display() → "INR 1.50 Cr"
```

---

### Example 3: Very Large Project

**Upload:**
```
Excel: Planned = 2500.0 (Lakhs = 250 million)
```

**Storage:**
```sql
planned = 250000000.00
upload_unit = 'L'
```

**Display:**
```
format_currency_display() → "INR 25.00 Cr"
```

---

## 🔧 Code Changes

### 1. Entity (aop_project.py)

```python
class AOPProjectYear:
    # Stores absolute values
    planned = Column(DECIMAL(15, 2), comment="Absolute value in ₹")
    
    # Tracks upload unit
    upload_unit = Column(String(10), default='L', 
                        comment="Upload format: L or Cr")
```

**No custom properties needed!** Uses existing `format_currency_display()`.

---

### 2. Upload Service (aop_upload_service.py)

```python
def _parse_amount(self, value: Any) -> Decimal:
    """
    Parse amount from Excel (in Lakhs) to absolute value.
    
    Excel: 10.5 → Stored: 1,050,000
    """
    value_in_lakhs = Decimal(str_value)
    absolute_value = value_in_lakhs * Decimal('100000')  # Convert L to ₹
    return absolute_value
```

---

### 3. Project Service (aop_project_service.py)

```python
year_entity = AOPProjectYear(
    planned=...,  # Already absolute from _parse_amount()
    upload_unit='L',  # Track that upload was in Lakhs
    ...
)
```

---

### 4. Migration

```sql
ALTER TABLE aop_project_years 
ADD COLUMN upload_unit VARCHAR(10) NOT NULL DEFAULT 'L';

-- Backfills existing rows with 'L'
```

---

## 📋 API Response

**Frontend gets absolute values:**

```json
{
    "id": "uuid",
    "project_name": "MLCP",
    "fiscal_year": 2025,
    "planned": 15000000.00,  // Absolute value
    "upload_unit": "L",       // Upload format
    
    // Backend can add display fields:
    "planned_display": "INR 1.50 Cr",  // Using format_currency_display()
    "planned_in_lakhs": 150.00,         // If needed
    "planned_in_crores": 1.50           // If needed
}
```

**Frontend uses:**
- `planned` for calculations
- `planned_display` for showing to user
- Or calls format function client-side

---

## ✅ Why This is Better

**vs Custom Properties:**
```python
# ❌ BAD: Duplicate fields
@property
def planned_in_lakhs(self): return planned / 100000
@property  
def planned_in_crores(self): return planned / 10000000
# Repeat for actuals, likely, estimate, approved...
# = 10+ duplicate properties!
```

**Current Design:**
```python
# ✅ GOOD: One method handles all
format_currency_display('planned', 'INR')
format_currency_display('actuals', 'INR')
# Works for ANY amount field!
```

---

## 🧪 Testing

### Test Upload Conversion

```python
# Upload value: 10.5 (Lakhs)
parsed = _parse_amount("10.5")
assert parsed == Decimal('1050000')  # ✅

# Upload value: 2.5 (Lakhs) 
parsed = _parse_amount("2.5")
assert parsed == Decimal('250000')  # ✅
```

### Test Display

```python
year = AOPProjectYear(planned=Decimal('1050000'))
display = year.format_currency_display('planned', 'INR')
assert display == "INR 10.50 L"  # ✅

year = AOPProjectYear(planned=Decimal('15000000'))
display = year.format_currency_display('planned', 'INR')  
assert display == "INR 1.50 Cr"  # ✅
```

---

## 🚀 Migration

```bash
# Run migration
alembic upgrade head

# Verify
SELECT upload_unit, COUNT(*) 
FROM aop_project_years 
GROUP BY upload_unit;

# Should show: L | count
```

---

**Clean, currency-aware design using existing infrastructure!** ✅

