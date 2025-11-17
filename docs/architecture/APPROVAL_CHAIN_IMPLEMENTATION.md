# Approval Chain Implementation Guide

## Overview

The approval chain system uses a **clean architecture** with **entity adapters** to keep domain logic out of the workflow engine. All approval logic is driven by **approval matrices** stored in the database.

## Architecture

### 1. Entity Adapter Pattern

**Purpose**: Decouple domain-specific logic from workflow engine

**Components**:
- `EntityAdapter` (base interface)
- `EntityAdapterRegistry` (factory)
- `CapExProposalAdapter` (CapEx implementation)

**Flow**:
```
ApprovalMatrixStrategy → EntityAdapterRegistry → CapExProposalAdapter
                                                   ↓
                                           Load entity + Extract attributes
```

**Benefits**:
- Workflow engine is completely generic
- Easy to add new entity types (just implement adapter)
- No CapEx-specific logic in workflow or Temporal layers

### 2. Approval Matrix Strategy

**Features**:
- **resolver**: Multi-entity approvals (requesting_department, donor_departments, account)
- **strategy**: Parallel vs sequential execution
- **when**: Conditional approvals (shortfall_exists, always)
- **approval_requirement**: Any/all for multi-approver steps

**Resolver Types**:

| Resolver               | Generates                      | Use Case                        |
|------------------------|--------------------------------|---------------------------------|
| `requesting_department`| 1 step (source HOD)            | Source department approval      |
| `donor_departments`    | N steps (1 per donor)          | Donor department approvals      |
| `account`              | 1 step (account-level role)    | VP, EVP, CEO approvals          |

## Cross-Util Workflow Configuration

### Workflow Definition

```json
{
  "id": "cross_utilization_workflow",
  "name": "Cross-Utilization Workflow",
  "entity_type": "CapExProposal",
  "steps": [
    {
      "id": "initiate_request",
      "type": "form",
      "name": "Initiate Cross-Utilization Request",
      "level": 1
    },
    {
      "id": "cross_util_approvals",
      "type": "approval_chain",
      "name": "Cross-Util Approval Chain",
      "strategy": "approval_matrix",
      "config": {},
      "level": 2
    },
    {
      "id": "dop_approvals",
      "type": "approval_chain",
      "name": "DoP Approval Chain",
      "strategy": "approval_matrix",
      "config": {},
      "level": 3
    },
    {
      "id": "trigger_io_wbs",
      "type": "notification",
      "name": "Trigger IO/WBS Creation",
      "level": 4
    }
  ]
}
```

### Approval Matrix 1: Cross-Util Matrix

**Query Conditions**:
- `workflow_type = "cross_utilization"`
- `amount = proposal.amount`

**Approval Levels**:

```json
{
  "workflow_type": "cross_utilization",
  "approval_levels": [
    {
      "level": 1,
      "level_order": 1,
      "business_role_code": "HOD",
      "resolver": "requesting_department",
      "name": "Source HOD Approval",
      "sla_hours": 48,
      "icon": "✅",
      "color": "blue"
    },
    {
      "level": 2,
      "level_order": 1,
      "business_role_code": "HOD",
      "resolver": "donor_departments",
      "strategy": {
        "mode": "parallel",
        "for_each": "donor_departments"
      },
      "approval_requirement": "all",
      "name": "Donor HOD Approval",
      "sla_hours": 72,
      "icon": "✅",
      "color": "green"
    },
    {
      "level": 3,
      "level_order": 1,
      "business_role_code": "SPG",
      "resolver": "account",
      "when": "shortfall_exists",
      "name": "SPG Intervention",
      "sla_hours": 48,
      "icon": "⚠️",
      "color": "orange"
    }
  ]
}
```

**Runtime Expansion** (for 3 donor departments):
1. Source HOD Approval (level 1)
2. HR HOD Approval (level 2, order 1) - parallel
3. IT HOD Approval (level 2, order 2) - parallel
4. Finance HOD Approval (level 2, order 3) - parallel
5. SPG Intervention (level 3) - only if shortfall exists

### Approval Matrix 2: Budgeted DoP Matrix

**Query Conditions**:
- `workflow_type = "budgeted"` (from proposal.category)
- `amount = final_requested_amount`

**Approval Levels**:

```json
{
  "workflow_type": "budgeted",
  "approval_levels": [
    {
      "level": 1,
      "level_order": 1,
      "business_role_code": "VP",
      "resolver": "account",
      "amount_min": 0,
      "name": "VP Approval",
      "sla_hours": 72,
      "icon": "✅",
      "color": "blue"
    },
    {
      "level": 2,
      "level_order": 1,
      "business_role_code": "EVP",
      "resolver": "account",
      "amount_min": 50,
      "name": "EVP Approval",
      "sla_hours": 72,
      "icon": "✅",
      "color": "purple"
    },
    {
      "level": 3,
      "level_order": 1,
      "business_role_code": "DyCEO",
      "resolver": "account",
      "amount_min": 100,
      "name": "Dy. CEO Approval",
      "sla_hours": 96,
      "icon": "✅",
      "color": "red"
    },
    {
      "level": 4,
      "level_order": 1,
      "business_role_code": "CEO",
      "resolver": "account",
      "amount_min": 200,
      "name": "CEO Approval",
      "sla_hours": 120,
      "icon": "✅",
      "color": "gold"
    }
  ]
}
```

