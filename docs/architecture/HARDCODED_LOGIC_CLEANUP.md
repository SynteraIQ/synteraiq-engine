# Hardcoded Logic Cleanup Summary

## Overview

Removed all hardcoded logic from the workflow system to achieve clean architecture with:
- ✅ No domain-specific logic in workflow engine
- ✅ No entity-specific conditionals in Temporal layer
- ✅ No legacy approval matrix fields
- ✅ Registry patterns for all extensibility points

## Changes Made

### 1. Removed Legacy Approval Matrix Fields

**File**: `core_platform/services/workflow/strategies/approval_matrix_strategy.py`

**Removed**:
- `applies_to` field handling (proposal_only, both, cross_util)
- Legacy conditional: `if applies_to == 'proposal_only'`

**Reason**: Workflow type matching (workflow_type = "cross_utilization") replaces the need for applies_to.

**Before**:
```python
# Check applies_to (legacy field)
applies_to = level_config.get('applies_to', 'both')
if applies_to == 'proposal_only':
    if context.workflow_context.get('workflow_type') == 'cross_utilization':
        continue
```

**After**:
```python
# (removed - handled by approval matrix workflow_type matching)
```

---

**File**: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

**Removed**:
- `applies_to` field handling
- `cross_util_min_amount` field handling
- `cross_util_max_amount` field handling

**Reason**: Approval matrices are now queried by workflow_type, so cross-util specific fields are unnecessary.

**Before**:
```python
# Check if this level applies to cross-util
applies_to = level.get('applies_to', 'both')
if applies_to == 'proposal_only':
    continue

# Get amount thresholds (use cross-util specific if available)
min_amount = level.get('cross_util_min_amount')
if min_amount is None:
    min_amount = level.get('amount_min', 0)

max_amount = level.get('cross_util_max_amount')
```

**After**:
```python
# Check amount_min threshold
min_amount = level.get('amount_min', 0)

# Check if shortfall amount meets threshold
if shortfall_amount >= Decimal(str(min_amount)):
    cross_util_levels.append(level)
```

### 2. Removed MultiHoDStrategy (Redundant)

**Deleted File**: `core_platform/services/workflow/strategies/multi_hod_strategy.py`

**Reason**: ApprovalMatrixStrategy now handles multi-entity approvals via:
- `resolver: "donor_departments"`
- `strategy: {"mode": "parallel"}`

**Updated Files**:
- `core_platform/services/workflow/strategies/resolver.py` - Removed registration
- `core_platform/services/workflow/strategies/__init__.py` - Removed exports

**Migration Path**:
```json
// OLD: Use multi_hod strategy
{
  "type": "approval_chain",
  "strategy": "multi_hod",
  "config": {
    "departments_source": "cross_util.donor_departments",
    "parallel": true
  }
}

// NEW: Use approval_matrix with resolver
{
  "type": "approval_chain",
  "strategy": "approval_matrix"
}

// Approval matrix config:
{
  "approval_levels": [
    {
      "business_role_code": "HOD",
      "resolver": "donor_departments",
      "strategy": {"mode": "parallel"}
    }
  ]
}
```

### 3. Replaced Hardcoded Entity Checks with Registry

**File**: `flow/temporal/activities/workflow_persistence.py`

**Created**:
- `core_platform/services/workflow/entity_lifecycle_registry.py` - EntityLifecycleHandler interface + registry
- `core_platform/services/finance/capex/workflow/capex_lifecycle_handler_adapter.py` - CapEx adapter

**Removed Hardcoded Checks** (3 occurrences):

**Before** (lines 1047, 1119, 1325):
```python
# Hardcoded entity type check
if workflow_run.entity_type == "capex_proposal":
    from core_platform.services.finance.capex.workflow import CapExProposalWorkflowLifecycleHandler

    handler = CapExProposalWorkflowLifecycleHandler(session)
    await handler.on_workflow_started(
        proposal_id=workflow_run.entity_id,
        workflow_run_id=workflow_run_id,
        step_name=step_name
    )
```

