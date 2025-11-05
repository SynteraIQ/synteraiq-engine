# Workflow Data Architecture: Design Review

**Date:** 2025-11-04
**Context:** Reviewing `workflow_run` and `step_run` data structures for duplication, clarity, and performance

---

## Current Problems

### 🔴 **Problem 1: Three-Way Data Duplication**

```
WorkflowDefinition.definition (JSON)
    ↓ COPIED TO
WorkflowRun.context (JSON)
    ↓ COPIED TO
StepRun.context.step_config (JSON)
```

**Example:**
```json
// workflow_definitions.definition
{
  "steps": [
    {
      "id": "trigger_submit",
      "name": "Proposal Submitted",
      "type": "trigger",
      "assigned_to_type": "user",
      "auto_complete": true,
      // ... 30 more fields
    }
  ]
}

// workflow_runs.context
{
  "proposal_id": "...",
  "proposal_no": "...",
  "proposal_name": "...",
  "amount": 6.0,
  "category": "unbudgeted",
  "priority": "medium",
  "submitter_id": "...",
  "submission_notes": "..."
}

// step_runs.context
{
  "step_config": {           // ❌ FULL STEP CONFIG DUPLICATED!
    "id": "trigger_submit",
    "name": "Proposal Submitted",
    "type": "trigger",
    // ... 30 more fields (same as definition!)
  },
  "proposal_id": "...",      // ❌ Already in workflow_run.context!
  "amount": 6.0,             // ❌ Already in workflow_run.context!
  "original_type": "trigger",// ❌ Already in step_runs.step_type column!
  "assigned_to": ["..."],    // ❌ Already in step_config!
  "assigned_on": "...",
  "role": "unknown"
}
```

**Storage Cost:**
- WorkflowDefinition: ~5KB (once per matrix)
- WorkflowRun.context: ~1KB (per run)
- StepRun.context × 10 steps: ~50KB (per run)

**Total per workflow run:** ~51KB (should be ~2KB!)

---

### 🔴 **Problem 2: Inconsistent State**

**WorkflowRun:**
```json
{
  "status": "running",         // Says running
  "started_at": "2025-11-04...",
  "completed_at": null,        // ✅ Consistent
  "current_step": null,        // ❌ But no current step?
  "progress_percentage": 0     // ❌ 0% but running?
}
```

**StepRun (trigger):**
```json
{
  "status": "completed",       // Says completed
  "started_at": null,          // ❌ But never started?
  "completed_at": null,        // ❌ Never completed?
  "actor_id": null            // ❌ Who completed it?
}
```

---

### 🔴 **Problem 3: Missing vs. NULL Confusion**

**WorkflowRun:**
```python
{
  "entity_snapshot": {},       // Empty dict = no snapshot?
  "context": {...},            // Has data
  "sla_deadline": null,        // NULL = no SLA?
  "error_message": null        // NULL = no error? or not checked yet?
}
```

**What does it mean?**
- `entity_snapshot = {}` → Snapshot not taken? Or entity has no data?
- `sla_deadline = null` → No SLA configured? Or not calculated yet?
- `error_message = null` → No error? Or haven't checked yet?

---

### 🔴 **Problem 4: Unclear Relationships**

```
Proposal (entity)
    ↓
WorkflowRun (execution)
    ↓
WorkflowDefinition (template)
    ↓
StepRuns (steps)
```

**But also:**
```
WorkflowRun.context → Contains proposal data
WorkflowRun.entity_snapshot → Contains proposal snapshot
StepRun.context → Contains proposal data AGAIN
StepRun.context.step_config → Contains step definition
```

**Questions:**
1. Why store proposal data in `context` when we have `entity_id`?
2. Why `entity_snapshot` separate from `context`?
3. Why store step config in every step run?

---

## Proposed Architecture

### **Principle:** Normalize by Lifecycle & Mutability

```
┌─────────────────────────────────────────────────────────────┐
│ IMMUTABLE (Definition Layer)                                 │
│ Created once, versioned, never modified                      │
├─────────────────────────────────────────────────────────────┤
│ WorkflowDefinition                                           │
│   - Template/blueprint                                       │
│   - Step definitions                                         │
│   - Approval rules                                           │
│   - SLA configuration                                        │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│ SNAPSHOT (Execution Start)                                   │
│ Captured once at workflow start, immutable                   │
├─────────────────────────────────────────────────────────────┤
│ WorkflowRun.entity_snapshot                                  │
│   - Proposal state at submission                             │
│   - For audit/historical reference                           │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│ MUTABLE (Execution State)                                    │
│ Changes during workflow execution                            │
├─────────────────────────────────────────────────────────────┤
│ WorkflowRun (execution tracking)                             │
│   - status, current_step, progress                           │
│   - started_at, completed_at                                 │
│   - sla_status, error_message                                │
│                                                              │
│ StepRun (step execution tracking)                            │
│   - status, actor_id                                         │
│   - started_at, completed_at                                 │
│   - decision, comments (for approvals)                       │
└─────────────────────────────────────────────────────────────┘
```

