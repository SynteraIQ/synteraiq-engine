# AOP Budget Tracking Design Discussion

## Current Architecture

### 1. AOPProject Entity
- **No `total_budget` field stored** - calculated via property
- **`total_budget` property**: Sum of all `AOPProjectYear.planned` values
- **`total_actuals` property**: Sum of all `AOPProjectYear.actuals_till_date` values

### 2. AOPProjectYear Entity
- **`planned`** (DECIMAL) - Planned budget for fiscal year
- **`approved`** (DECIMAL) - Approved amount for fiscal year
- **`actuals_till_date`** (DECIMAL) - Actual spend
- **`estimate`** (DECIMAL) - Estimated remaining
- **`likely`** (DECIMAL) - Likely total

### 3. BudgetAllocation Entity
- **`total_budget`** (DECIMAL) - Total budget from AOP or other source
- **`allocated_amount`** (DECIMAL) - Used by approved proposals
- **`reserved`** (DECIMAL) - Locked by pending proposals/cross-util
- **`available_budget`** (property) - Total - Allocated - Reserved
- **`committed_amount`** (DECIMAL) - Contracts signed
- **`spent_amount`** (DECIMAL) - Actually spent
- **`aop_project_id`** (UUID) - Links to AOPProject
- **`entity_type`** - 'Project', 'Department', etc.
- **`entity_id`** - ID of the entity

### 4. Current Flow
- **AOP Upload** → Creates `AOPProjectYear` records with `planned` amounts
- **Budget Allocation Creation** → `_create_budget_allocation_for_project_year()` creates `BudgetAllocation` from `year_entity.planned`
- **Total Budget Calculation** → `AOPProject.total_budget` = sum of all `year.planned`

---

## Proposed Design

### Requirements
1. **Project Cost** - Should be tracked (from Excel "cost" column)
2. **Approved** - Should go to budget allocations
3. **Total Budget** - Should be calculated from:
   - All AOP years (sum of `planned` amounts)
   - Budget allocations (also as a source)

---

## Design Options

### Option 1: Store Project Cost, Use Approved in Budget Allocations

**Project Cost Storage**:
- Add `project_cost` field to `AOPProject` entity (optional)
- Store the raw "cost" value from Excel during upload
- This represents the original budget estimate from Excel

**Approved → Budget Allocations**:
- When `AOPProjectYear.approved` is set (from Excel "Previously Approved Value for FY2025"), update corresponding `BudgetAllocation.allocated_amount`
- `BudgetAllocation.total_budget` comes from `AOPProjectYear.planned`
- `BudgetAllocation.allocated_amount` comes from `AOPProjectYear.approved`

**Total Budget Calculation**:
- **Primary Source**: Sum of `AOPProjectYear.planned` (current calculation)
- **Alternative/Verification Source**: Sum of `BudgetAllocation.total_budget` for this project (should match)
- **Display**: Use `AOPProject.total_budget` property (sum of planned)

**Flow**:
```
Excel Upload:
  - "Project Cost" → AOPProject.project_cost (optional, for reference)
  - "Value for FY2025" → AOPProjectYear.planned (FY2025)
  - "Previously Approved Value for FY2025" → AOPProjectYear.approved (FY2025)

Budget Allocation Creation:
  - AOPProjectYear.planned → BudgetAllocation.total_budget
  - AOPProjectYear.approved → BudgetAllocation.allocated_amount

Total Budget:
  - AOPProject.total_budget = sum(AOPProjectYear.planned)  [primary]
  - OR sum(BudgetAllocation.total_budget) where entity_id = project.id [verification]
```

---

### Option 2: Project Cost = Total Budget Source, Approved = Separate

**Project Cost**:
- Store `project_cost` in `AOPProject`
- This is the **source of truth** for total project budget
- Year allocations are **distributions** of this total

**Approved**:
- `AOPProjectYear.approved` stored as-is
- When approved, create/update `BudgetAllocation.allocated_amount`
- But `BudgetAllocation.total_budget` still comes from `AOPProjectYear.planned`

**Total Budget**:
- **Primary**: `AOPProject.project_cost` (if set)
- **Fallback**: Sum of `AOPProjectYear.planned` (if project_cost not set)
- **Verification**: Sum of `BudgetAllocation.total_budget`

---

### Option 3: Dual Sources for Total Budget

**Project Cost**:
- Store `project_cost` in `AOPProject`
- Represents Excel's "Project Cost" column

**Approved**:
- `AOPProjectYear.approved` → `BudgetAllocation.allocated_amount`

**Total Budget Calculation**:
- **Primary**: `AOPProject.project_cost` (from Excel)
- **Secondary**: Sum of `AOPProjectYear.planned` (from year allocations)
- **Tertiary**: Sum of `BudgetAllocation.total_budget` (from budget allocations)
- Use priority: `project_cost` > `sum(planned)` > `sum(budget_allocations.total_budget)`
- Log warning if values don't match (data integrity check)

