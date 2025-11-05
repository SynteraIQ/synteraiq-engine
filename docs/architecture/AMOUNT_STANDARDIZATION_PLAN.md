# Amount Standardization Plan: Absolute Rupees Everywhere

**Goal:** Store all amounts in absolute rupees (₹) throughout the system. Display units (Lacs/Crores) only at API boundaries (input/output).

**Principle:** "Store in base unit, display in user-friendly unit"

---

## Current State (Problems)

### 1. **Inconsistent Units**
```python
# Proposals
proposal.amount = 6.0         # Lacs (display unit)
proposal.currency = "Lacs"    # Display unit

# Budget Tables
budget_allocation.allocated_amount = 600000  # Rupees (absolute)
aop_project_year.total_budget = 50000000     # Rupees (absolute)

# Approval Matrix
matrix.amount_min = 500000    # Rupees (absolute)
matrix.amount_max = 1000000   # Rupees (absolute)
```

**Problem:** Comparing 6.0 vs 500000 requires runtime conversion ❌

### 2. **Conversion Scattered Everywhere**
- `proposal_service._convert_to_absolute_rupees()` - for budget updates
- `capex_workflow_resolution_service._convert_to_absolute_rupees()` - for matrix matching
- Multiple places doing the same conversion
- Easy to miss, causes bugs

### 3. **Unclear Intent**
```python
if proposal.amount < 1000:  # Is this 1000 Lacs or 1000 rupees? 🤔
```

---

## Target State (Solution)

### 1. **Single Source of Truth: Absolute Rupees**
```python
# Proposals (Database)
proposal.amount = 600000              # ✅ Rupees (absolute)
proposal.display_unit = "Lacs"        # For UI display only

# Budget Tables (Database) - Already correct!
budget_allocation.allocated_amount = 600000   # ✅ Rupees
aop_project_year.total_budget = 50000000      # ✅ Rupees

# Approval Matrix (Database) - Already correct!
matrix.amount_min = 500000    # ✅ Rupees
matrix.amount_max = 1000000   # ✅ Rupees

# Workflow Resolution - NO CONVERSION NEEDED!
if proposal.amount >= matrix.amount_min:  # ✅ Direct comparison
    # Match!
```

### 2. **API Boundaries Handle Display Conversion**

**Input (API Request → Database):**
```python
# User sends
POST /proposals
{
  "amount": 6.0,           # Display value
  "currency": "Lacs"       # Display unit
}

# API Gateway converts IMMEDIATELY
proposal.amount = 6.0 * 100000 = 600000  # Store in rupees
proposal.display_unit = "Lacs"            # Remember preference
```

**Output (Database → API Response):**
```python
# Database has
proposal.amount = 600000       # Rupees
proposal.display_unit = "Lacs" # Preference

# API Gateway converts ON READ
{
  "amount": 6.0,              # Displayed in Lacs
  "amount_display": "₹6.00 L", # Formatted
  "amount_absolute": 600000,   # Raw rupees (optional)
  "currency": "Lacs"           # Display unit
}
```

---

## Implementation Plan

### **STEP 1: AOP Upload (Entry Point)**

**File:** `core_platform/services/finance/capex/aop/aop_upload_service.py`

**Current:**
```python
# Excel has: "Budget: 500" (Lacs or Crores?)
aop_project_year.total_budget = 500  # AMBIGUOUS!
```

**Target:**
```python
# Excel mapping config specifies unit
column_mapping = {
    "total_budget": {
        "excel_column": "Budget",
        "unit": "Lacs"  # or "Crores"
    }
}

# Convert during upload
raw_value = 500
unit = mapping["unit"]  # "Lacs"
absolute_rupees = convert_to_rupees(raw_value, unit)  # 500 * 100000 = 50000000

aop_project_year.total_budget = 50000000  # ✅ STORED IN RUPEES
aop_project_year.budget_display_unit = "Lacs"  # For UI
```

**Changes:**
1. Add `budget_display_unit` to `AOPProjectYear` entity
2. Add `unit` field to `aop_column_mapping.json`
3. Convert during Excel parsing in `_parse_excel_row()`