**After**:
```python
# Generic registry pattern
from core_platform.services.workflow.entity_lifecycle_registry import get_lifecycle_handler

handler = get_lifecycle_handler(workflow_run.entity_type, session)
if handler:
    await handler.on_workflow_started(
        entity_id=workflow_run.entity_id,
        workflow_run_id=workflow_run_id,
        step_name=step_name
    )
```

**Removed Outdated Comment**:
```python
# FUTURE: Add more entity types here (copy pattern above)
# elif workflow_run.entity_type == 'PurchaseOrder':
#     ...
```

**Replaced with**:
```python
# To add handler: Implement EntityLifecycleHandler and register in entity_lifecycle_registry.py
```

### 4. Enhanced Warning Messages

**File**: `flow/temporal/activities/workflow_persistence.py`

**Before**:
```python
f"⚠️ [LIFECYCLE-DISPATCHER]   - Available handlers: ['capex_proposal']\n"
```

**After**:
```python
from core_platform.services.workflow.entity_lifecycle_registry import get_lifecycle_handler_registry
registry = get_lifecycle_handler_registry()
available_types = [h.entity_type for h in registry._handlers.values()]

f"⚠️ [LIFECYCLE-DISPATCHER]   - Registered handlers: {available_types}\n"
f"⚠️ [LIFECYCLE-DISPATCHER]   - To add handler: Implement EntityLifecycleHandler and register in entity_lifecycle_registry.py\n"
```

## Architecture Benefits

### Before Cleanup

```
Temporal Activity (workflow_persistence.py)
    │
    ├─ if entity_type == "capex_proposal":  ❌ Hardcoded
    │   └─ CapExProposalWorkflowLifecycleHandler
    │
    ├─ if entity_type == "PurchaseOrder":   ❌ Would need code change
    │   └─ ...
    │
    └─ else: ❌ Silent failure

ApprovalMatrixStrategy
    │
    ├─ if entity_type == "CapExProposal":  ❌ Hardcoded
    │   └─ Load CapEx entity
    │
    ├─ if applies_to == "proposal_only":   ❌ Legacy logic
    │   └─ Skip for cross-util
    │
    └─ if cross_util_min_amount:           ❌ Legacy field
        └─ Check threshold
```

### After Cleanup

```
Temporal Activity (workflow_persistence.py)
    │
    └─ get_lifecycle_handler(entity_type, session)  ✅ Generic
        └─ EntityLifecycleHandlerRegistry
            ├─ capex_proposal → CapExProposalLifecycleHandlerAdapter
            ├─ purchase_order → POLifecycleHandlerAdapter (future)
            └─ contract → ContractLifecycleHandlerAdapter (future)

ApprovalMatrixStrategy
    │
    └─ get_adapter_registry().get_adapter(entity_type)  ✅ Generic
        └─ EntityAdapterRegistry
            ├─ CapExProposal → CapExProposalAdapter
            ├─ PurchaseOrder → POAdapter (future)
            └─ Contract → ContractAdapter (future)

Approval Matrix Query
    │
    └─ find_matching_matrix(workflow_type="cross_utilization")  ✅ Database-driven
        └─ Returns matrix with resolver-based levels
            ├─ resolver: "requesting_department"
            ├─ resolver: "donor_departments" (replaces MultiHoDStrategy)
            └─ resolver: "account"
```

## Adding New Entity Types (After Cleanup)

### 1. Add Entity Adapter

```python
# core_platform/services/workflow/adapters/purchase_order_adapter.py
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

### 2. Add Lifecycle Handler

```python
# core_platform/services/procurement/workflow/po_lifecycle_handler_adapter.py
class POLifecycleHandlerAdapter(EntityLifecycleHandler):
    @property
    def entity_type(self) -> str:
        return "purchase_order"

    async def on_workflow_started(self, entity_id, workflow_run_id, step_name):
        # Update PO status
        pass
```

### 3. Register Handlers

```python
# In entity_adapter_registry.py
from .purchase_order_adapter import PurchaseOrderAdapter
registry.register(PurchaseOrderAdapter())

