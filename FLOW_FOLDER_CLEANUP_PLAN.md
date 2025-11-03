# Flow Folder - Cleanup Plan

## 📊 Current Status
**Total Files:** 62 Python files
**Folders:** 8 subfolders

---

## ✅ **KEEP: Active & Critical** (37 files)

### 1. flow/temporal/ (16 files) ✅ KEEP
**Reason:** Actively used by workflow services
- ✅ Used by WorkflowApprovalService
- ✅ Used by WorkflowOrchestrationService
- ✅ Contains Temporal workflow orchestration
- ✅ Activities delegate to services (clean architecture)

**Files:**
- activities/ (9 files) - Temporal activities
- workflows/universal_workflow.py - Main workflow
- client.py, models.py, worker.py

**Status:** ✅ KEEP ALL

---

### 2. flow/agents/ (16 files) ✅ KEEP
**Reason:** Core AI agent framework
- ✅ AI-driven workflow execution
- ✅ Agent registry for LangChain integration
- ✅ Domain-specific agents (finance, budget, cross-util)

**Files:**
- core/ (8 agents) - Core workflow agents
- domain/finance/ (3 agents) - Finance-specific agents
- base_agent.py, registry.py

**Status:** ✅ KEEP ALL

---

### 3. flow/builder/ (9 files) ✅ KEEP
**Reason:** Visual workflow builder (React Flow)
- ✅ Used by ReactFlowWorkflowService
- ✅ Transforms React Flow JSON to internal workflow
- ✅ Critical for visual workflow editor

**Files:**
- transformer/ - React Flow to internal transformation
- models/react_flow_models.py - React Flow models

**Status:** ✅ KEEP ALL

---

### 4. flow/core/ (4 files) ✅ KEEP
**Reason:** Heavily used by workflow services
- ✅ flow.core.models used by 5+ services
- ✅ flow.core.validator used for validation
- ✅ flow.core.executor, flow.core.registry

**Files:**
- executor.py, models.py, registry.py, validator.py

**Status:** ✅ KEEP ALL

---

### 5. flow/utils/ (2 files) ✅ KEEP
**Reason:** React Flow transformation utilities
- ✅ Used by builder/transformer

**Files:**
- react_flow_transformer.py

**Status:** ✅ KEEP ALL

---

## ⚠️ **REVIEW: Possibly Unused** (20 files)

### 6. flow/events/ (6 files) ⚠️ REVIEW
**Usage:** 
- ❌ NOT registered in main.py
- ⚠️ Only used by: api_gateway/routers/core/events.py (unregistered router)
- Self-referential imports only

**Files:**
- base.py, emitter.py, registry.py
- listeners/example_events.py (example = dead code)

**Recommendation:** ⏳ DELETE if events router is not needed

---

### 7. flow/rules/ (4 files) ⚠️ REVIEW  
**Usage:**
- Only used internally by flow/core/executor.py
- Check if executor actually uses rules engine

**Files:**
- engine.py, evaluators.py, models.py

**Recommendation:** ⏳ Check if rules engine is active

---

### 8. flow/tools/ (5 files) ⚠️ REVIEW
**Usage:**
- High import count (560) but need to verify
- Might be llm/langchain tool integration

**Files:**
- base.py, registry.py
- builtin/notification_tools.py

**Recommendation:** ⏳ Check actual usage in LLM/agents

---

## 🎯 **Detailed Investigation Needed**

### Question 1: Are events used?
```bash
# Check if events router is registered
grep "events" api_gateway/main.py
# Result: NOT FOUND

# Check router usage
ls api_gateway/routers/core/events.py
# Result: EXISTS but not registered
```

**Action:** Delete flow/events/ + api_gateway/routers/core/events.py if not needed

---

### Question 2: Is rules engine used?
```python
# Check flow/core/executor.py
# Does it actually use rules.engine?
```

**Action:** Check executor.py implementation

---

### Question 3: Are tools used by agents?
```python
# Check if agents/LLM use tool registry
# Or if this is dead code from old implementation
```

**Action:** Check agent implementations

---

## 📋 **Cleanup Strategy**

### Phase 1: Quick Delete (If confirmed unused)
**Candidates:**
1. flow/events/ (6 files) - if events router not needed
2. api_gateway/routers/core/events.py - if not registered
3. flow/events/listeners/example_events.py - example code

**Estimated Savings:** ~500 lines

---

### Phase 2: Investigate & Delete
**Candidates:**
1. flow/rules/ (4 files) - if rules engine not active
2. flow/tools/ (5 files) - if not used by agents/LLM

**Estimated Savings:** ~800 lines

---

### Phase 3: Consolidation (Advanced)
**Possible:**
1. Merge flow/utils/react_flow_transformer.py into flow/builder/transformer/
2. Review if flow/core/executor.py duplicates orchestration_service.py

**Estimated Savings:** ~200 lines

---

## 🎯 **Recommended Next Steps**

1. **Check events router:** Is it registered? If not, delete flow/events/
2. **Check rules engine:** Is it called in executor.py? If not, delete flow/rules/
3. **Check tools:** Are they used by agents or LLM? If not, delete flow/tools/
4. **Keep the rest:** flow/temporal, flow/agents, flow/builder, flow/core are all active

**Total Potential Cleanup:** ~1,500 lines if unused modules deleted

Let me investigate each one...
