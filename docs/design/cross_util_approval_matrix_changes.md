# Cross-Util Approval Matrix Simplification - Implementation Summary

**Date**: 2025-11-16
**Branch**: `nov-15-capex`
**Status**: ✅ Backend Complete, Frontend Pending

---

## Problem Statement

### Issue 1: Incorrect Matrix Selection
Cross-utilization proposals were failing with error:
```
"No approval matrix configured for proposals with amount ₹5,001.00 and category 'budgeted'"
```

**Root Cause**: The conditional logic `if needs_cross_util and budget_shortfall > 0:` was too restrictive. When `budget_shortfall` was 0, null, or evaluated as falsy, the system would try to match a REGULAR approval matrix instead of a cross-util matrix, causing the error.

### Issue 2: Complex Configuration
The original design required multiple cross-util approval matrices with different amount ranges, making configuration complex and error-prone.

---

## Solution Overview

### 1. Fixed Matrix Selection Logic
**File**: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

Changed the conditional from:
```python
if needs_cross_util and budget_shortfall > 0:
    matrix = await self._match_approval_matrix(
        proposal, override_amount=budget_shortfall, is_cross_util=True
    )
else:
    matrix = await self._match_approval_matrix(proposal, is_cross_util=False)
```

To:
```python
if needs_cross_util:
    # Match cross-util matrix based solely on workflow_type (no amount condition)
    matrix = await self._match_approval_matrix(
        proposal, is_cross_util=True
    )
else:
    # Match regular proposal matrix (may include amount-based conditions)
    matrix = await self._match_approval_matrix(proposal, is_cross_util=False)
```

**Impact**: Cross-util proposals ALWAYS use cross-util matrices, regardless of shortfall amount.

---

### 2. Simplified Matrix Configuration
**Philosophy**: One cross-util approval chain per playbook, no amount-based conditions.

**Changes Made**:

#### A. API Contract Validation
**File**: `api_gateway/contracts/v1/finance/capex/approval_matrix.py`
**Lines**: 39-63

Made `amount_min` field **optional** for cross-util matrices:

```python
@field_validator('conditions')
@classmethod
def validate_conditions(cls, v):
    if not v:
        raise ValueError('Conditions cannot be empty')

    workflow_type = v.get('workflow_type')

    if workflow_type == 'cross_utilization':
        # For cross-util matrices, amount fields are NOT required
        pass
    else:
        # For regular proposal matrices, amount_min is required
        if 'amount_min' not in v:
            raise ValueError('Condition "amount_min" is required for non-cross-util matrices')

        # Validate amount_max if present
        if 'amount_max' in v and v['amount_max'] is not None:
            if v['amount_max'] < v['amount_min']:
                raise ValueError('amount_max must be >= amount_min')

    return v
```

---

#### B. Repository Helper Method
**File**: `core_platform/repositories/finance/capex/approval/approval_matrix_repository.py`
**Lines**: 214-254

Added new method to find existing cross-util matrices:

```python
async def find_cross_util_matrix(
    self,
    account_id: UUID,
    playbook_id: Optional[UUID] = None,
    exclude_id: Optional[UUID] = None
) -> Optional[ApprovalMatrix]:
    """
    Find existing cross-util approval matrix for a playbook.
    Only ONE cross-util matrix is allowed per playbook.
    """
    query = select(ApprovalMatrix).where(
        and_(
            ApprovalMatrix.account_id == account_id,
            ApprovalMatrix.is_active == True,
            ApprovalMatrix.deleted_at.is_(None),
            ApprovalMatrix.conditions['workflow_type'].astext == 'cross_utilization'
        )
    )

    # Match playbook scope
    if playbook_id is not None:
        query = query.where(ApprovalMatrix.playbook_id == playbook_id)
    else:
        query = query.where(ApprovalMatrix.playbook_id.is_(None))

    # Exclude specific matrix (used during updates)
    if exclude_id:
        query = query.where(ApprovalMatrix.id != exclude_id)

    result = await self.session.execute(query)
    return result.scalar_one_or_none()
```

---

#### C. Service Layer Validation (Create)
**File**: `core_platform/services/finance/capex/approval/approval_matrix_service.py`
**Lines**: 139-167

Added uniqueness check when creating matrices:

```python
# Check if this is a cross-util matrix
workflow_type = conditions.get('workflow_type')
is_cross_util = (workflow_type == 'cross_utilization')

if is_cross_util:
    # For cross-util matrices, check uniqueness - only ONE allowed per playbook
    existing_cross_util = await self.matrix_repo.find_cross_util_matrix(
        account_id=account_id,
        playbook_id=playbook_id
    )

    if existing_cross_util:
        return ServiceResult.error_result(
            message=(
                f"A cross-utilization approval matrix already exists for this playbook "
                f"('{existing_cross_util.name}'). Only one cross-util matrix is allowed per playbook. "
                f"Please update the existing matrix or delete it first."
            )
        )

    logger.info(f"✓ Cross-util matrix uniqueness check passed for playbook={playbook_id}")
else:
    # For regular proposal matrices, amount_min is required
    if "amount_min" not in conditions:
        return ServiceResult.error_result(
            message="Conditions must include 'amount_min' for non-cross-util matrices"
        )
```