**Runtime Expansion** (for ₹150L proposal):
1. VP Approval (level 1) - amount >= 0
2. EVP Approval (level 2) - amount >= 50
3. Dy. CEO Approval (level 3) - amount >= 100

CEO step is NOT created because amount < 200.

### Approval Matrix 3: Unbudgeted DoP Matrix

**Query Conditions**:
- `workflow_type = "unbudgeted"`
- `amount = final_requested_amount`

**Approval Levels**: Same as budgeted, but with different thresholds:

```json
{
  "workflow_type": "unbudgeted",
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "VP",
      "resolver": "account",
      "amount_min": 0,
      "name": "VP Approval"
    },
    {
      "level": 2,
      "business_role_code": "EVP",
      "resolver": "account",
      "amount_min": 25,
      "name": "EVP Approval"
    },
    {
      "level": 3,
      "business_role_code": "DyCEO",
      "resolver": "account",
      "amount_min": 50,
      "name": "Dy. CEO Approval"
    },
    {
      "level": 4,
      "business_role_code": "CEO",
      "resolver": "account",
      "amount_min": 100,
      "name": "CEO Approval"
    }
  ]
}
```

## Complete Cross-Util Flow

### Step-by-Step Execution

**Step 1: Initiate Request**
- User selects donor projects
- System calculates total allocation and shortfall
- Workflow context populated with:
  ```json
  {
    "cross_util": {
      "donor_departments": [
        {"id": "uuid-1", "code": "HR", "name": "Human Resources", "allocation": 50000},
        {"id": "uuid-2", "code": "IT", "name": "IT", "allocation": 75000},
        {"id": "uuid-3", "code": "FIN", "name": "Finance", "allocation": 25000}
      ],
      "shortfall": 0,
      "total_allocated": 150000
    },
    "requesting_department_id": "uuid-req"
  }
  ```

**Step 2: Cross-Util Approval Chain Expands**
- Strategy: `approval_matrix`
- Query: `workflow_type = "cross_utilization"`, `amount = 150000`
- Result: Cross-util matrix matched
- Expansion:
  1. Source HOD (requesting dept)
  2. HR HOD (parallel)
  3. IT HOD (parallel)
  4. Finance HOD (parallel)
  5. SPG (only if shortfall > 0)

**Step 3: DoP Approval Chain Expands**
- Strategy: `approval_matrix`
- Query: `workflow_type = "budgeted"`, `amount = 150000`
- Result: Budgeted DoP matrix matched
- Expansion:
  1. VP Approval
  2. EVP Approval
  3. Dy. CEO Approval

**Step 4: Trigger IO/WBS**
- Notification sent
- IO/WBS creation form triggered

## Key Benefits

### 1. Clean Architecture
- ✅ No domain logic in workflow engine
- ✅ No CapEx-specific code in Temporal workflows
- ✅ All entity logic isolated in adapters

### 2. Fully Matrix-Driven
- ✅ All approval rules in database (no hardcoded logic)
- ✅ Easy to change approval flows without code changes
- ✅ Support for complex multi-entity approvals

### 3. Generic & Extensible
- ✅ Works for any entity type (just implement adapter)
- ✅ Works for any approval scenario (just configure matrix)
- ✅ Easy to add new resolver types or conditions

## Adding New Entity Types

**Example: Purchase Order**

1. Create adapter:
```python
class PurchaseOrderAdapter(EntityAdapter):
    @property
    def entity_type(self) -> str:
        return "PurchaseOrder"

    async def load_entity(self, entity_id, session):
        # Load PO from database
        pass

    def extract_attributes(self, entity):
        return {
            "amount": float(entity.total_amount),
            "category": entity.category,
            "vendor_id": str(entity.vendor_id)
        }
```

2. Register adapter:
```python
# In registry.py _register_default_adapters()
from .purchase_order_adapter import PurchaseOrderAdapter
registry.register(PurchaseOrderAdapter())
```

3. Create approval matrices for PO scenarios

4. Done! Workflow engine automatically works with POs.

## Testing

### Unit Tests
- Test adapters extract correct attributes
- Test strategy generates correct steps for each resolver type
- Test when conditions evaluate correctly

### Integration Tests
- Test cross-util workflow end-to-end
- Test approval matrix matching
- Test parallel execution of donor HODs
- Test conditional SPG intervention

### Sample Test Data

**Proposal**:
```json
{
  "id": "prop-1",
  "amount": 150000,
  "category": "cross_utilization",
  "department_id": "dept-req"
}
```

**Workflow Context**:
```json
{
  "cross_util": {
    "donor_departments": [
      {"id": "dept-hr", "code": "HR", "allocation": 50000},
      {"id": "dept-it", "code": "IT", "allocation": 100000}
    ],
    "shortfall": 0
  },
  "requesting_department_id": "dept-req"
}
```

**Expected Expansion**:
- Step 2 expands to: Source HOD + HR HOD + IT HOD (no SPG)
- Step 3 expands to: VP + EVP + DyCEO

## Migration from Old System

**Before** (hardcoded in code):
```python
if proposal.category == "cross_utilization":
    steps.append(create_hod_step(proposal.department_id))
    for donor in donor_departments:
        steps.append(create_hod_step(donor.id))
```

**After** (configured in database):
```json
{
  "resolver": "donor_departments",
  "strategy": {"mode": "parallel"}
}
```

**Benefits**:
- Change approval flow without code deployment
- A/B test different approval configurations
- Different flows for different accounts/workspaces