**Property Implementation**:
```python
@property
def total_budget(self) -> Decimal:
    # Priority 1: Use project_cost if available
    if self.project_cost and self.project_cost > 0:
        return self.project_cost

    # Priority 2: Sum of year planned amounts
    if self.years:
        planned_sum = sum(Decimal(str(year.planned or 0)) for year in self.years)
        if planned_sum > 0:
            return planned_sum

    # Priority 3: Sum of budget allocations
    # (would need to query BudgetAllocation)

    return Decimal('0')
```

---

## Recommended Approach: **Option 1** (Simplest, Cleanest)

### Rationale
1. **AOPProjectYear.planned** is the source of truth for year-wise budgets
2. **BudgetAllocation** is derived from AOPProjectYear, not independent
3. **Project Cost** from Excel is just a reference/validation field
4. **Approved** flows into budget allocations naturally

### Implementation

#### 1. Add `project_cost` field to AOPProject (optional)
```python
# In AOPProject entity
project_cost = Column(
    DECIMAL(15, 2),
    nullable=True,
    comment="Original project cost from Excel (for reference/validation)"
)
```

#### 2. Update Upload Service
```python
# In _validate_row
final_data['project_cost'] = extracted_data.get('cost', None)  # Optional, for reference
# Don't use for total_budget calculation - use year allocations instead
```

#### 3. Update Budget Allocation Creation
```python
# In _create_budget_allocation_for_project_year
budget_alloc.total_budget = year_entity.planned  # From year allocation
budget_alloc.allocated_amount = year_entity.approved or Decimal(0)  # From year approved
```

#### 4. Keep Total Budget Calculation
```python
# In AOPProject entity (no change needed)
@property
def total_budget(self) -> Decimal:
    """Calculate total budget across all years"""
    if self.years:
        return sum(Decimal(str(year.planned or 0)) for year in self.years)
    return Decimal('0')
```

#### 5. Add Verification Method
```python
def verify_total_budget(self) -> Dict[str, Any]:
    """Verify total budget matches across sources"""
    year_sum = self.total_budget  # Sum of planned
    project_cost = self.project_cost or Decimal(0)

    return {
        'year_sum': year_sum,
        'project_cost': project_cost,
        'matches': year_sum == project_cost if project_cost else None,
        'difference': year_sum - project_cost if project_cost else None
    }
```

---

## Decisions Made ✅

1. **`project_cost` field**: **Optional** - If missing, use sum of planned amounts
2. **`approved` flow**: **Yes** - Automatically set `BudgetAllocation.allocated_amount` on upload
3. **Total Budget priority**: **Always use `sum(planned)`** as source of truth
4. **Mismatch handling**: **Ignore for now** - Don't validate/warn if `project_cost` ≠ `sum(planned)`

---

## Final Design (Approved)

### 1. Add `project_cost` Field to AOPProject
```python
# In AOPProject entity
project_cost = Column(
    DECIMAL(15, 2),
    nullable=True,
    comment="Original project cost from Excel (optional, for reference only)"
)
```

### 2. Update Upload Service
- Store Excel "cost" column value in `project_cost` (if provided)
- Don't use it for validation or calculation - just store for reference

### 3. Update Budget Allocation Creation
```python
# In _create_budget_allocation_for_project_year
budget_alloc.total_budget = year_entity.planned  # From year allocation
budget_alloc.allocated_amount = year_entity.approved or Decimal(0)  # From year approved (NEW)
```

### 4. Keep Total Budget Calculation
```python
# In AOPProject entity (no change)
@property
def total_budget(self) -> Decimal:
    """Calculate total budget across all years - ALWAYS uses sum of planned"""
    if self.years:
        return sum(Decimal(str(year.planned or 0)) for year in self.years)
    return Decimal('0')
```

---

## Implementation Steps

### Phase 1: Database Migration
1. Add `project_cost` column to `aop_projects` table (nullable DECIMAL)

### Phase 2: Entity Update
1. Add `project_cost` field to `AOPProject` entity

### Phase 3: Upload Service Update
1. Update `_validate_row` to store `cost` → `project_cost` (optional)
2. Update `_create_budget_allocation_for_project_year` to set `allocated_amount = approved`

### Phase 4: Testing
1. Test upload with `project_cost` provided
2. Test upload without `project_cost`
3. Test `approved` amounts flowing to `BudgetAllocation.allocated_amount`
4. Verify `total_budget` calculation (sum of planned)

---

## Summary

- **Project Cost**: Optional field for reference only
- **Approved**: Automatically flows to `BudgetAllocation.allocated_amount`
- **Total Budget**: Always `sum(AOPProjectYear.planned)` (source of truth)
- **Validation**: No validation of `project_cost` vs `sum(planned)` (ignore mismatches)