---

## Data Storage Strategy

### **1. WorkflowDefinition (Template) - Store ONCE**

```python
# workflow_definitions table
{
  "id": "uuid...",
  "name": "WF_UNBUDGETED_...",
  "workflow_type": "capex_approval",
  "is_active": true,

  # Complete workflow configuration (5KB)
  "definition": {
    "workflow_type": "capex_approval",
    "entity_type": "capex_proposal",
    "matched_matrix_id": "...",
    "approval_levels": [...],

    # All steps defined here (once!)
    "step_groups": [
      {
        "id": "approval_sequence",
        "execution_type": "sequential",
        "steps": [
          {
            "id": "trigger_submit",
            "name": "Proposal Submitted",
            "type": "trigger",
            "assigned_to_type": "user",
            "auto_complete": true,
            "icon": "🚀",
            "color": "green"
            // ... all configuration
          },
          {
            "id": "approval_level_1",
            "name": "Level 1: HOD",
            "type": "approval",
            "assigned_to_type": "business_role",
            "assigned_to_business_role": "HOD",
            "level": 1,
            "sla_hours": 72
            // ... all configuration
          }
        ]
      }
    ]
  }
}
```

**Storage:** One row per unique workflow type (maybe 10-20 total)
**Size:** ~5KB per definition
**Query:** `JOIN workflow_definitions` when need config

---

### **2. WorkflowRun (Execution) - Store MINIMAL**

```python
# workflow_runs table
{
  "id": "uuid...",
  "workflow_definition_id": "uuid...",  # ✅ Reference to definition

  # Entity reference (NOT full data!)
  "entity_type": "capex_proposal",
  "entity_id": "uuid...",

  # Execution state (changes during run)
  "status": "running",
  "current_step": "approval_level_1",   # ✅ Current position
  "progress_percentage": 25,            # ✅ Calculated
  "run_number": "WF-a8b6d302-20251104",

  # Timing
  "started_at": "2025-11-04 22:01:30",
  "completed_at": null,
  "sla_deadline": "2025-11-07 22:01:30",  # ✅ Calculated once
  "sla_status": "on_track",                # ✅ Updated periodically

  # User tracking
  "started_by": "user_uuid...",
  "completed_by": null,
  "cancelled_by": null,

  # Entity snapshot (immutable, for audit)
  "entity_snapshot": {
    "proposal_no": "S_&_V-2025-001",
    "name": "Unbudgeted - Test2",
    "amount": 600000,                    # ✅ Absolute rupees!
    "display_unit": "Lacs",
    "category": "unbudgeted",
    "priority": "medium",
    "department_id": "...",
    "submitted_at": "2025-11-04 22:01:30",
    "submitted_by": "user_uuid...",
    // Snapshot of proposal at submission time
  },

  # Runtime context (minimal!)
  "context": {
    "submission_notes": "Please approve ASAP",  // User input
    "budget_check_result": {...},               // Runtime calculation
    "cross_util_request_id": "...",             // Related entity
    // ONLY runtime data, NOT config!
  },

  # Error handling
  "error_message": null
}
```

**Storage:** One row per workflow execution
**Size:** ~2KB per run (not 50KB!)
**What's removed:** Step configurations (get from definition), duplicate entity data

---

### **3. StepRun (Step Execution) - Store MINIMAL**

```python
# step_runs table
{
  "id": "uuid...",
  "workflow_run_id": "uuid...",

  # Step reference (NOT full config!)
  "step_id": "trigger_submit",           # ✅ Reference to definition
  "step_type": "trigger",                # ✅ Denormalized for queries
  "sequence": 0,

  # Execution state
  "status": "completed",
  "actor_id": "user_uuid...",            # ✅ WHO performed the action
  "started_at": "2025-11-04 22:01:30",   # ✅ WHEN started
  "completed_at": "2025-11-04 22:01:31", # ✅ WHEN completed

  # Context (ONLY runtime data!)
  "context": {
    // For approval steps:
    "decision": "approve",               // ✅ User choice
    "comments": "Looks good",            // ✅ User input
    "delegation_from": "...",            // ✅ Runtime event

    // For trigger steps:
    "trigger_type": "manual",            // ✅ How triggered

    // For conditional steps:
    "condition_result": true,            // ✅ Evaluation result
    "branches_taken": ["branch_a"],      // ✅ Which path

    // Common:
    "resolved_assignees": [...],         // ✅ Computed at runtime
    "sla_missed": false,                 // ✅ Runtime check
    "reminders_sent": 2                  // ✅ System actions
  },

  # Result (step output)
  "result": {
    "approved": true,
    "approval_level": 1,
    "next_step": "approval_level_2"
  }
}
```