---

#### D. Service Layer Validation (Update)
**File**: `core_platform/services/finance/capex/approval/approval_matrix_service.py`
**Lines**: 294-320

Added uniqueness check when updating matrices:

```python
# If updating conditions to cross-util type, check uniqueness
if 'conditions' in update_data:
    new_conditions = update_data['conditions']
    new_workflow_type = new_conditions.get('workflow_type')
    old_workflow_type = matrix.conditions.get('workflow_type')

    # Check if changing TO cross-util
    if new_workflow_type == 'cross_utilization':
        # Only check if NOT already cross-util
        if old_workflow_type != 'cross_utilization':
            # Changing from regular to cross-util - check uniqueness
            existing_cross_util = await self.matrix_repo.find_cross_util_matrix(
                account_id=matrix.account_id,
                playbook_id=matrix.playbook_id,
                exclude_id=matrix_id  # Exclude current matrix
            )

            if existing_cross_util:
                return ServiceResult.error_result(
                    message=(
                        f"A cross-utilization approval matrix already exists for this playbook "
                        f"('{existing_cross_util.name}'). Only one cross-util matrix is allowed per playbook."
                    )
                )
```

---

## Configuration Examples

### Cross-Util Approval Matrix (NEW)
```json
{
  "name": "Cross-Utilization Approvals",
  "description": "Approval chain for all cross-util requests",
  "playbook_id": "uuid-here",
  "conditions": {
    "workflow_type": "cross_utilization",
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 24
    },
    {
      "level": 2,
      "business_role_code": "SPG",
      "sla_hours": 48
    },
    {
      "level": 3,
      "business_role_code": "VP",
      "sla_hours": 72
    }
  ]
}
```

**Key Points**:
- No `amount_min` or `amount_max` fields
- Single matrix applies to ALL cross-util requests
- `workflow_type` must be `"cross_utilization"`

---

### Regular Proposal Matrix (UNCHANGED)
```json
{
  "name": "5L-10L Budgeted Proposals",
  "playbook_id": "uuid-here",
  "conditions": {
    "amount_min": 5,
    "amount_max": 10,
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 24
    },
    {
      "level": 2,
      "business_role_code": "GM",
      "sla_hours": 48
    }
  ]
}
```

**Key Points**:
- `amount_min` is **required**
- No `workflow_type` field (or set to null)
- Multiple matrices allowed with different amount ranges

---

## Matching Logic

### How Matrices are Matched

#### For Cross-Util Proposals:
```python
# Proposal has: cross_util_type = "internal" or "external"
proposal_conditions = {
    "workflow_type": "cross_utilization",  # Added by system
    "is_budgeted": True
    # NO amount condition added
}
```

**Result**: Matches the ONE cross-util matrix for the playbook.

---

#### For Regular Proposals:
```python
# Proposal has: cross_util_type = null or "none"
proposal_conditions = {
    "amount": 7.5,  # Proposal amount
    "is_budgeted": True
    # NO workflow_type field
}
```

**Result**: Matches regular matrix where amount is within `amount_min` and `amount_max`.

---

## Business Rules

### Cross-Util Matrices
1. ✅ **Uniqueness**: Only ONE cross-util matrix per playbook
2. ✅ **No Amount Ranges**: Applies to ALL cross-util requests regardless of shortfall amount
3. ✅ **Required Field**: Must have `"workflow_type": "cross_utilization"` in conditions
4. ✅ **Optional Fields**: `amount_min` and `amount_max` are NOT required (and ignored if present)

### Regular Matrices
1. ✅ **Multiple Allowed**: Can have many regular matrices per playbook
2. ✅ **Amount Ranges Required**: Must specify `amount_min`
3. ✅ **No workflow_type**: Should NOT have `workflow_type` field
4. ✅ **Standard Matching**: Matched based on proposal amount and other conditions

---

## Database Schema

### Approval Matrix Table
```sql
CREATE TABLE approval_matrices (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    workspace_id UUID,
    playbook_id UUID,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    conditions JSONB NOT NULL,       -- Includes workflow_type
    approval_levels JSONB NOT NULL,
    priority INTEGER DEFAULT 50,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    deleted_at TIMESTAMP
);

-- Index for efficient JSONB queries
CREATE INDEX idx_approval_matrices_conditions
ON approval_matrices USING GIN (conditions);
```

**No schema changes needed** - existing structure supports these features.

---

## Migration Path

### For Existing Systems:

1. **Identify existing cross-util matrices** (if any):
   ```sql
   SELECT * FROM approval_matrices
   WHERE conditions->>'workflow_type' = 'cross_utilization';
   ```

2. **Consolidate to one per playbook**:
   - Keep the most comprehensive cross-util matrix
   - Delete or deactivate others
   - Update the kept matrix to remove amount conditions

3. **Test proposal submission**:
   - Create test cross-util proposal
   - Verify it matches the single cross-util matrix
   - Confirm workflow is created successfully

