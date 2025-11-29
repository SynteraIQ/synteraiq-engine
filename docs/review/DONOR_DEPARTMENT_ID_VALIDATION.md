# Donor Department ID Population Review

## Summary

This document reviews where `donor_department_id` is populated in `CrossUtilizationAllocation` records and adds validation to ensure it's always set.

## Current State

### Where Allocations Are Created

#### 1. `cross_utilization_service.py::allocate_from_projects()` ✅
**Location**: Line 646-658

**Code**:
```python
allocation = CrossUtilizationAllocation(
    id=uuid4(),
    account_id=account_id,
    request_id=request_id,
    donor_budget_id=budget_alloc.id,
    donor_department_id=aop_project.department_id,  # ✅ SET
    donor_project_id=aop_project.id,
    allocated_amount=allocated_amount,
    status='pending',
    allocated_by=allocated_by,
    donor_name=aop_project.name,
    donor_code=aop_project.project_no
)
```

**Status**: ✅ `donor_department_id` is set from `aop_project.department_id`

#### 2. `cross_utilization_service.py::allocate_from_any_department()` ✅
**Location**: Line 978-990

**Code**:
```python
allocation = CrossUtilizationAllocation(
    id=uuid4(),
    account_id=account_id,
    request_id=request_id,
    donor_budget_id=budget_alloc.id,
    donor_department_id=aop_project.department_id,  # ✅ SET
    donor_project_id=aop_project.id,
    allocated_amount=allocated_amount,
    status='pending',
    allocated_by=allocated_by,
    donor_name=aop_project.name,
    donor_code=aop_project.project_no
)
```

**Status**: ✅ `donor_department_id` is set from `aop_project.department_id`

#### 3. `capex_activities.py::save_cross_util_allocations()` ✅
**Location**: Line 185-192

**Code**:
```python
department_id = project.department_id

allocation = CrossUtilizationAllocation(
    cross_utilization_request_id=cross_util_request_id,
    aop_project_id=project_id,
    donor_department_id=department_id,  # ✅ SET
    allocated_amount=amount_rupees,
    status="pending",
    allocated_by=allocated_by
)
```

**Status**: ✅ `donor_department_id` is set from `project.department_id`

#### 4. `data_agent.py::_save_selections()` ❌
**Location**: Line 210-216

**Code**:
```python
allocation = CrossUtilizationAllocation(
    request_id=UUID(request_id),
    source_project_id=UUID(selection.get("project_id")),  # ❌ Wrong field name
    allocated_amount=Decimal(str(selection.get("amount", 0))),
    status="pending_spg_approval",
    created_by=None
    # ❌ Missing: donor_department_id
    # ❌ Missing: donor_budget_id
    # ❌ Missing: donor_project_id
)
```

**Status**: ❌ **This code path is broken** - missing required fields. This appears to be legacy/unused code.

---

## Potential Issues

### Issue 1: AOP Project Without Department

