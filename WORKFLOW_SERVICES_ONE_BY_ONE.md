# Workflow Services - One by One Review

**Total: 15 services, 8,987 lines**

---

## 📦 ROOT LEVEL

### 1. approver_resolution_service.py (216 lines)

**What it does:**
- Resolves business roles → actual users
- Scope-aware: department/workspace/account
- Example: "GM" + "Marketing Dept" → [John Doe]

**Used by:**
- ✅ capex_workflow_resolution_service.py
- ✅ cross_util_activities.py
- ✅ resolve_approvers.py agent

**Verdict:** ✅ **KEEP** - Essential for approval routing

---

## 📁 MANAGEMENT (4 services, 2,267 lines)

### 2. definition_service.py (535 lines)

**What it does:**
- CRUD operations for WorkflowDefinition entities
- create_definition(), update_definition(), delete_definition()
- list_definitions(), get_definition_by_id()

**Used by:**
- ✅ definition router (main CRUD endpoints)

**Verdict:** ✅ **KEEP** - Core workflow management

---

### 3. authoring_service.py (569 lines)

**What it does:**
- ? Need to check

**Used by:**
- ? Need to check

**Verdict:** ❓ **INVESTIGATE**

---

### 4. workflow_builder_service.py (660 lines)

**What it does:**
- Transforms React Flow JSON → WorkflowDefinition
- Validates workflow structure
- Used by builder router

**Used by:**
- ✅ builder router

**Verdict:** ⚠️ **REVIEW** - May overlap with react_flow_workflow_service

---

### 5. react_flow_workflow_service.py (503 lines)

**What it does:**
- Full CRUD for React Flow workflows
- create_visual_workflow(), update_visual_workflow()
- Transform React Flow → WorkflowDefinition

**Used by:**
- ✅ workflows router (8 usages)

**Verdict:** ⚠️ **REVIEW** - May overlap with workflow_builder_service

---

## 📁 EXECUTION (5 services, 4,221 lines)

### 6. execution_service.py (1,726 lines) ⚠️ VERY LARGE

**What it does:**
- Run workflows
- Batch operations (get_workflow_runs_batch, process_workflow_data_batch)
- Workflow state management

**Used by:**
- ✅ proposal_service (enrichment)
- ✅ Many other services

**Verdict:** ✅ **KEEP** (but maybe split into smaller services?)

---

### 7. submission_service.py (879 lines)

**What it does:**
- Submit workflows for execution
- Start Temporal workflows
- Create workflow runs

**Used by:**
- ✅ proposal_service (submit proposals)
- ✅ Various workflow operations

**Verdict:** ✅ **KEEP** - Core workflow functionality

---

### 8. query_service.py (645 lines)

**What it does:**
- Query workflow runs
- Get workflow status
- Filter and search workflows

**Used by:**
- ? Need to check

**Verdict:** ❓ **INVESTIGATE** - May overlap with search services

---

### 9. workflow_approval_service.py (420 lines)

**What it does:**
- THIN service - sends signals to Temporal
- approve_step() → sends approval signal
- NO business logic (Temporal is source of truth)

**Used by:**
- ✅ workflows router

**Verdict:** ✅ **KEEP** - Temporal integration layer

---

### 10. workflow_executor.py (551 lines)

**What it does:**
- Execute individual workflow steps
- Step-by-step execution logic

**Used by:**
- ? Need to check

**Verdict:** ❓ **INVESTIGATE**

---

## 📁 SEARCH (2 services, 472 lines)

### 11. workflow_search_service.py (256 lines)

**What it does:**
- Search WorkflowRun entities
- Inherits BaseSearchService

**Used by:**
- ? Need to check

**Verdict:** ❓ **INVESTIGATE** - Can we consolidate to execution_service.list_workflows()?

---

### 12. workflow_definition_search_service.py (216 lines)

**What it does:**
- Search WorkflowDefinition entities
- Inherits BaseSearchService

**Used by:**
- ? Need to check

**Verdict:** ❓ **INVESTIGATE** - Can we consolidate to definition_service.list_definitions()?

---

## 📁 OTHER (3 services, 1,807 lines)

### 13. initialization_service.py (610 lines)

**What it does:**
- Initialize default workflows for new accounts
- Create approval workflows
- Setup workflow templates

**Used by:**
- ✅ Scripts (seed_workflows.py)

**Verdict:** ✅ **KEEP** - Used for setup

---

### 14. entity_validation_service.py (515 lines)

**What it does:**
- Validate workflow entities
- Check entity types and permissions

**Used by:**
- ? Need to check

**Verdict:** ❓ **INVESTIGATE**

---

### 15. universal_workflow_service.py (682 lines)

**What it does:**
- Universal workflow utilities
- Common workflow operations

**Used by:**
- ✅ workflow_executor

**Verdict:** ❓ **INVESTIGATE** - What makes it "universal"?

---

## 🎯 Priority Investigation

**HIGH PRIORITY:**
1. ⚠️ **React Flow Duplication** - workflow_builder_service vs react_flow_workflow_service
2. ⚠️ **Search Consolidation** - Can we eliminate search services like we did for proposals?

**MEDIUM PRIORITY:**
3. ❓ **query_service** - Does it overlap with search services?
4. ❓ **authoring_service** - What does it do?

**LOW PRIORITY:**
5. ❓ **universal_workflow_service** - Is it needed?
6. ❓ **entity_validation_service** - Is it used?

---

## 📋 Next Steps

**Which would you like to review first?**
1. React Flow duplication (builder vs react_flow)?
2. Search services (can we consolidate)?
3. authoring/query/universal services usage?