---

## API Endpoints (No Changes)

All existing endpoints continue to work:

- `POST /api/v1/playbooks/{slug}/approval-matrices` - Create matrix
- `GET /api/v1/playbooks/{slug}/approval-matrices` - List matrices
- `PUT /api/v1/playbooks/{slug}/approval-matrices/{id}` - Update matrix
- `DELETE /api/v1/playbooks/{slug}/approval-matrices/{id}` - Delete matrix

**Validation changes are transparent** - just enforce new rules on create/update.

---

## Frontend Changes Needed

**Location**: Separate frontend repository

### 1. Approval Matrix Form
```typescript
// Add workflow type selector
<Select name="workflowType" label="Matrix Type">
  <option value="proposal">Standard Proposal</option>
  <option value="cross_utilization">Cross-Utilization</option>
</Select>

// Conditionally show amount fields
{workflowType !== 'cross_utilization' && (
  <>
    <NumberInput name="conditions.amount_min" label="Minimum Amount" required />
    <NumberInput name="conditions.amount_max" label="Maximum Amount" />
  </>
)}

// Show info message for cross-util
{workflowType === 'cross_utilization' && (
  <InfoBox>
    This matrix will apply to all cross-utilization requests
    regardless of amount. Only one cross-util matrix is allowed per playbook.
  </InfoBox>
)}
```

### 2. Validation
```typescript
async function validateBeforeSubmit(data) {
  if (data.conditions.workflow_type === 'cross_utilization') {
    // Check if one already exists
    const existing = await fetchCrossUtilMatrix(data.playbook_id);
    if (existing) {
      throw new Error(
        `A cross-util matrix "${existing.name}" already exists.
         Please update or delete it first.`
      );
    }
  }
}
```

### 3. Matrix List View
```typescript
// Add type column
<Table>
  <Column header="Name" accessor="name" />
  <Column header="Type" accessor={(row) =>
    row.conditions.workflow_type === 'cross_utilization'
      ? <Badge color="purple">Cross-Util</Badge>
      : <Badge color="blue">Standard</Badge>
  } />
  <Column header="Amount Range" accessor={(row) =>
    row.conditions.workflow_type === 'cross_utilization'
      ? 'All Amounts'
      : `₹${row.conditions.amount_min}L - ₹${row.conditions.amount_max || '∞'}L`
  } />
</Table>
```

---

## Testing

See detailed test plan: `docs/testing/cross_util_approval_matrix_test_plan.md`

**Quick Test**:
```bash
# 1. Create cross-util matrix
curl -X POST http://localhost:8000/api/v1/playbooks/general/approval-matrices \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Cross-Util Approvals",
    "conditions": {"workflow_type": "cross_utilization", "is_budgeted": true},
    "approval_levels": [{"level": 1, "business_role_code": "HOD", "sla_hours": 24}]
  }'

# 2. Try to create second one (should fail)
curl -X POST http://localhost:8000/api/v1/playbooks/general/approval-matrices \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Another Cross-Util",
    "conditions": {"workflow_type": "cross_utilization", "is_budgeted": true},
    "approval_levels": [{"level": 1, "business_role_code": "HOD", "sla_hours": 24}]
  }'
# Expected: 400 error with "already exists" message
```

---

## Benefits

1. **Simpler Configuration**
   - One cross-util matrix per playbook
   - No need to configure amount ranges for cross-util

2. **Clearer Logic**
   - Cross-util proposals → Cross-util matrix
   - Regular proposals → Regular matrix with amounts

3. **Fewer Errors**
   - No more "No approval matrix configured" for valid cross-util proposals
   - Uniqueness enforced by backend validation

4. **Better User Experience**
   - Clear error messages
   - Frontend can guide users (hide/show fields)

---

## Backward Compatibility

✅ **Fully backward compatible**:
- Regular proposal matrices unchanged
- Existing workflows continue to work
- No database migrations required
- API endpoints unchanged

⚠️ **Action Required**:
- If multiple cross-util matrices exist, consolidate to one per playbook
- Remove amount conditions from cross-util matrices (optional but recommended)

---

## Files Modified

| File | Lines | Description |
|------|-------|-------------|
| `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py` | 237-249 | Fixed matrix selection logic |
| `api_gateway/contracts/v1/finance/capex/approval_matrix.py` | 39-63 | Made amount_min optional for cross-util |
| `core_platform/repositories/finance/capex/approval/approval_matrix_repository.py` | 214-254 | Added find_cross_util_matrix method |
| `core_platform/services/finance/capex/approval/approval_matrix_service.py` | 139-167 | Added create validation |
| `core_platform/services/finance/capex/approval/approval_matrix_service.py` | 294-320 | Added update validation |

---

## Related Documentation

- Test Plan: `docs/testing/cross_util_approval_matrix_test_plan.md`
- Original Design: `docs/design/cross_util_approval_matrix_config.md`
- API Documentation: `docs/api/approval_matrices.md` (if exists)

---

## Support

For questions or issues, contact the CapEx development team or open an issue in the repository.