**Scenario**: If `aop_project.department_id` is `None` (shouldn't happen due to DB constraint, but possible if data is corrupted)

**Impact**: 
- `donor_department_id` would be `None`
- Database constraint violation (field is `nullable=False`)
- Allocation creation would fail

**Fix Applied**: Added validation to check `aop_project.department_id` is not None before creating allocation

### Issue 2: Legacy Code Path

**Scenario**: `data_agent.py::_save_selections()` creates allocations without required fields

**Impact**:
- Allocations created without `donor_department_id`
- Database constraint violation
- Workflow expansion fails (no donor departments found)

**Status**: This code path appears to be unused. Should be removed or fixed.

---

## Fixes Applied

### 1. Added Validation in `allocate_from_projects()`

**Location**: `cross_utilization_service.py` (after line 608)

**Code**:
```python
# Validate department_id is set (required for donor_department_id)
if not aop_project.department_id:
    raise ValidationException(
        f"AOP Project {aop_project.name} (ID: {aop_project_id}) does not have a department_id set. "
        f"This is required for cross-utilization allocations. Please update the project with a valid department."
    )
```

### 2. Added Validation in `allocate_from_any_department()`

**Location**: `cross_utilization_service.py` (after line 937)

**Code**: Same validation as above

### 3. Added Validation in `save_cross_util_allocations()`

**Location**: `capex_activities.py` (after line 182)

**Code**:
```python
# Validate department_id is set (required for donor_department_id)
if not department_id:
    logger.error(
        f"Project {project.name} (ID: {project_id}) does not have a department_id set. "
        f"Cannot create cross-utilization allocation. Skipping this allocation."
    )
    continue
```

### 4. Enhanced Error Logging in `_get_donor_departments()`

**Location**: `approval_matrix_strategy.py` (line 541-561)

**Code**:
```python
# Extract unique donor department IDs
donor_dept_ids = set()
allocations_without_dept = []
for allocation in allocations:
    if allocation.donor_department_id:
        donor_dept_ids.add(allocation.donor_department_id)
    else:
        allocations_without_dept.append(allocation.id)

if allocations_without_dept:
    logger.error(
        f"Found {len(allocations_without_dept)} allocation(s) without donor_department_id: "
        f"{allocations_without_dept}. This should not happen - allocations must have donor_department_id set."
    )

if not donor_dept_ids:
    logger.warning(
        f"Allocations found but no donor_department_id set - cannot get departments. "
        f"Allocation IDs: {[str(a.id) for a in allocations]}"
    )
    return []
```

---

## Verification Steps

### 1. Check Existing Allocations

Run this SQL query to find any allocations without `donor_department_id`:

```sql
SELECT 
    id, 
    request_id, 
    donor_project_id, 
    donor_department_id,
    created_at
FROM cross_utilization_allocations
WHERE donor_department_id IS NULL;
```

**Expected Result**: 0 rows (all allocations should have `donor_department_id`)

### 2. Check AOP Projects Without Department

Run this SQL query to find projects without `department_id`:

```sql
SELECT 
    id, 
    project_no, 
    name, 
    department_id,
    created_at
FROM aop_projects
WHERE department_id IS NULL;
```

**Expected Result**: 0 rows (all projects should have `department_id` due to `nullable=False` constraint)

### 3. Test Allocation Creation

1. Create a cross-util request
2. Allocate from projects
3. Verify `donor_department_id` is set in created allocations
4. Check logs for any validation errors

### 4. Test Donor Expansion

1. Create cross-util proposal with allocations
2. Submit to workflow
3. Verify placeholder step expands into donor HOD steps
4. Check logs for any "no donor_department_id" warnings

---

## Database Schema

### CrossUtilizationAllocation Entity

```python
donor_department_id: Mapped[UUID] = mapped_column(
    ForeignKey("departments.id", ondelete="RESTRICT"),
    nullable=False,  # ✅ Required field
    index=True,
    doc="Department providing the budget (explicit for easy querying)"
)
```

**Constraint**: `nullable=False` - Database will reject any allocation without `donor_department_id`

### AOPProject Entity

```python
department_id = Column(
    UUID(as_uuid=True),
    ForeignKey('departments.id', ondelete='SET NULL'),
    nullable=False,  # ✅ Required field
    comment="Link to Department entity"
)
```

**Constraint**: `nullable=False` - All projects must have a department

---

## Summary

### Current Status

✅ **All active code paths set `donor_department_id`**:
- `allocate_from_projects()` ✅
- `allocate_from_any_department()` ✅
- `save_cross_util_allocations()` ✅

❌ **One legacy code path is broken**:
- `data_agent.py::_save_selections()` - Missing required fields (appears unused)

### Fixes Applied

1. ✅ Added validation to ensure `aop_project.department_id` is not None before creating allocations
2. ✅ Enhanced error logging in `_get_donor_departments()` to identify allocations without `donor_department_id`
3. ✅ Fixed `_get_donor_departments()` to query from database instead of workflow context

### Recommendations

1. **Remove or fix `data_agent.py::_save_selections()`** - This code path creates invalid allocations
2. **Run verification SQL queries** to check for existing allocations without `donor_department_id`
3. **Test allocation creation** to ensure validation works correctly
4. **Monitor logs** for any "no donor_department_id" warnings during workflow execution

---

**Last Updated**: 2025-01-27