**Storage:** 5-20 rows per workflow run
**Size:** ~500 bytes per step (not 5KB!)
**What's removed:** Step config (get from definition), duplicate entity data, duplicate workflow data

---

## What Belongs Where?

### ✅ **WorkflowDefinition.definition** (Immutable Template)

**Config/Rules:**
- ✅ Step definitions (name, type, icon, color)
- ✅ Assignment rules (who can approve)
- ✅ SLA configuration (hours per step)
- ✅ Conditional logic (branching rules)
- ✅ Approval matrix reference
- ✅ UI display configuration

**NOT:**
- ❌ Actual assignee IDs (resolved at runtime)
- ❌ Entity data (changes per run)
- ❌ Runtime state (status, progress)

---

### ✅ **WorkflowRun.entity_snapshot** (Immutable Snapshot)

**Entity state at submission:**
- ✅ Proposal number, name
- ✅ Amount (absolute rupees!)
- ✅ Category, priority
- ✅ Department, submitter
- ✅ Timestamps

**Purpose:** Audit trail - "What was the proposal when workflow started?"

**NOT:**
- ❌ Current entity state (query entity directly)
- ❌ Config data (in definition)
- ❌ Execution state (in workflow_run columns)

---

### ✅ **WorkflowRun.context** (Runtime Context)

**User input:**
- ✅ Submission notes
- ✅ Attachments list
- ✅ Form data

**Runtime calculations:**
- ✅ Budget check result
- ✅ Cross-util request ID
- ✅ Dynamic approver resolution results

**System actions:**
- ✅ Notifications sent
- ✅ Reminders triggered

**NOT:**
- ❌ Entity data (in snapshot)
- ❌ Config (in definition)
- ❌ Step details (in step_runs)

---

### ✅ **StepRun.context** (Step Runtime Data)

**User actions:**
- ✅ Approval decision
- ✅ Comments
- ✅ Delegation events

**Step-specific runtime:**
- ✅ Resolved assignees (computed)
- ✅ Condition evaluation result
- ✅ Branch taken
- ✅ SLA status

**NOT:**
- ❌ Step config (in definition)
- ❌ Entity data (in workflow snapshot)
- ❌ Workflow data (in workflow_run)

---

## API Response Strategy

### **Option A: Current (Everything Inline)**

```typescript
GET /workflows/{run_id}

{
  "id": "...",
  "status": "running",
  "workflow_definition": {         // ❌ 5KB inline
    "definition": {...}
  },
  "entity_snapshot": {...},        // ❌ 2KB inline
  "context": {...},
  "steps": [
    {
      "id": "...",
      "step_config": {...},        // ❌ 1KB per step
      "context": {...},
      "status": "completed"
    }
  ]
}
```

**Response size:** ~60KB
**Pros:** Single API call
**Cons:** Huge payload, slow parsing, stale config if definition changes

---

### **Option B: Lean References**

```typescript
GET /workflows/{run_id}

{
  "id": "...",
  "status": "running",
  "workflow_definition_id": "...",  // ✅ Reference
  "entity_type": "capex_proposal",
  "entity_id": "...",               // ✅ Reference
  "current_step": "approval_level_1",
  "progress": 25,
  "steps": [
    {
      "id": "...",
      "step_id": "trigger_submit",  // ✅ Reference
      "status": "completed",
      "actor_id": "...",
      "started_at": "...",
      "completed_at": "..."
    }
  ]
}

// Separate calls for full data (cached!)
GET /workflows/definitions/{def_id}        // 5KB, cached
GET /proposals/{proposal_id}               // Latest state
GET /workflows/{run_id}/steps/{step_id}   // Full step details if needed
```

**Response size:** ~2KB
**Pros:** Fast, fresh data, cacheable
**Cons:** Multiple API calls (but cached)

---

### **Option C: Hybrid (Recommended)**

```typescript
GET /workflows/{run_id}?expand=definition,entity

{
  "id": "...",
  "status": "running",
  "current_step": "approval_level_1",
  "progress": 25,

  // Essential workflow metadata (inline)
  "workflow_definition": {
    "id": "...",
    "name": "WF_UNBUDGETED_...",
    "workflow_type": "capex_approval"
    // Full definition available at /definitions/{id}
  },

  // Essential entity data (inline)
  "entity": {
    "type": "capex_proposal",
    "id": "...",
    "proposal_no": "S_&_V-2025-001",
    "name": "...",
    "amount_display": "₹6.00 L"
    // Full proposal at /proposals/{id}
  },

  // Steps with essential fields only
  "steps": [
    {
      "id": "...",
      "step_id": "trigger_submit",
      "name": "Proposal Submitted",  // ✅ Display name
      "type": "trigger",             // ✅ For UI logic
      "icon": "🚀",                  // ✅ For display
      "status": "completed",
      "actor_name": "Roja Rani",     // ✅ Joined from users
      "started_at": "...",
      "completed_at": "..."
      // Full step config at /steps/{id}
    }
  ]
}
```

