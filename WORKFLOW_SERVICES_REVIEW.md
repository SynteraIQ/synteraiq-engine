
# Workflow Services Review
═══════════════════════════════════════════════════════════════

## Summary

| Service | Used? | Purpose | Keep/Remove |
|---------|-------|---------|-------------|
| approver_resolution_service.py | ✅ Yes | Resolve business roles → users | ✅ KEEP |
| **management/** |
| definition_service.py | ✅ Yes | CRUD for workflow definitions | ✅ KEEP |
| workflow_builder_service.py | ✅ Yes | React Flow → Workflow (via builder router) | ✅ KEEP |
| react_flow_workflow_service.py | ✅ Yes | React Flow → Workflow (via workflows router) | ⚠️ DUPLICATE? |
| authoring_service.py | ? | ? | ? |
| **execution/** |
| execution_service.py | ✅ Yes | Run workflows | ✅ KEEP |
| submission_service.py | ✅ Yes | Submit workflows | ✅ KEEP |
| query_service.py | ✅ Yes | Query workflow runs | ✅ KEEP |
| workflow_approval_service.py | ✅ Yes | Temporal signal handler | ✅ KEEP |
| workflow_executor.py | ✅ Yes | Execute workflow steps | ✅ KEEP |
| **search/** |
| workflow_search_service.py | ✅ Yes | Search workflow runs | ✅ KEEP |
| workflow_definition_search_service.py | ✅ Yes | Search definitions | ✅ KEEP |
| **other** |
| initialization_service.py | ? | Setup workflows | ? |
| entity_validation_service.py | ? | Validate entities | ? |
| universal_workflow_service.py | ? | Universal utilities | ? |

---

## 🔍 Detailed Analysis

### 1. React Flow Services - POTENTIAL DUPLICATE

**react_flow_workflow_service.py** (management/)
- Used by: `workflows.py` router
- Methods:
  - create_visual_workflow()
  - update_visual_workflow()
  - validate_visual_workflow()

**workflow_builder_service.py** (management/)
- Used by: `builder.py` router
- Methods:
  - parse_react_flow()
  - build_workflow_definition()
  - validate_workflow()

**Analysis:**
```
Both transform React Flow JSON → Workflow Definition!

Difference:
• react_flow_workflow_service.py - Full CRUD operations
• workflow_builder_service.py - Just transformation/parsing

Question: Can we consolidate?
```

**Recommendation:**
🤔 Need to investigate if workflow_builder_service.py is just a subset

---

### 2. Search Services - KEEP

**workflow_search_service.py**
- Searches workflow RUNS (different from CapEx approvals)
- Generic workflow search (not CapEx-specific)
- ✅ KEEP - different from what we consolidated

**workflow_definition_search_service.py**
- Searches workflow DEFINITIONS
- Different entity than runs
- ✅ KEEP

---

### 3. Unknown Usage Services

**authoring_service.py** - ?
**initialization_service.py** - ?
**entity_validation_service.py** - ?
**universal_workflow_service.py** - ?

Need to check if these are used.

---

## 🎯 Next Steps

1. ✅ Check if react_flow_workflow_service + workflow_builder_service are duplicates
2. ✅ Check if authoring/initialization/validation/universal services are used
3. ✅ Consolidate or delete unused services

