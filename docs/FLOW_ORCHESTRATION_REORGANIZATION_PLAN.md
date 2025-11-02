# Flow Orchestration & Agent Architecture Reorganization Plan

**Date:** November 2, 2025
**Branch:** `feature/workflow-architecture-cleanup`
**Status:** 📋 **PLANNING - COMPREHENSIVE ANALYSIS**

---

## 📊 **CURRENT STATE ANALYSIS**

### **Directory Structure Overview**

```
flow/                           (18,064 total lines, 65 files)
├── agents/                     (3,779 lines, 20 files)
│   ├── base_agent.py          (327 lines)
│   ├── registry.py            (455 lines)
│   ├── core/                  (2,224 lines, 9 agents)
│   │   ├── approval_agent.py  (568 lines)
│   │   ├── entity_agent.py    (342 lines)
│   │   ├── notification_agent.py (310 lines)
│   │   ├── data_agent.py      (297 lines)
│   │   ├── workflow_agent.py  (260 lines)
│   │   ├── resolve_approvers.py (262 lines)
│   │   ├── start_agent.py     (95 lines)
│   │   └── end_agent.py       (72 lines)
│   └── domain/finance/        (751 lines, 6 agents)
│       ├── cross_utilization.py (312 lines)
│       ├── budget_check.py    (188 lines)
│       ├── budget_transfer.py (176 lines)
│       └── [3 stub agents]    (25 lines each)
│
├── temporal/                   (4,365 lines, 15 files)
│   ├── workflows/
│   │   └── universal_workflow.py (1,532 lines) ⚠️ LARGE
│   ├── activities/             (3,195 lines, 9 files)
│   │   ├── workflow_persistence.py (765 lines) ⚠️ LARGE
│   │   ├── notifications.py   (639 lines) ⚠️ LARGE
│   │   ├── decision_handler.py (357 lines)
│   │   ├── cross_util_activities.py (314 lines)
│   │   ├── workflow_tracking.py (280 lines)
│   │   ├── capex_activities.py (269 lines)
│   │   ├── execution.py       (257 lines)
│   │   ├── entity_updates.py  (183 lines)
│   │   └── approval_persistence.py (131 lines)
│   ├── client.py              (88 lines)
│   ├── worker.py              (330 lines)
│   └── models.py              (247 lines)
│
├── builder/                    (2,353 lines, 8 files)
│   ├── transformer/
│   │   ├── react_flow/parser.py (551 lines)
│   │   ├── internal/builder.py (467 lines)
│   │   ├── internal/validator.py (435 lines)
│   │   └── orchestrator.py    (340 lines)
│   └── models/react_flow_models.py (437 lines)
│
├── core/                       (2,510 lines, 4 files)
│   ├── models.py              (862 lines) ⚠️ LARGE
│   ├── executor.py            (658 lines)
│   ├── validator.py           (535 lines)
│   └── registry.py            (455 lines)
│
├── rules/                      (1,891 lines, 4 files)
│   ├── engine.py              (795 lines) ⚠️ LARGE
│   ├── models.py              (593 lines)
│   └── evaluators.py          (442 lines)
│
├── events/                     (891 lines, 6 files)
│   ├── registry.py            (392 lines)
│   ├── emitter.py             (236 lines)
│   ├── base.py                (145 lines)
│   └── listeners/example_events.py (65 lines)
│
├── tools/                      (957 lines, 5 files)
│   ├── registry.py            (495 lines)
│   ├── base.py                (304 lines)
│   └── builtin/notification_tools.py (106 lines)
│
└── utils/                      (115 lines, 2 files)
    └── react_flow_transformer.py (103 lines)
```

---

## 🎯 **ARCHITECTURE OVERVIEW**

### **Current Flow Architecture**

