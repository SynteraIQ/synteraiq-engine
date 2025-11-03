# Flow Folder Analysis

## 📊 Current Structure
**Total Files:** 62 Python files
**Total Lines:** ~8,000 (estimated)

---

## 📁 Folder Breakdown

### 1. **flow/temporal/** (16 files) - Temporal Workflow Engine
```
temporal/
├── activities/ (9 files)
│   ├── approval_persistence.py
│   ├── capex_activities.py
│   ├── cross_util_activities.py
│   ├── decision_handler.py
│   ├── entity_updates.py
│   ├── execution.py
│   ├── notifications.py
│   ├── workflow_persistence.py
│   └── workflow_tracking.py
├── workflows/
│   └── universal_workflow.py
├── client.py
├── models.py
└── worker.py
```
**Purpose:** Temporal workflow orchestration
**Status:** ⚠️ Needs review - possible duplication with core_platform/services/workflow

---

### 2. **flow/agents/** (16 files) - AI Agents
```
agents/
├── core/ (8 agents)
│   ├── approval_agent.py
│   ├── data_agent.py
│   ├── end_agent.py
│   ├── entity_agent.py
│   ├── notification_agent.py
│   ├── resolve_approvers.py
│   ├── start_agent.py
│   └── workflow_agent.py
├── domain/finance/ (3 agents)
│   ├── budget_check.py
│   ├── budget_transfer.py
│   └── cross_utilization.py
├── base_agent.py
└── registry.py
```
**Purpose:** AI agent execution framework
**Status:** ✅ Core to platform - keep

---

### 3. **flow/builder/** (9 files) - Visual Workflow Builder
```
builder/
├── models/
│   └── react_flow_models.py
└── transformer/
    ├── orchestrator.py
    ├── internal/
    │   ├── builder.py
    │   └── validator.py
    └── react_flow/
        └── parser.py
```
**Purpose:** ReactFlow visual workflow builder
**Status:** ⚠️ Possible duplication with services/workflow/management/react_flow_workflow_service.py

---

### 4. **flow/events/** (6 files) - Event System
```
events/
├── base.py
├── emitter.py
├── registry.py
└── listeners/
    └── example_events.py
```
**Purpose:** Event-driven workflows
**Status:** ⚠️ Check if used - might be dead code

---

### 5. **flow/tools/** (5 files) - Workflow Tools
```
tools/
├── base.py
├── registry.py
└── builtin/
    └── notification_tools.py
```
**Purpose:** Tools for workflow steps
**Status:** ⚠️ Check if used

---

### 6. **flow/core/** (4 files) - Core Flow Logic
```
core/
├── executor.py
├── models.py
├── registry.py
└── validator.py
```
**Purpose:** Core workflow execution
**Status:** ⚠️ Possible duplication with services/workflow

---

### 7. **flow/rules/** (4 files) - Rules Engine
```
rules/
├── engine.py
├── evaluators.py
└── models.py
```
**Purpose:** Business rules evaluation
**Status:** ⚠️ Check if used

---

### 8. **flow/utils/** (2 files) - Utilities
```
utils/
└── react_flow_transformer.py
```
**Purpose:** Utilities
**Status:** ⚠️ Check duplication with builder/transformer

---

## 🔍 **Duplication Analysis**

### Potential Issue #1: Workflow Execution
```
❓ flow/core/executor.py
vs
✅ core_platform/services/workflow/execution/orchestration_service.py

Question: Which is being used? Are they duplicates?
```

### Potential Issue #2: ReactFlow Transformation
```
❓ flow/builder/transformer/
❓ flow/utils/react_flow_transformer.py
vs
✅ core_platform/services/workflow/management/react_flow_workflow_service.py

Question: Is transformation logic scattered across multiple places?
```

### Potential Issue #3: Workflow Models
```
❓ flow/core/models.py
❓ flow/temporal/models.py
vs  
✅ core_platform/entities/workflow/

Question: Are there competing model definitions?
```

### Potential Issue #4: Activities vs Services
```
❓ flow/temporal/activities/capex_activities.py
❓ flow/temporal/activities/cross_util_activities.py
vs
✅ core_platform/services/finance/capex/

Question: Is there duplicate business logic?
```

---

## 🎯 **Analysis Questions**

1. **What is actively used?**
   - Which files are imported and called?
   - Which are dead code?

2. **What is duplicated?**
   - Is workflow execution split between flow/ and services/?
   - Are transformers duplicated?

3. **What is the intended architecture?**
   - flow/ = Temporal-specific orchestration?
   - core_platform/services/ = Business logic?
   - Clear separation or overlap?

4. **What can be deleted?**
   - Dead code (events, rules, tools if unused)
   - Duplicate transformers
   - Example files

---

Let me scan for usage and duplication...
