# Code-First Workflows - Future Enhancement Plan

## Current Architecture

We have **DefinitionExecutorWorkflow** - a database-driven workflow that executes workflow definitions created via React Flow UI.

This works great for:
- ✅ Business users creating workflows without code
- ✅ Flexible, multi-domain workflows
- ✅ Rapid workflow iteration
- ✅ Non-technical workflow management

## When to Add Code-First Workflows

Consider adding code-first workflows when you have:

### 1. **Complex Domain Logic**
Workflows with intricate business rules that are hard to express in visual builder:
- Multi-step calculations with branches
- Complex state machines
- Advanced error handling and retry logic

### 2. **Performance-Critical Workflows**
Workflows where every millisecond counts:
- High-frequency operations
- Real-time processing
- Minimal overhead required

### 3. **Developer-Owned Processes**
Workflows that developers maintain and evolve:
- System integrations
- Data pipelines
- Infrastructure automation

## Proposed Structure

```
flow/temporal/workflows/
├── definition_executor_workflow.py    # Database-driven (current)
├── domain/                            # Code-first workflows by domain
│   ├── __init__.py
│   ├── finance/
│   │   ├── __init__.py
│   │   ├── complex_budget_reallocation_workflow.py
│   │   └── multi_year_planning_workflow.py
│   ├── hr/
│   │   ├── __init__.py
│   │   └── onboarding_workflow.py
│   └── procurement/
│       ├── __init__.py
│       └── vendor_onboarding_workflow.py
└── system/                            # System/internal workflows
    ├── __init__.py
    └── data_migration_workflow.py
```

## Example: Code-First Workflow

```python
# flow/temporal/workflows/domain/finance/budget_reallocation_workflow.py

from temporalio import workflow
from flow.temporal.models import WorkflowInput, WorkflowOutput

@workflow.defn
class BudgetReallocationWorkflow:
    """
    Code-first workflow for complex budget reallocation.

    This workflow handles multi-department budget transfers with:
    - Cascading approvals
    - Automatic rollback on rejection
    - Real-time budget constraint checking
    - Multi-year planning logic
    """

    @workflow.run
    async def run(self, input: BudgetReallocationInput) -> BudgetReallocationOutput:
        # Complex logic that's easier in code than visual builder
        # ...
```

## Migration Strategy

**Phase 1: Keep Definition-Based for 90% of Workflows**
- Most workflows stay in visual builder
- Simple, flexible, business-user friendly

**Phase 2: Add Code-First for Complex Cases**
- Identify 3-5 complex workflows
- Implement as code-first
- Compare maintenance cost

**Phase 3: Hybrid Approach**
- Definition-based: Standard approval flows, notifications
- Code-first: Complex domain logic, system workflows

## Decision Criteria

| Factor | Definition-Based | Code-First |
|--------|-----------------|------------|
| Complexity | Simple to moderate | High complexity |
| Ownership | Business users | Developers |
| Change Frequency | High | Low to moderate |
| Performance Needs | Standard | Performance-critical |
| Testing Requirements | UI testing | Unit + integration tests |
| Domain Logic | Configurable | Hard-coded business rules |

## Recommendation

**Start Date:** When you have a workflow that:
1. Takes >500 lines to implement in definition-based approach
2. Has complex branching that's hard to visualize
3. Requires developer-level expertise to maintain
4. Benefits from type-safe, compiled checks

**Don't Start:** If current definition-based approach works well!

---

**Status:** Planning (not implemented yet)
**Last Updated:** 2025-11-02
**Next Review:** When first complex workflow is identified