# In entity_lifecycle_registry.py
from core_platform.services.procurement.workflow import POLifecycleHandlerAdapter
registry.register(POLifecycleHandlerAdapter(session=None))
```

### 4. Create Approval Matrices

```json
{
  "entity_type": "PurchaseOrder",
  "workflow_type": "standard",
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "PROCUREMENT_MANAGER",
      "resolver": "account",
      "amount_min": 0
    },
    {
      "level": 2,
      "business_role_code": "CFO",
      "resolver": "account",
      "amount_min": 100000
    }
  ]
}
```

**That's it!** No changes needed in:
- ❌ Temporal workflows
- ❌ ApprovalMatrixStrategy
- ❌ workflow_persistence.py
- ❌ ApprovalChainExecutor

## Backward Compatibility Notes

**NOT MAINTAINED** - Per user request:
> "let us use this opportunity to clean up any hardcoded logic, we do not need to worry about backward compatibility too"

**Breaking Changes**:
1. `multi_hod` strategy no longer exists
   - Migrate to `approval_matrix` with resolver field
2. Legacy approval matrix fields ignored:
   - `applies_to`
   - `cross_util_min_amount`
   - `cross_util_max_amount`
3. Entity lifecycle handler signatures changed:
   - `proposal_id` → `entity_id` (generic parameter name)

**Migration Required**:
- Update approval matrices to use `workflow_type` instead of `applies_to`
- Update approval matrices to use `resolver` field for multi-entity approvals
- Remove legacy field references from existing matrices

## Testing Impact

**Approval Matrix Tests**:
- Remove tests for `applies_to` field
- Remove tests for `cross_util_min_amount` field
- Add tests for `resolver` field (requesting_department, donor_departments, account)
- Add tests for `strategy.mode` (parallel)

**Integration Tests**:
- Update cross-util workflow tests to use new approval matrix structure
- Test entity lifecycle registry with multiple entity types

**Unit Tests**:
- Test EntityAdapterRegistry
- Test EntityLifecycleHandlerRegistry
- Test ApprovalMatrixStrategy with resolver types

## Files Changed Summary

### Created Files (8):
1. `core_platform/services/workflow/adapters/base.py`
2. `core_platform/services/workflow/adapters/registry.py`
3. `core_platform/services/workflow/adapters/capex_proposal_adapter.py`
4. `core_platform/services/workflow/adapters/__init__.py`
5. `core_platform/services/workflow/entity_lifecycle_registry.py`
6. `core_platform/services/finance/capex/workflow/capex_lifecycle_handler_adapter.py`
7. `docs/architecture/APPROVAL_CHAIN_IMPLEMENTATION.md`
8. `docs/architecture/HARDCODED_LOGIC_CLEANUP.md`

### Modified Files (5):
1. `core_platform/services/workflow/strategies/approval_matrix_strategy.py`
   - Removed legacy field handling
   - Added resolver support
   - Added entity adapter integration
2. `core_platform/services/workflow/strategies/resolver.py`
   - Removed MultiHoDStrategy registration
3. `core_platform/services/workflow/strategies/__init__.py`
   - Removed MultiHoDStrategy exports
4. `flow/temporal/activities/workflow_persistence.py`
   - Replaced hardcoded entity checks with registry
   - Updated lifecycle handler calls to use generic parameters
5. `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
   - Removed legacy field handling

### Deleted Files (1):
1. `core_platform/services/workflow/strategies/multi_hod_strategy.py`

## Conclusion

The workflow system is now **fully generic** with:
- ✅ Zero hardcoded entity types
- ✅ Zero legacy approval matrix fields
- ✅ Registry patterns for extensibility
- ✅ Clean separation of concerns
- ✅ Database-driven approval logic
- ✅ No domain knowledge in workflow engine or Temporal

Adding new entity types now requires:
1. Implement 2 adapters (Entity + Lifecycle)
2. Register them
3. Create approval matrices

**Zero changes** to workflow engine or Temporal code.
