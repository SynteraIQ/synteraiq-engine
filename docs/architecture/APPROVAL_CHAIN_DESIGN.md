# Approval Chain Step Type - Architecture Design

**Version**: 1.0
**Date**: 2025-01-14
**Status**: Proposed
**Author**: SynteraIQ Engineering

---

## Table of Contents

1. [Problem Statement](#problem-statement)
2. [Current Implementation](#current-implementation)
3. [Proposed Solution](#proposed-solution)
4. [Architecture Overview](#architecture-overview)
5. [Component Design](#component-design)
6. [Data Flow](#data-flow)
7. [Strategy Pattern](#strategy-pattern)
8. [Context Paths](#context-paths)
9. [Examples](#examples)
10. [Migration Path](#migration-path)

---

## Problem Statement

### Background

The cross-utilization workflow requires dynamic approval chains that are determined at runtime based on:
- **Adjusted amounts** (after HOD/SPG edits)
- **Organizational context** (departments, projects)
- **Approval matrices** (DoP delegation rules)

### Current Limitations

1. **Hardcoded Steps**: Approval steps are statically defined in workflow definitions
2. **No Amount-Based Routing**: Cannot create VP/EVP/DyCEO/CEO chain based on final amount
3. **Special-Case Code**: Donor HOD expansion has custom logic, not reusable
4. **Inflexible**: Adding new dynamic approval patterns requires code changes

### Business Requirements

After cross-util HOD and SPG approvals:
- System must determine **final adjusted amount**
- Based on amount, create appropriate **DoP approval chain**:
  - ≤ 5L: No DoP approval
  - > 5L ≤ 10L: VP
  - > 10L ≤ 15L: VP → EVP
  - > 15L ≤ 20L: VP → EVP → Dy. CEO
  - > 20L: VP → EVP → Dy. CEO → CEO

Similar dynamic expansion needed for:
- **Donor HODs**: One approval per donor department (parallel)
- **Custom approval chains**: Future business rules

---

## Current Implementation

### Workflow Step Creation

**Location**: `capex_workflow_resolution_service.py:_generate_workflow_definition()`

**Current flow**:
```python
steps = [
    trigger_step,
    initiator_hod_step,
    spg_step,  # Conditional
    donor_hod_placeholder,  # Special case - expands later
    # ❌ Missing: DoP chain
]
```

### Donor HOD Special Case

**File**: `cross_util_workflow_generator.py`

**Current approach**:
- Creates a **placeholder** step marked as `dynamic=True`
- Custom method `generate_donor_hod_steps()` expands placeholder after allocations
- **Problem**: Not reusable for DoP or other dynamic chains

### Issues

1. **No abstraction**: Donor HOD expansion is one-off code
2. **No DoP chain**: Currently missing from workflow
3. **Not extensible**: Adding new dynamic patterns requires new custom code
4. **Tight coupling**: Expansion logic mixed with workflow generation

---

## Proposed Solution

### Composite Step Type: `approval_chain`

Introduce a new **composite step type** that acts as a placeholder and expands into multiple approval steps at runtime.

**Key Concept**: Declarative placeholder → Runtime expansion

```json
{
  "id": "dop_approval_chain",
  "type": "approval_chain",  // ← New composite type
  "name": "Director of Planning Approvals",
  "config": {
    "strategy": "dop_matrix",  // Which expansion strategy to use
    "amount_path": "cross_util.final_amount",  // Where to find amount
    "matrix_id_path": "capex.matched_matrix_id"  // Where to find matrix
  }
}
```

### Benefits

1. **Declarative**: Workflow definition simply declares "insert chain here"
2. **Dynamic**: Actual steps resolved at runtime from context
3. **Reusable**: Same pattern for DoP, Donor HODs, future chains
4. **Extensible**: New strategies via plugin pattern
5. **Context-aware**: Reads final state from workflow run context
6. **Testable**: Strategies can be unit tested independently

---

## Architecture Overview

### High-Level Components

```
┌─────────────────────────────────────────────────────────────────┐
│                    Workflow Definition                          │
│  (Design-time: Static blueprint with approval_chain placeholders) │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         │ Workflow Run Created
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Workflow Run                               │
│  (Runtime: Dynamic context + StepRun entities)                  │
│                                                                 │
│  Context: {                                                     │
│    "cross_util": {                                              │
│      "final_amount": 15000000,                                  │
│      "donor_departments": ["IT", "HR"]                          │
│    },                                                           │
│    "capex": {                                                   │
│      "matched_matrix_id": "uuid"                                │
│    }                                                            │
│  }                                                              │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         │ approval_chain step executed
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│              ApprovalChainExecutor                              │
│  1. Parse chain step config                                     │
│  2. Extract context values (amount, departments, etc.)          │
│  3. Resolve strategy (dop_matrix, multi_hod, etc.)              │
│  4. Generate expanded approval steps                            │
│  5. Create StepRun entities                                     │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
        ┌────────────────┴──────────────────┐
        │                                   │
        ▼                                   ▼
┌──────────────────┐           ┌───────────────────────┐
│ DoPMatrixStrategy│           │  MultiHoDStrategy     │
│                  │           │                       │
│ Reads: amount    │           │ Reads: departments    │
│ Returns: VP, EVP,│           │ Returns: HOD₁, HOD₂... │
│   DyCEO, CEO     │           │   (parallel)          │
└──────────────────┘           └───────────────────────┘
```

### Component Layers

| Layer | Component | Responsibility |
|-------|-----------|----------------|
| **Definition** | ApprovalChainStepConfig | Pydantic model for chain config |
| **Execution** | ApprovalChainExecutor | Orchestrates chain expansion |
| **Strategy** | ApprovalChainStrategy (interface) | Abstract strategy contract |
| **Strategies** | DoPMatrixStrategy, MultiHoDStrategy | Concrete expansion logic |
| **Resolution** | ApprovalChainStrategyResolver | Factory for strategies |
| **Integration** | StepExecutor | Triggers chain expansion |

---

## Component Design

### 1. Pydantic Models

**File**: `core_platform/entities/workflow/steps/approval_chain.py`

```python
from pydantic import BaseModel, Field
from typing import Literal, Optional, Dict, Any

class ApprovalChainConfig(BaseModel):
    """Configuration for approval chain expansion."""

    strategy: str = Field(
        ...,
        description="Strategy name (dop_matrix, multi_hod, custom, etc.)"
    )

    # Context paths (JSONPath expressions)
    amount_path: Optional[str] = Field(
        None,
        description="Path to amount in context (e.g., 'cross_util.final_amount')",
        example="cross_util.final_amount"
    )

    matrix_id_path: Optional[str] = Field(
        None,
        description="Path to approval matrix ID (e.g., 'capex.matched_matrix_id')",
        example="capex.matched_matrix_id"
    )

    departments_path: Optional[str] = Field(
        None,
        description="Path to departments list (e.g., 'cross_util.donor_departments')",
        example="cross_util.donor_departments"
    )

    org_unit_path: Optional[str] = Field(
        None,
        description="Path to organizational unit (e.g., 'capex.org_unit')",
        example="capex.department_id"
    )

    # Execution options
    parallel: bool = Field(
        False,
        description="Whether expanded steps should run in parallel"
    )

    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional strategy-specific metadata"
    )


class ApprovalChainStepConfig(BaseStepConfig):
    """Composite step that expands into multiple approval steps at runtime."""

    type: Literal["approval_chain"] = "approval_chain"
    config: ApprovalChainConfig

    def is_composite(self) -> bool:
        """Indicate this is a composite step."""
        return True
```

### 2. Strategy Interface

**File**: `core_platform/services/workflow/strategies/approval_chain_strategy.py`

```python
from abc import ABC, abstractmethod
from typing import List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession

class ApprovalChainStrategy(ABC):
    """
    Abstract strategy for expanding approval chains.

    Strategies implement different expansion logic:
    - DoPMatrixStrategy: Expand by amount (VP/EVP/DyCEO/CEO)
    - MultiHoDStrategy: Expand to N HOD approvals (parallel)
    - CustomStrategy: Business-specific logic
    """

    @abstractmethod
    async def resolve_steps(
        self,
        config: ApprovalChainConfig,
        context: Dict[str, Any],
        session: AsyncSession
    ) -> List[Dict[str, Any]]:
        """
        Generate concrete approval steps based on context.

        Args:
            config: Approval chain configuration
            context: Workflow run context (contains amounts, departments, etc.)
            session: Database session for lookups

        Returns:
            List of approval step dictionaries (to be converted to StepRuns)
        """
        pass

    def extract_value(self, context: Dict[str, Any], path: str) -> Any:
        """
        Extract value from context using dot notation path.

        Example:
            extract_value(context, "cross_util.final_amount")
            → context["cross_util"]["final_amount"]
        """
        keys = path.split(".")
        value = context
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
        return value
```

### 3. Executor

**File**: `core_platform/services/workflow/execution/approval_chain_executor.py`

```python
class ApprovalChainExecutor:
    """Executes approval_chain steps by expanding them into concrete approvals."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.strategy_resolver = ApprovalChainStrategyResolver()

    async def expand_chain_step(
        self,
        workflow_run_id: UUID,
        chain_step_run: StepRun
    ) -> List[StepRun]:
        """
        Expand approval_chain placeholder into concrete approval steps.

        Process:
        1. Parse chain step config
        2. Get workflow run context
        3. Resolve strategy
        4. Generate expanded steps
        5. Create StepRun entities
        6. Mark chain step as completed

        Returns:
            List of new StepRun entities (not yet persisted)
        """
        # Implementation in Technical Spec
        ...
```

---

## Data Flow

### Sequence Diagram

```
┌──────┐       ┌────────────┐       ┌──────────────┐       ┌──────────┐
│Client│       │Workflow Eng│       │Chain Executor│       │ Strategy │
└──┬───┘       └─────┬──────┘       └──────┬───────┘       └────┬─────┘
   │                 │                     │                    │
   │ Complete HOD    │                     │                    │
   │────────────────>│                     │                    │
   │                 │                     │                    │
   │                 │ Update context      │                    │
   │                 │ (final_amount=15L)  │                    │
   │                 │                     │                    │
   │                 │ Execute next step   │                    │
   │                 │ (approval_chain)    │                    │
   │                 │─────────────────────>│                    │
   │                 │                     │                    │
   │                 │                     │ Get strategy       │
   │                 │                     │───────────────────>│
   │                 │                     │                    │
   │                 │                     │ resolve_steps()    │
   │                 │                     │ (amount=15L)       │
   │                 │                     │<───────────────────│
   │                 │                     │                    │
   │                 │                     │ Returns: [VP, EVP, │
   │                 │                     │   DyCEO]           │
   │                 │                     │                    │
   │                 │  Create StepRuns    │                    │
   │                 │<─────────────────────│                    │
   │                 │  [VP, EVP, DyCEO]   │                    │
   │                 │                     │                    │
   │ Return updated  │                     │                    │
   │ workflow        │                     │                    │
   │<────────────────│                     │                    │
```

### Context Evolution

**Initial Context** (Workflow Start):
```json
{
  "capex": {
    "proposal_id": "uuid",
    "initial_amount": 5010.0,
    "matched_matrix_id": "uuid",
    "department_id": "uuid"
  },
  "cross_util": {
    "type": "internal",
    "shortfall_amount": 10.0,
    "final_amount": 5010.0,  // Initially same as initial_amount
    "donor_departments": []   // Empty until HOD selects
  }
}
```

**After HOD Approval** (Context Updated):
```json
{
  "capex": { /* unchanged */ },
  "cross_util": {
    "type": "internal",
    "shortfall_amount": 10.0,
    "final_amount": 15000000.0,  // ← Updated after HOD edits
    "donor_departments": ["IT", "HR"]  // ← Selected by HOD
  }
}
```

**Chain Expansion Triggered**:
- `dop_approval_chain` step reads `cross_util.final_amount`
- DoPMatrixStrategy sees amount = 15M
- Returns: [VP, EVP, DyCEO] steps

---

## Strategy Pattern

### Strategy Registry

```python
class ApprovalChainStrategyResolver:
    """Factory for approval chain strategies."""

    strategies = {
        "dop_matrix": DoPMatrixStrategy,
        "multi_hod": MultiHoDStrategy,
        # Future: "budget_based", "custom_rules", etc.
    }

    def get_strategy(self, name: str) -> ApprovalChainStrategy:
        if name not in self.strategies:
            raise ValueError(f"Unknown strategy: {name}")
        return self.strategies[name]()
```

### Strategy 1: DoP Matrix

**Purpose**: Expand to VP/EVP/DyCEO/CEO based on amount

**Logic**:
```python
class DoPMatrixStrategy(ApprovalChainStrategy):
    async def resolve_steps(self, config, context, session):
        # 1. Extract amount
        amount = self.extract_value(context, config.amount_path)

        # 2. Determine approval levels
        steps = []
        if amount > 500000:  # > 5L
            steps.append({"role": "VP", "level": 1, ...})
        if amount > 1000000:  # > 10L
            steps.append({"role": "EVP", "level": 2, ...})
        if amount > 1500000:  # > 15L
            steps.append({"role": "DyCEO", "level": 3, ...})
        if amount > 2000000:  # > 20L
            steps.append({"role": "CEO", "level": 4, ...})

        return steps
```

### Strategy 2: Multi HOD

**Purpose**: Create N parallel HOD approvals (one per department)

**Logic**:
```python
class MultiHoDStrategy(ApprovalChainStrategy):
    async def resolve_steps(self, config, context, session):
        # 1. Extract departments
        departments = self.extract_value(context, config.departments_path)

        # 2. Create one approval per department
        steps = []
        for dept_id in departments:
            dept = await get_department(dept_id, session)
            steps.append({
                "role": "HOD",
                "department_id": dept_id,
                "department_name": dept.name,
                "parallel": True,
                ...
            })

        return steps
```

---

## Context Paths

### Naming Convention

Use **dot notation** for nested paths:
- `capex.proposal_id` → `context["capex"]["proposal_id"]`
- `cross_util.final_amount` → `context["cross_util"]["final_amount"]`

### Standard Paths

| Path | Type | Description |
|------|------|-------------|
| `capex.proposal_id` | UUID | Proposal entity ID |
| `capex.initial_amount` | Decimal | Original requested amount |
| `capex.matched_matrix_id` | UUID | Approval matrix used |
| `capex.department_id` | UUID | Requesting department |
| `cross_util.type` | string | Cross-util type (internal/external) |
| `cross_util.shortfall_amount` | Decimal | Budget shortfall |
| `cross_util.final_amount` | Decimal | **Amount after HOD/SPG adjustments** |
| `cross_util.donor_departments` | List[UUID] | Selected donor departments |

---

## Examples

### Example 1: DoP Approval Chain

**Workflow Definition** (static):
```json
{
  "steps": [
    {
      "id": "trigger",
      "type": "trigger",
      ...
    },
    {
      "id": "hod_approval",
      "type": "approval",
      "assignment": {"type": "business_role", "role_code": "HOD"},
      ...
    },
    {
      "id": "dop_chain",
      "type": "approval_chain",
      "name": "DoP Approvals",
      "config": {
        "strategy": "dop_matrix",
        "amount_path": "cross_util.final_amount"
      }
    }
  ]
}
```

**Runtime Expansion** (amount = 15M):
```json
{
  "expanded_steps": [
    {
      "id": "dop_chain_vp",
      "type": "approval",
      "name": "VP Approval",
      "assignment": {"type": "business_role", "role_code": "VP"},
      "level": 1,
      "parent_chain_id": "dop_chain"
    },
    {
      "id": "dop_chain_evp",
      "type": "approval",
      "name": "EVP Approval",
      "assignment": {"type": "business_role", "role_code": "EVP"},
      "level": 2,
      "parent_chain_id": "dop_chain"
    },
    {
      "id": "dop_chain_dy_ceo",
      "type": "approval",
      "name": "Dy. CEO Approval",
      "assignment": {"type": "business_role", "role_code": "DyCEO"},
      "level": 3,
      "parent_chain_id": "dop_chain"
    }
  ]
}
```

### Example 2: Multi-HOD Chain

**Workflow Definition**:
```json
{
  "id": "donor_hod_chain",
  "type": "approval_chain",
  "name": "Donor Department HOD Approvals",
  "config": {
    "strategy": "multi_hod",
    "departments_path": "cross_util.donor_departments",
    "parallel": true
  }
}
```

**Runtime Expansion** (departments = ["IT", "HR"]):
```json
{
  "expanded_steps": [
    {
      "id": "donor_hod_chain_IT",
      "type": "approval",
      "name": "IT HOD Approval",
      "assignment": {
        "type": "business_role",
        "role_code": "HOD",
        "department_id": "IT-uuid"
      },
      "parallel": true
    },
    {
      "id": "donor_hod_chain_HR",
      "type": "approval",
      "name": "HR HOD Approval",
      "assignment": {
        "type": "business_role",
        "role_code": "HOD",
        "department_id": "HR-uuid"
      },
      "parallel": true
    }
  ]
}
```

---

## Migration Path

### Phase 1: Implement Core

1. Create Pydantic models
2. Implement strategy interface
3. Create DoPMatrixStrategy
4. Create ApprovalChainExecutor
5. Integrate with StepExecutor

### Phase 2: Migrate Donor HOD

1. Create MultiHoDStrategy
2. Replace current donor HOD placeholder with approval_chain
3. Remove custom `generate_donor_hod_steps()` code
4. Test backward compatibility

### Phase 3: Add DoP Chain

1. Add dop_chain step to workflow definitions
2. Update context population
3. Test end-to-end flow

### Backward Compatibility

- **Old workflows**: Continue to work (no approval_chain steps)
- **New workflows**: Use approval_chain
- **No breaking changes**: Additive only

---

## Conclusion

The `approval_chain` step type provides:
- ✅ **Flexibility**: Runtime determination of approval chains
- ✅ **Reusability**: Same pattern for DoP, HOD, future chains
- ✅ **Extensibility**: New strategies via plugin pattern
- ✅ **Clarity**: Workflow definitions clearly show dynamic points
- ✅ **Maintainability**: Strategy logic isolated and testable

**Next Steps**: Proceed to Technical Specification for detailed implementation guidance.