---

### **STEP 2: Proposal Creation API**

**File:** `api_gateway/routers/finance/capex/proposal.py`

**Current:**
```python
@router.post("/proposals")
async def create_proposal(data: ProposalCreateRequest):
    # Directly passes amount to service
    proposal = await service.create_proposal_data(
        amount=data.amount,  # 6.0 Lacs? Rupees? 🤔
        currency=data.currency
    )
```

**Target:**
```python
@router.post("/proposals")
async def create_proposal(data: ProposalCreateRequest):
    # Convert at API boundary (using mapper)
    proposal_data = ProposalMapper.convert_input_to_entity(data)
    # proposal_data.amount = 600000 (rupees)
    # proposal_data.display_unit = "Lacs"

    proposal = await service.create_proposal_data(**proposal_data)
```

**Mapper Logic:**
```python
# api_gateway/mappers/finance/capex/proposal.py

class ProposalMapper:
    @staticmethod
    def convert_input_to_entity(request: ProposalCreateRequest) -> dict:
        """Convert API input (display units) to entity format (absolute rupees)."""
        amount_rupees = ProposalMapper._to_absolute_rupees(
            request.amount,
            request.currency
        )

        return {
            "amount": amount_rupees,        # 600000 rupees
            "display_unit": request.currency,  # "Lacs"
            # ... other fields
        }

    @staticmethod
    def _to_absolute_rupees(amount: Decimal, unit: str) -> Decimal:
        """Convert display amount to absolute rupees."""
        if unit in ['Lacs', 'L']:
            return amount * Decimal('100000')
        elif unit in ['Cr', 'Crores']:
            return amount * Decimal('10000000')
        else:  # Already in rupees
            return amount
```

**Changes:**
1. Add conversion to `ProposalMapper.convert_input_to_entity()`
2. Add `display_unit` to `CapExProposal` entity
3. Update `ProposalCreateRequest` contract (keep existing fields, conversion is internal)

---

### **STEP 3: Database Storage**

**File:** `core_platform/entities/finance/capex/capex_proposal.py`

**Current:**
```python
class CapExProposal(Base):
    amount = Column(NUMERIC(20, 2))  # Stores 6.00 (Lacs)
    currency = Column(String(10))    # "Lacs"
```

**Target:**
```python
class CapExProposal(Base):
    amount = Column(NUMERIC(20, 2))  # Stores 600000.00 (RUPEES)
    display_unit = Column(String(10), default="Lacs")  # For display only

    @property
    def amount_display(self) -> Decimal:
        """Get amount in display unit (for backward compatibility)."""
        if self.display_unit == "Lacs":
            return self.amount / Decimal('100000')
        elif self.display_unit == "Crores":
            return self.amount / Decimal('10000000')
        else:
            return self.amount
```

**Changes:**
1. Rename `currency` → `display_unit` (or keep both during migration)
2. Add `amount_display` property for easy display conversion
3. Update all queries/inserts

---

### **STEP 4: Budget Tracking**

**Files:**
- `core_platform/services/finance/capex/capex_budget_service.py`
- `core_platform/services/finance/capex/proposal/proposal_service.py`

**Current:**
```python
# proposal_service.py
def _update_budget_allocation_on_proposal_creation(self, proposal):
    # Has to convert!
    amount_rupees = self._convert_to_absolute_rupees(
        proposal.amount,
        proposal.currency
    )

    budget_allocation.allocated_amount += amount_rupees  # 😞
```

**Target:**
```python
# proposal_service.py
def _update_budget_allocation_on_proposal_creation(self, proposal):
    # NO CONVERSION NEEDED! 🎉
    budget_allocation.allocated_amount += proposal.amount
    aop_project_year.allocated_amount += proposal.amount
```

**Changes:**
1. **DELETE** `_convert_to_absolute_rupees()` from `proposal_service.py`
2. Remove all conversion calls
3. Direct arithmetic operations

---

### **STEP 5: Workflow Resolution (Matrix Matching)**

