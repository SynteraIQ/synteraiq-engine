# CapEx Proposal Department Lifecycle

## Overview
Department assignment is critical for CapEx proposals as it determines:
- **Approval Routing**: Which department heads need to approve
- **Budget Allocation**: Which department's budget is affected
- **Reporting**: Department-wise analytics and tracking
- **Accountability**: Which department owns the proposal

## Department Requirements by Proposal Type

### 1. BUDGETED Proposals
**Requirement**: `department_id` is OPTIONAL

```mermaid
graph LR
    A[AOP Project] -->|Has department_id| B[CapEx Proposal]
    B -->|Inherits if not provided| C[Department from AOP]
    B -->|Can override| D[Different Department]
```

**Lifecycle:**
1. User selects an AOP Project (which already has a department)
2. Department is automatically inherited from AOP Project
3. User CAN override with different department for cross-department initiatives
4. If no override, AOP's department is used

**Use Cases:**
- Standard case: IT AOP Project → IT Department Proposal
- Cross-department: IT AOP Project → Shared Services Proposal (override)

### 2. UNBUDGETED Proposals
**Requirement**: `department_id` is MANDATORY

```mermaid
graph LR
    A[No AOP Project] -->|User must select| B[Department]
    B --> C[CapEx Proposal]
```

**Lifecycle:**
1. No AOP Project to inherit from
2. User MUST select a department
3. API validates and rejects if missing
4. Department determines approval workflow

**Use Cases:**
- Emergency purchases not in budget
- New initiatives outside annual planning
- Opportunistic investments

## API Validation Rules

### Create Proposal Request
```json
{
  "category": "unbudgeted",
  "department_id": "uuid-required",  // ✅ REQUIRED
  "aop_project_id": null,            // Must be null
  ...
}
```

```json
{
  "category": "budgeted",
  "department_id": "uuid-optional",  // ✅ OPTIONAL (can override)
  "aop_project_id": "uuid-required", // ✅ REQUIRED
  ...
}
```

### Validation Errors

**Unbudgeted without department:**
```json
{
  "status": 422,
  "detail": {
    "message": "Department ID is required for unbudgeted proposals. Please select the department that will own this proposal.",
    "code": "VALIDATION_ERROR",
    "field": "department_id"
  }
}
```

**Budgeted without AOP:**
```json
{
  "status": 422,
  "detail": {
    "message": "AOP project ID is required for budgeted proposals. Either provide aop_project_id or change category to 'unbudgeted'",
    "code": "VALIDATION_ERROR",
    "field": "aop_project_id"
  }
}
```

## Service Layer Logic

```python
# In create_proposal method
if not department_id and aop_project_id:
    # For budgeted proposals, get department from AOP if not provided
    aop_stmt = select(AOPProject.department_id).where(AOPProject.id == aop_project_id)
    department_id = await session.execute(aop_stmt).scalar_one_or_none()
elif not department_id:
    # For unbudgeted, this should be caught by validation
    raise ValueError("Department ID is required")
```

## Frontend Implementation Guidelines

### For Budgeted Proposals:
1. User selects AOP Project
2. Department field auto-populates (read-only by default)
3. "Override Department" checkbox to enable manual selection
4. Show warning: "This will create a cross-department proposal"

### For Unbudgeted Proposals:
1. Department field is REQUIRED
2. Show dropdown of available departments
3. Validation error if not selected
4. Clear message: "Select the department that will own this proposal"

## Approval Workflow Impact

### Department-Based Routing:
```
Proposal Created
    ↓
Department Head Approval (based on department_id)
    ↓
Finance Team Review
    ↓
Executive Approval (if above threshold)
```

### Cross-Department Scenarios:
- If department differs from AOP: Both departments may need to approve
- Configurable via workflow rules

## Reporting & Analytics

### Department-wise Views:
- Proposals by department
- Budget utilization per department
- Approval TAT by department
- Cross-department initiatives tracking

### Data Model Benefits:
- Clean separation of concerns
- Flexible for cross-department needs
- Maintains audit trail
- Supports complex approval workflows

## Migration Considerations

For existing proposals without department_id:
1. Budgeted proposals: Backfill from AOP Project's department
2. Unbudgeted proposals: Require manual update or use default department
3. Add data migration script to handle legacy data

## Best Practices

1. **Always validate** department_id for unbudgeted proposals at API level
2. **UI should guide** users with clear messages about requirements
3. **Audit trail** should track department changes/overrides
4. **Reports** should handle both direct and inherited departments
5. **Permissions** may be department-based (users see their department's proposals)

## Summary

- **Budgeted**: Department optional, inherits from AOP, can override
- **Unbudgeted**: Department mandatory, no fallback available
- **Validation**: Enforced at API contract level
- **Flexibility**: Supports cross-department initiatives
- **Tracking**: Complete audit trail of department assignment