```
┌──────────────────────────────────────────────────────────────────┐
│                        TEMPORAL WORKFLOW                          │
│  universal_workflow.py (1,532 lines)                              │
│  - Orchestrates step execution                                    │
│  - Manages workflow state                                         │
│  - Handles signals (approve, pause, resume)                       │
└────────────────────┬─────────────────────────────────────────────┘
                     │
                     ├─── Activities ─────────────────────────────┐
                     │    - workflow_persistence.py (765 lines)   │
                     │    - notifications.py (639 lines)          │
                     │    - decision_handler.py (357 lines)       │
                     │    - [6 more activities]                   │
                     └────────────────────────────────────────────┘
                     │
                     ├─── Agent Registry ─────────────────────────┐
                     │    - Resolves agents by type               │
                     │    - Core agents (built-in)                │
                     │    - Domain agents (finance, HR, etc.)     │
                     │    - Custom agents (workspace-specific)    │
                     └────────────────────────────────────────────┘
                     │
                     ├─── Core Agents ────────────────────────────┐
                     │    - approval_agent (568 lines)            │
                     │    - entity_agent (342 lines)              │
                     │    - notification_agent (310 lines)        │
                     │    - data_agent (297 lines)                │
                     │    - [5 more agents]                       │
                     └────────────────────────────────────────────┘
                     │
                     └─── Domain Agents ──────────────────────────┐
                          - Finance: cross_util, budget_check     │
                          - [Future: HR, Procurement, etc.]       │
                          └────────────────────────────────────────┘
```

### **Universal Workflow Pattern**

**Key Concept:** One workflow, many agents

```python
@workflow.defn
class UniversalWorkflow:
    """
    Domain-agnostic workflow executor.

    Executes ANY workflow definition through dynamic agent resolution.
    """

    async def run(self, input: WorkflowInput) -> WorkflowOutput:
        # 1. Execute step groups sequentially or in parallel
        for step_group in workflow_definition.step_groups:
            await self._execute_step_group(step_group)

    async def _execute_step(self, step: Step):
        # 2. Resolve agent dynamically
        agent = registry.resolve(step.agent_type)

        # 3. Execute agent via activity
        result = await workflow.execute_activity(
            execute_agent,
            args=[agent_type, step.inputs]
        )
```

**Benefits:**
- ✅ No per-entity workflows (CapEx, HR, etc.)
- ✅ All business logic in agents
- ✅ Workflows for orchestration only
- ✅ Easy to add new entity types

---

## 🔥 **CRITICAL ISSUES IDENTIFIED**

### **Issue #1: universal_workflow.py Too Large (1,532 lines)**

**Problem:** God class anti-pattern in Temporal workflow

**Responsibilities (too many):**
1. Workflow execution (step groups, steps)
2. State management (workflow state, step state)
3. Signal handling (approve, pause, resume, cancel)
4. Approval decision tracking
5. Step execution (sequential, parallel, conditional)
6. Error handling and retries
7. Tracking events
8. Query handling (workflow state, step state)
9. Timeout management
10. Dynamic step injection (cross-util)

**Methods:** 30+ methods in single workflow class

**Impact:**
- Hard to understand
- Hard to test (Temporal workflows are complex to test)
- Violates Single Responsibility Principle
- High cyclomatic complexity

**Evidence:**
```python
@workflow.defn
class UniversalWorkflow:
    # State management (100+ lines)
    def __init__(self): ...

    # Main execution (200+ lines)
    @workflow.run
    async def run(self, input: WorkflowInput) -> WorkflowOutput: ...

    # Step group execution (300+ lines)
    async def _execute_step_group(self, step_group: StepGroup): ...
    async def _execute_steps_sequential(self, steps: List[Step]): ...
    async def _execute_steps_parallel(self, steps: List[Step]): ...

    # Single step execution (200+ lines)
    async def _execute_step(self, step: Step): ...
    async def _resolve_step_inputs(self, step: Step): ...

    # Signals (300+ lines)
    @workflow.signal
    async def approve_step(self, decision: ApprovalDecision): ...
    @workflow.signal
    async def pause(self): ...
    @workflow.signal
    async def resume(self): ...
    @workflow.signal
    async def cancel(self, reason: str): ...

    # Queries (200+ lines)
    @workflow.query
    def get_state(self) -> WorkflowState: ...
    @workflow.query
    def get_step_state(self, step_id: str): ...

    # Tracking (100+ lines)
    async def _track_event(self, event: TrackingEvent): ...

    # Error handling (100+ lines)
    async def _handle_step_error(self, step: Step, error: Exception): ...
```