**File:** `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

**Current:**
```python
def _match_approval_matrix(self, proposal):
    # Has to convert!
    amount_rupees = self._convert_to_absolute_rupees(
        proposal.amount,
        proposal.currency
    )

    proposal_conditions = {
        "amount": float(amount_rupees)  # 😞
    }
```

**Target:**
```python
def _match_approval_matrix(self, proposal):
    # NO CONVERSION NEEDED! 🎉
    proposal_conditions = {
        "amount": float(proposal.amount)  # Already in rupees!
    }
```

**Changes:**
1. **DELETE** `_convert_to_absolute_rupees()` from this service
2. Remove conversion call
3. Direct comparison with matrix conditions

---

### **STEP 6: API Response (Output)**

**File:** `api_gateway/mappers/finance/capex/proposal.py`

**Current:**
```python
def transform_entity_to_response_dict(proposal):
    return {
        "amount": float(proposal.amount),  # 6.0 Lacs
        "currency": proposal.currency      # "Lacs"
    }
```

**Target:**
```python
def transform_entity_to_response_dict(proposal):
    """Convert entity (absolute rupees) to API response (display units)."""

    # Convert rupees back to display unit
    display_amount = ProposalMapper._from_absolute_rupees(
        proposal.amount,
        proposal.display_unit
    )

    return {
        "amount": float(display_amount),        # 6.0 (display)
        "amount_display": format_currency(      # "₹6.00 L"
            display_amount,
            proposal.display_unit
        ),
        "amount_absolute": float(proposal.amount),  # 600000 (rupees)
        "currency": proposal.display_unit       # "Lacs"
    }

@staticmethod
def _from_absolute_rupees(amount_rupees: Decimal, unit: str) -> Decimal:
    """Convert absolute rupees to display unit."""
    if unit == 'Lacs':
        return amount_rupees / Decimal('100000')
    elif unit == 'Crores':
        return amount_rupees / Decimal('10000000')
    else:
        return amount_rupees
```

**Changes:**
1. Add `_from_absolute_rupees()` to mapper
2. Update `transform_entity_to_response_dict()` to convert on output
3. Add `amount_display` formatted string to response

---

## Migration Strategy

### Phase 1: Add New Fields (Non-Breaking)
```sql
-- Add display_unit column (default to Lacs for existing records)
ALTER TABLE capex_proposals
ADD COLUMN display_unit VARCHAR(10) DEFAULT 'Lacs';

-- Optional: Keep currency column during transition
-- (Remove later after full migration)
```

### Phase 2: Convert Existing Data
```sql
-- Assuming all existing proposals are in Lacs
UPDATE capex_proposals
SET
    amount = amount * 100000,           -- 6.0 → 600000
    display_unit = COALESCE(currency, 'Lacs')
WHERE display_unit = 'Lacs';

-- Handle Crores separately if any exist
UPDATE capex_proposals
SET amount = amount * 10000000
WHERE currency = 'Crores' OR currency = 'Cr';
```

### Phase 3: Update Code (All Services)
1. Update mappers (input/output conversion)
2. Remove `_convert_to_absolute_rupees()` from services
3. Update entity property names
4. Update contract definitions

### Phase 4: Validate & Test
1. Run E2E tests with various amounts
2. Verify budget calculations match
3. Verify workflow resolution works
4. Check API responses format correctly

### Phase 5: Remove Old Fields (Breaking Change)
```sql
-- After full migration and testing
ALTER TABLE capex_proposals DROP COLUMN currency;
-- Or keep it as alias: currency = display_unit
```

---

## Benefits

### ✅ **Clarity**
```python
# Before
if proposal.amount < 1000:  # 1000 what?? 🤔

# After
if proposal.amount < 1000000:  # Clearly 10 Lakhs ✅
```

### ✅ **Performance**
```python
# Before
amount_rupees = convert(proposal.amount, proposal.currency)  # Runtime cost
if amount_rupees >= matrix.amount_min:

# After
if proposal.amount >= matrix.amount_min:  # Direct comparison ✅
```

### ✅ **No Conversion Logic in Services**
```python
# Before: 4 places doing conversion
- proposal_service._convert_to_absolute_rupees()
- capex_workflow_resolution_service._convert_to_absolute_rupees()
- capex_budget_service.convert_amount()
- cross_utilization_service._convert()

# After: 2 places (API boundaries only)
- ProposalMapper.convert_input_to_entity()   # Input
- ProposalMapper.transform_entity_to_response()  # Output
```

### ✅ **Database Consistency**
```python
# All tables use same unit (rupees)
proposal.amount = 600000
budget_allocation.allocated_amount = 600000
aop_project_year.total_budget = 50000000
matrix.amount_min = 500000

# JOINs and aggregations work correctly
SELECT SUM(amount) FROM capex_proposals  -- ✅ Correct total
```

---

## Rollout Checklist

### Backend Changes
- [ ] Update `CapExProposal` entity
  - [ ] Add `display_unit` column
  - [ ] Add `amount_display` property
  - [ ] Update validators

- [ ] Update `ProposalMapper`
  - [ ] Add `_to_absolute_rupees()` for input
  - [ ] Add `_from_absolute_rupees()` for output
  - [ ] Update `transform_entity_to_response_dict()`

- [ ] Update Services (Remove conversions)
  - [ ] `proposal_service.py` - Remove `_convert_to_absolute_rupees()`
  - [ ] `capex_workflow_resolution_service.py` - Remove conversion
  - [ ] `capex_budget_service.py` - Direct arithmetic

- [ ] Update AOP Upload
  - [ ] Add `unit` to column mapping
  - [ ] Convert during Excel parsing
  - [ ] Add `budget_display_unit` to `AOPProjectYear`

- [ ] Database Migration
  - [ ] Create migration script
  - [ ] Add `display_unit` column
  - [ ] Convert existing amounts
  - [ ] Validate data integrity

### Testing
- [ ] Unit tests for mapper conversions
- [ ] Integration tests for proposal creation
- [ ] E2E test: AOP upload → proposal creation → workflow
- [ ] Verify budget tracking calculations
- [ ] Verify approval matrix matching
- [ ] Test API responses (amounts display correctly)

### Frontend Changes (Optional - API maintains compatibility)
- [ ] Update proposal forms to show formatted amounts
- [ ] Add toggle between Lacs/Crores display
- [ ] Update budget dashboard displays

---

## Timeline Estimate

| Phase | Duration | Dependencies |
|-------|----------|--------------|
| 1. Add `display_unit` column | 1 day | None |
| 2. Update mappers (input/output) | 1 day | Phase 1 |
| 3. Remove service conversions | 2 days | Phase 2 |
| 4. Data migration | 1 day | Phase 2 |
| 5. Update AOP upload | 1 day | Phase 3 |
| 6. Testing & validation | 2 days | All phases |
| **Total** | **8 days** | Sequential |

---

## Backward Compatibility (During Transition)

**Keep `currency` column as alias:**
```python
class CapExProposal(Base):
    amount = Column(NUMERIC(20, 2))  # Rupees
    display_unit = Column(String(10))  # New field

    @hybrid_property
    def currency(self):
        """Backward compatibility alias."""
        return self.display_unit

    @currency.setter
    def currency(self, value):
        self.display_unit = value
```

**API contracts unchanged:**
```json
// Input - API accepts same format
{
  "amount": 6.0,
  "currency": "Lacs"  // Still works!
}

// Output - API returns same format
{
  "amount": 6.0,
  "currency": "Lacs",
  "amount_display": "₹6.00 L",
  "amount_absolute": 600000  // New field (optional)
}
```

---

## Summary

**One Rule:**
> **Store in RUPEES, Display in LACS/CRORES**

**Two Boundaries:**
1. **Input:** API Gateway converts Lacs → Rupees
2. **Output:** API Gateway converts Rupees → Lacs

**Zero Conversions in:**
- Services ✅
- Repositories ✅
- Business Logic ✅

This follows the **"Parse, Don't Validate"** principle - convert once at the boundary, then trust the data internally.