**Response size:** ~10KB
**Pros:** Reasonable size, essential data inline, full details on demand
**Cons:** Requires query parameter parsing

---

## Migration Strategy

### **Phase 1: Fix Immediate Issues** (This Week)

1. **StepRun:**
   - Set `actor_id = submitted_by` for trigger steps
   - Set `started_at` and `completed_at` for auto-complete steps
   - Fix initiator name fetch

2. **WorkflowRun:**
   - Set `current_step` when step starts
   - Update `progress_percentage` based on completed steps
   - Calculate `sla_deadline` on creation

3. **Context Cleanup:**
   - Remove `step_config` from `StepRun.context`
   - Remove duplicate entity data from `StepRun.context`
   - Keep only runtime data in contexts

---

### **Phase 2: Proper Snapshot** (Next Sprint)

1. **entity_snapshot:**
   - Actually populate it (currently empty `{}`)
   - Store immutable proposal state at submission
   - Use for audit/historical queries

2. **context separation:**
   - `WorkflowRun.context` = workflow-level runtime data
   - `StepRun.context` = step-level runtime data
   - No duplication between them

---

### **Phase 3: API Optimization** (Later)

1. Implement hybrid API response
2. Add caching for workflow definitions
3. Support `?expand=` query parameter
4. Optimize JOIN queries

---

## Recommended Immediate Changes

### **1. StepRun.context - Remove Duplication**

```python
# ❌ Current (50 fields!)
context = {
    'step_config': {...},      # Full config - 30 fields
    'proposal_id': "...",      # Already in workflow_run
    'amount': 6.0,             # Already in workflow_run.entity_snapshot
    'original_type': "trigger",# Already in step_runs.step_type column
    'assigned_to': [...],      # Already in step_config
    'assigned_on': "...",
    'role': "unknown"
}

# ✅ Proposed (5 fields)
context = {
    'resolved_assignees': [...],   # Computed at runtime
    'decision': "approve",          # For approval steps
    'comments': "...",              # For approval steps
    'sla_missed': false,            # Runtime check
    'reminders_sent': 2             # System actions
}
```

---

### **2. WorkflowRun - Populate entity_snapshot**

```python
# ❌ Current
entity_snapshot = {}  # Empty!

# ✅ Proposed
entity_snapshot = {
    "proposal_no": proposal.proposal_no,
    "name": proposal.name,
    "amount": float(proposal.amount),  # Absolute rupees
    "display_unit": proposal.display_unit,
    "category": proposal.category,
    "priority": proposal.priority,
    "department_id": str(proposal.department_id),
    "submitted_at": proposal.submitted_at.isoformat(),
    "submitted_by": str(proposal.submitted_by),
    "submitted_by_name": submitter.full_name,
    "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None
}
```

---

### **3. WorkflowRun - Track current state**

```python
# When step starts
workflow_run.current_step = step_run.step_id
workflow_run.progress_percentage = (completed_steps / total_steps) * 100

# When step completes
if all_steps_completed:
    workflow_run.current_step = None
    workflow_run.progress_percentage = 100
    workflow_run.status = "completed"
    workflow_run.completed_at = now()
```

---

## Summary

### **Key Principles:**

1. **Normalize by Lifecycle:**
   - Definition (immutable)
   - Snapshot (captured once)
   - Execution (mutable state)

2. **Store Data Once:**
   - Config in definition
   - Entity state in snapshot
   - Runtime data in context

3. **Reference, Don't Duplicate:**
   - Use IDs to reference
   - JOIN when needed
   - Cache aggressively

4. **Clear Ownership:**
   - Who performed action? → `actor_id`
   - When did it happen? → timestamps
   - What was the result? → `result`

### **Storage Savings:**

| Component | Current | Proposed | Savings |
|-----------|---------|----------|---------|
| WorkflowRun | 51KB | 2KB | 96% |
| StepRun × 10 | 50KB | 5KB | 90% |
| **Total per run** | **101KB** | **7KB** | **93%** |

### **Benefits:**

- ✅ 93% storage reduction
- ✅ Faster API responses
- ✅ Clear data ownership
- ✅ Easier to reason about
- ✅ Better audit trail
- ✅ Cacheable definitions

### **Implementation Priority:**

1. **High:** Fix StepRun actor_id, timestamps (today)
2. **High:** Remove step_config duplication (today)
3. **Medium:** Populate entity_snapshot (this week)
4. **Medium:** Track current_step, progress (this week)
5. **Low:** API response optimization (later)

---

**Ready to implement?** Let's start with the high-priority fixes!