**Fix:** Extract into mixins or helper classes (see proposed structure)

---

### **Issue #2: Large Activity Files**

**Problem:** Some activities are too large

| Activity | Lines | Issue |
|----------|-------|-------|
| `workflow_persistence.py` | 765 | Multiple persistence operations |
| `notifications.py` | 639 | Multiple notification channels |
| `decision_handler.py` | 357 | Complex approval logic |

**Impact:**
- Hard to understand what each activity does
- Mixed concerns (persistence + logic)
- Hard to test individually

**Fix:** Split into focused activities

---

### **Issue #3: Stub Domain Agents (3 files)**

**Problem:** Placeholder agents that do nothing

```
flow/agents/domain/finance/
├── gl_posting.py           (25 lines) - stub
├── roi_calculator.py       (25 lines) - stub
└── three_way_match.py      (25 lines) - stub
```

**Evidence:**
```python
class GLPostingAgent(BaseAgent):
    """GL Posting Agent - STUB"""

    async def execute(self, input):
        # TODO: Implement GL posting logic
        raise NotImplementedError("GL Posting not yet implemented")
```

**Impact:**
- Confusing (looks like features exist, but don't)
- Clutters codebase
- May cause runtime errors if called

**Fix:** Delete stubs or move to examples/

---

### **Issue #4: Duplicate Registries (2 files)**

**Problem:** Two registry implementations

```
flow/agents/registry.py (455 lines)  - Agent registry
flow/core/registry.py   (455 lines)  - Also agent registry?
```

**Need to verify:** Are these duplicates or serving different purposes?

**Fix:** Consolidate if duplicate, or rename for clarity

---

### **Issue #5: core/models.py Too Large (862 lines)**

**Problem:** Many model classes in one file

**Contents:**
- WorkflowDefinition
- StepGroup
- Step
- StepRule
- WorkflowRun
- StepRun
- WorkflowStatus
- StepStatus
- ExecutionType
- StepType
- [10+ more classes]

**Impact:**
- Hard to find specific models
- Import everything when you need one model
- Violates separation of concerns

**Fix:** Split into multiple files by concern

---

### **Issue #6: Unclear Separation: builder/ vs core/**

**Problem:** Overlapping responsibilities

**builder/ directory:**
- Transforms React Flow JSON → internal models
- Validates workflow definitions
- Builds workflow structures

**core/ directory:**
- Contains models (used by builder)
- Contains executor (executes workflows)
- Contains validator (also validates?)

**Question:** Why is validation in both places?

**Fix:** Clear separation of concerns

---

### **Issue #7: rules/ Engine Not Well Integrated**

**Problem:** Rules engine exists but unclear how it's used

```
flow/rules/
├── engine.py      (795 lines) - Rule execution engine
├── models.py      (593 lines) - Rule models
└── evaluators.py  (442 lines) - Rule evaluators
```

**Questions:**
- Is this used by the workflow engine?
- Is it for conditional step execution?
- Is it a separate feature?

**Need:** Better documentation and integration

---

## 🎯 **PROPOSED REORGANIZATION**

### **Principle 1: Separation of Concerns**

```
flow/
├── orchestration/    - Temporal workflows and activities
├── agents/           - Agent implementations
├── models/           - Domain models (split by concern)
├── builder/          - Workflow builder (keep as-is)
├── rules/            - Rules engine (keep as-is)
├── events/           - Event system (keep as-is)
├── tools/            - Tool registry (keep as-is)
└── shared/           - Shared utilities
```

### **Principle 2: Split Large Files**

**universal_workflow.py (1,532 lines) → Split into:**
```
orchestration/workflows/
├── universal_workflow.py       (200 lines) - Main workflow entry point
├── mixins/
│   ├── state_management.py     (150 lines) - State management
│   ├── signal_handlers.py      (200 lines) - Signal handling
│   ├── query_handlers.py       (150 lines) - Query handling
│   └── execution_logic.py      (300 lines) - Step execution
└── helpers/
    ├── step_executor.py        (200 lines) - Step execution logic
    ├── approval_tracker.py     (150 lines) - Approval tracking
    └── error_handler.py        (150 lines) - Error handling
```

**Benefit:** Each file < 300 lines, focused responsibility

### **Principle 3: Split Activities by Concern**

**Before:**
```
activities/
├── workflow_persistence.py (765 lines) - Everything persistence
└── notifications.py        (639 lines) - All notification types
```

**After:**
```
orchestration/activities/
├── persistence/
│   ├── workflow_state.py       (200 lines)
│   ├── step_state.py          (200 lines)
│   └── tracking.py            (200 lines)
├── notifications/
│   ├── email.py               (200 lines)
│   ├── slack.py               (150 lines)
│   ├── in_app.py              (150 lines)
│   └── webhook.py             (150 lines)
└── execution/
    ├── agent_executor.py      (200 lines)
    └── step_executor.py       (200 lines)
```

---

## 📝 **DETAILED PROPOSED STRUCTURE**

### **New Directory Layout**

```
flow/
│
├── orchestration/           ✅ NEW (renamed from temporal/)
│   ├── __init__.py
│   │
│   ├── workflows/
│   │   ├── __init__.py
│   │   ├── universal_workflow.py (200 lines, refactored)
│   │   ├── mixins/
│   │   │   ├── state_management.py
│   │   │   ├── signal_handlers.py
│   │   │   ├── query_handlers.py
│   │   │   └── execution_logic.py
│   │   └── helpers/
│   │       ├── step_executor.py
│   │       ├── approval_tracker.py
│   │       └── error_handler.py
│   │
│   ├── activities/
│   │   ├── __init__.py
│   │   ├── persistence/
│   │   │   ├── workflow_state.py
│   │   │   ├── step_state.py
│   │   │   └── tracking.py
│   │   ├── notifications/
│   │   │   ├── email.py
│   │   │   ├── slack.py
│   │   │   ├── in_app.py
│   │   │   └── webhook.py
│   │   ├── execution/
│   │   │   ├── agent_executor.py
│   │   │   └── step_executor.py
│   │   └── approvals/
│   │       ├── decision_handler.py
│   │       └── approval_persistence.py
│   │
│   ├── client.py
│   ├── worker.py
│   └── models.py (Temporal-specific models)
│
├── agents/                  ✅ KEEP (clean structure)
│   ├── __init__.py
│   ├── base_agent.py
│   ├── registry.py
│   │
│   ├── core/               (Built-in agents)
│   │   ├── approval_agent.py
│   │   ├── entity_agent.py
│   │   ├── notification_agent.py
│   │   ├── data_agent.py
│   │   ├── workflow_agent.py
│   │   ├── resolve_approvers.py
│   │   ├── start_agent.py
│   │   └── end_agent.py
│   │
│   └── domain/             (Domain-specific agents)
│       └── finance/
│           ├── cross_utilization.py
│           ├── budget_check.py
│           └── budget_transfer.py
│           # DELETE: gl_posting, roi_calculator, three_way_match (stubs)
│
├── models/                  ✅ NEW (split from core/models.py)
│   ├── __init__.py
│   ├── workflow/
│   │   ├── definition.py
│   │   ├── step.py
│   │   └── step_group.py
│   ├── execution/
│   │   ├── workflow_run.py
│   │   ├── step_run.py
│   │   └── execution_state.py
│   └── shared/
│       ├── enums.py (Status, Type enums)
│       └── base.py
│
├── execution/               ✅ NEW (renamed from core/executor.py)
│   ├── __init__.py
│   ├── executor.py
│   └── validator.py
│
├── builder/                 ✅ KEEP (well organized)
│   ├── transformer/
│   │   ├── react_flow/
│   │   ├── internal/
│   │   └── orchestrator.py
│   └── models/
│       └── react_flow_models.py
│
├── rules/                   ✅ KEEP (well organized)
│   ├── engine.py
│   ├── models.py
│   └── evaluators.py
│
├── events/                  ✅ KEEP (well organized)
│   ├── base.py
│   ├── emitter.py
│   ├── registry.py
│   └── listeners/
│
├── tools/                   ✅ KEEP (well organized)
│   ├── base.py
│   ├── registry.py
│   └── builtin/
│
└── shared/                  ✅ NEW (renamed from utils/)
    ├── __init__.py
    └── helpers.py
```

---

## 📊 **IMPACT ANALYSIS**

### **Before Reorganization**

| Directory | Files | Lines | Issues |
|-----------|-------|-------|--------|
| temporal/ | 15 | 4,365 | 1 god class (1,532), 2 large activities |
| agents/ | 20 | 3,779 | 3 stub agents |
| core/ | 4 | 2,510 | 1 large models file (862) |
| builder/ | 8 | 2,353 | ✅ Well organized |
| rules/ | 4 | 1,891 | ✅ Well organized |
| events/ | 6 | 891 | ✅ Well organized |
| tools/ | 5 | 957 | ✅ Well organized |
| utils/ | 2 | 115 | Small, could rename |
| **TOTAL** | **65** | **18,064** | **4 major issues** |

### **After Reorganization**

| Directory | Files | Lines | Benefits |
|-----------|-------|-------|----------|
| orchestration/ | 25 | 4,365 | ✅ No files > 300 lines |
| agents/ | 17 | 3,704 | ✅ No stub agents (-75 lines) |
| models/ | 10 | 862 | ✅ Clear separation |
| execution/ | 2 | 1,193 | ✅ Focused on execution |
| builder/ | 8 | 2,353 | ✅ No change (already good) |
| rules/ | 4 | 1,891 | ✅ No change (already good) |
| events/ | 6 | 891 | ✅ No change (already good) |
| tools/ | 5 | 957 | ✅ No change (already good) |
| shared/ | 2 | 115 | ✅ Clearer name |
| **TOTAL** | **79** | **17,989** | **0 god classes, clear structure** |

**Net Impact:**
- +14 files (better separation)
- -75 lines (deleted stubs)
- 0 god classes (all files < 400 lines)
- Clear, logical organization

---

## 🔨 **MIGRATION PLAN**

### **Phase 1: Quick Wins (1 hour) - LOW RISK**

**Goal:** Delete stub agents, improve clarity

```bash
# 1. Delete stub agents
git rm flow/agents/domain/finance/gl_posting.py
git rm flow/agents/domain/finance/roi_calculator.py
git rm flow/agents/domain/finance/three_way_match.py

# 2. Update imports in registry
# (remove stub agent registrations)

# 3. Rename utils/ → shared/
git mv flow/utils/ flow/shared/
```

**Impact:** -75 lines, clearer structure
**Risk:** Low (stubs not used)

---

### **Phase 2: Split core/models.py (3 hours) - MEDIUM RISK**

**Goal:** Organize models by concern

```bash
# 1. Create new directory structure
mkdir -p flow/models/{workflow,execution,shared}

# 2. Split models.py into logical files
# - workflow/definition.py (WorkflowDefinition, StepGroup, Step)
# - execution/workflow_run.py (WorkflowRun, StepRun)
# - shared/enums.py (Status enums, Type enums)

# 3. Update __init__.py to re-export all models
# (backward compatibility)

# 4. Update imports across codebase
# (can be automated)
```

**Impact:** Better organization, easier to find models
**Risk:** Medium (many imports to update)

---

### **Phase 3: Rename temporal/ → orchestration/ (2 hours) - MEDIUM RISK**

**Goal:** Clearer naming (Temporal is implementation detail)

```bash
# 1. Rename directory
git mv flow/temporal/ flow/orchestration/

# 2. Update imports across codebase
# flow.temporal.workflows → flow.orchestration.workflows
# flow.temporal.activities → flow.orchestration.activities

# 3. Update documentation
```

**Impact:** Clearer purpose, better naming
**Risk:** Medium (import updates)

---

### **Phase 4: Split universal_workflow.py (8-10 hours) - HIGH RISK**

**Goal:** Break god class into maintainable pieces

**Approach:** Extract mixins

```python
# Before: universal_workflow.py (1,532 lines)
@workflow.defn
class UniversalWorkflow:
    # Everything in one class

# After: Use composition pattern
from .mixins import StateManagementMixin, SignalHandlerMixin, QueryHandlerMixin

@workflow.defn
class UniversalWorkflow(StateManagementMixin, SignalHandlerMixin, QueryHandlerMixin):
    """
    Universal workflow (orchestration only).

    Complexity moved to focused mixins.
    """

    @workflow.run
    async def run(self, input: WorkflowInput) -> WorkflowOutput:
        # High-level orchestration only (~100 lines)
        await self.initialize_state(input)

        for step_group in self.workflow_definition.step_groups:
            await self.execute_step_group(step_group)

        return await self.finalize_workflow()
```

**Files Created:**
```
workflows/mixins/
├── state_management.py  (150 lines) - State init, updates
├── signal_handlers.py   (200 lines) - approve, pause, resume, cancel
├── query_handlers.py    (150 lines) - get_state, get_step_state
└── execution_logic.py   (300 lines) - Step group/step execution
```

**Risk:** High (core workflow functionality)
**Mitigation:**
- Comprehensive testing
- Feature flag for gradual rollout
- Keep old implementation until validated

---

### **Phase 5: Split Large Activities (4-5 hours) - MEDIUM RISK**

**Goal:** Focused, single-purpose activities

**Before:**
```
activities/
├── workflow_persistence.py (765 lines)
└── notifications.py        (639 lines)
```

**After:**
```
activities/
├── persistence/
│   ├── workflow_state.py  (200 lines)
│   ├── step_state.py      (200 lines)
│   └── tracking.py        (200 lines)
└── notifications/
    ├── email.py           (200 lines)
    ├── slack.py           (150 lines)
    ├── in_app.py          (150 lines)
    └── webhook.py         (150 lines)
```

**Benefit:** Each activity has clear, focused purpose
**Risk:** Medium (activity imports to update)

---

## 🎯 **RECOMMENDED EXECUTION ORDER**

### **Incremental Approach (Minimize Risk)**

1. **Phase 1** (Quick Wins) - 1 hour
   - Delete stubs
   - Rename utils/ → shared/
   - **Risk:** Low
   - **Benefit:** Immediate cleanup

2. **Phase 2** (Split models) - 3 hours
   - Better organization
   - Foundation for other phases
   - **Risk:** Medium
   - **Benefit:** Easier to find/use models

3. **Phase 3** (Rename temporal/) - 2 hours
   - Clearer naming
   - Can be done alongside Phase 2
   - **Risk:** Medium
   - **Benefit:** Better conceptual clarity

4. **Phase 5** (Split activities) - 4-5 hours
   - Before splitting workflow (easier to test)
   - **Risk:** Medium
   - **Benefit:** Focused activities

5. **Phase 4** (Split workflow) - 8-10 hours **LAST**
   - Most complex, highest risk
   - Do after everything else is stable
   - **Risk:** High
   - **Benefit:** Maintainable workflow code

**Total Time:** 18-21 hours over 2-3 weeks

---

## ✅ **SUCCESS CRITERIA**

### **Technical**
- ✅ No files > 400 lines
- ✅ No god classes
- ✅ All imports working
- ✅ All Temporal workflows/activities functional
- ✅ All tests passing
- ✅ Clear separation of concerns

### **Architecture**
- ✅ Single Responsibility Principle (each file focused)
- ✅ Clear directory structure (self-documenting)
- ✅ Logical organization (orchestration, agents, models, etc.)
- ✅ No stub/placeholder code
- ✅ Proper separation: orchestration vs execution vs models

### **Developer Experience**
- ✅ Easy to find files (clear directory names)
- ✅ Easy to understand workflow (no 1,500 line files)
- ✅ Easy to add new agents (clear agent structure)
- ✅ Easy to add new activities (focused activities)
- ✅ Self-documenting code structure

---

## 📚 **ARCHITECTURE PRINCIPLES**

### **Universal Workflow Pattern**

**Core Concept:** Workflows orchestrate, agents execute

```
┌─────────────────────────────────────────────────┐
│         ORCHESTRATION LAYER (Temporal)          │
│  - Universal workflow (orchestration only)      │
│  - State management                             │
│  - Signal/query handling                        │
│  - Activities (Temporal execution units)        │
└────────────────┬────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────┐
│           AGENT LAYER (Business Logic)          │
│  - Core agents (approval, entity, etc.)         │
│  - Domain agents (finance, HR, etc.)            │
│  - Custom agents (workspace-specific)           │
└────────────────┬────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────┐
│          SERVICES LAYER (Data Access)           │
│  - Proposal service                             │
│  - Budget service                               │
│  - User service                                 │
└─────────────────────────────────────────────────┘
```

**Benefits:**
- ✅ No per-entity workflows (one universal workflow)
- ✅ Business logic in agents (reusable, testable)
- ✅ Clear separation of concerns
- ✅ Easy to extend (add new agents, no new workflows)

### **Agent Registry Pattern**

**Resolution Order:**
1. Custom agents (workspace-specific)
2. Domain agents (finance, HR, etc.)
3. Core agents (built-in)
4. Fallback error

**Example:**
```python
# Workflow calls agent
await workflow.execute_activity(
    execute_agent,
    args=["budget_check", inputs]
)

# Registry resolves:
# 1. Check workspace custom agents
# 2. Check finance domain agents → BudgetCheckAgent
# 3. Execute agent logic
```

---

## 🔗 **RELATED DOCUMENTS**

- [WORKFLOW_ARCHITECTURE_ANALYSIS.md](WORKFLOW_ARCHITECTURE_ANALYSIS.md)
- [WORKFLOW_DIRECTORY_REORGANIZATION_PLAN.md](WORKFLOW_DIRECTORY_REORGANIZATION_PLAN.md)
- [WORKFLOW_FACADE_IMPACT_ANALYSIS.md](WORKFLOW_FACADE_IMPACT_ANALYSIS.md)

---

## 📝 **NOTES**

### **Why Keep Builder Separate?**

The builder/ directory is well-organized and serves a specific purpose:
- Transforms React Flow JSON → internal workflow models
- Has clear transformer pattern
- Well-separated concerns
- No issues identified

**Recommendation:** Keep as-is

### **Why Keep Rules Separate?**

The rules/ engine:
- Evaluates conditional step execution
- Has its own models and evaluators
- Could be used outside workflows
- Well-organized

**Recommendation:** Keep as-is, improve documentation

### **Future Considerations**

After this reorganization:
1. Add comprehensive Temporal workflow tests
2. Document agent development guide
3. Create agent template/generator
4. Add workflow visualization tools
5. Improve error handling and retries
6. Add distributed tracing

---

**END OF DOCUMENT**
