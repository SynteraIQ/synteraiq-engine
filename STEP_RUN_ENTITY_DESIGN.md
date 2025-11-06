# StepRun Entity - Clean Architecture Design

## 🎯 Current Analysis

### Current Structure
```python
class StepRun:
    # Identity
    id: UUID                    # ✅ Primary key
    workflow_run_id: UUID       # ✅ Parent workflow
    step_id: str                # ✅ Step definition ID
    step_name: str              # ✅ Display name
    step_type: str              # ✅ Type (approval, trigger, etc.)

    # Actor/Assignment
    actor_id: UUID              # ✅ Who performed action
    action: str                 # ❓ Redundant? We have status

    # Execution State
    status: str                 # ✅ Current status
    sequence: int               # ✅ Ordering

    # Timing
    started_at: datetime        # ✅ Start time
    completed_at: datetime      # ✅ End time

    # Data
    result: JSON                # ❓ What goes here?
    context: JSON               # ✅ NEW: Complete step_config + runtime state
    error_message: Text         # ✅ Error details
```

---

## 🔍 Issues to Address

### Issue 1: `context` vs `result` - What Goes Where?

**Current confusion:**
```python
context = {
    'step_config': {...},      # Step definition
    'resolved_assignees': [],  # Runtime state
    'assigned_on': '...',      # Runtime state
    'level': 1                 # Quick access
}

result = {
    ???  # What goes here vs context?
}
```

**Proposed separation:**

**`context` = Configuration + Assignment State**
```json
{
  // Step Configuration (from ApprovalStepConfig)
  "step_config": {
    "id": "approval_level_1",
    "assigned_to_type": "business_role",
    "assigned_to_business_role": "GM",
    "sla_hours": 72,
    "level": 1,
    "level_order": 1,
    // ... complete step config
  },

  // Assignment State (runtime)
  "assigned_to": [],           // Resolved user IDs
  "assigned_on": "2025-11-05T...",
  "resolved_at": "2025-11-05T..."  // When users were resolved
}
```

**`result` = Execution Outcome**
```json
{
  // For approval steps:
  "decision": "approved",      // approved, rejected, on_hold
  "decided_by": "user_id",
  "decided_at": "2025-11-05T...",
  "comment": "Approved - looks good",

  // For automation steps:
  "output": {...},             // Step output data
  "execution_time_ms": 1234,

  // For conditional steps:
  "condition_result": true,
  "branch_taken": "approve_path"
}
```

---

### Issue 2: `action` Field - Redundant?

**Current:**
```python
action: str  # "approve", "reject", "escalate"
status: str  # "completed", "failed", "waiting"
```

**Proposed:**
- ❌ Remove `action` field
- ✅ Use `status` with granular values:
  - "pending" → Not started
  - "running" → In progress
  - "approved" → Approval step approved
  - "rejected" → Approval step rejected
  - "completed" → Automation step completed
  - "failed" → Step failed
  - "on_hold" → Step paused
  - "skipped" → Step skipped (conditional)

**Or keep both?**
- `status`: Execution state (running, completed, failed)
- `action`: Approval decision (approve, reject, hold) - for approval steps only

**Recommendation:** Keep both! `status` = execution state, `action` = approval decision.

---

### Issue 3: Missing Top-Level Fields

**Currently in context, should be top-level:**

1. **`assigned_to` (ARRAY of UUIDs)**
   - Currently: `context['resolved_assignees']`
   - Should be: `assigned_to` column (ARRAY type)
   - Why: Easier to query, index, and filter

2. **`due_at` (TIMESTAMP)**
   - Currently: `context['due_at']`
   - Should be: `due_at` column
   - Why: SLA queries, index for overdue steps

3. **`decision` (VARCHAR)**
   - Currently: `result['decision']`
   - Should be: `decision` column (for approval steps)
   - Why: Easy filtering, reporting

4. **`decided_by` (UUID)**
   - Currently: `result['decided_by']`
   - Should be: `decided_by` column (for approval steps)
   - Why: Audit trail, reporting

---

## 🎯 Proposed Clean Design

### Option A: Minimal Changes (Safe)

**Keep current structure, just clarify usage:**

```python
class StepRun:
    # ... existing fields ...

    # CLARIFY: What goes where
    context: JSON = {
        'step_config': {...},        # Complete step definition
        'assigned_to': [],           # Resolved user IDs
        'due_at': '2025-11-05T...',  # SLA deadline
        'assigned_on': '...',        # When assigned
        'resolved_at': '...'         # When users resolved
    }

    result: JSON = {
        'decision': 'approved',      # Approval outcome
        'decided_by': 'user_id',     # Who decided
        'decided_at': '...',         # When decided
        'comment': 'Looks good',     # Decision comment
        'execution_time_ms': 1234    # Performance
    }
```

**Pros:**
- ✅ No migration needed
- ✅ Works with current code
- ✅ Just documentation change

**Cons:**
- ❌ Hard to query assigned_to
- ❌ Hard to query due_at for SLA
- ❌ JSON queries are slower

---

### Option B: Normalize Key Fields (Better)

**Move frequently-queried fields to top-level:**

```python
class StepRun:
    # ... existing fields ...

    # NEW: Assignment (top-level for easy querying)
    assigned_to = Column(
        ARRAY(UUID),  # PostgreSQL array
        nullable=True,
        comment="Assigned user IDs (resolved at runtime for BUSINESS_ROLE)"
    )

    # NEW: SLA tracking (top-level for indexing)
    due_at = Column(
        DateTime,
        nullable=True,
        index=True,  # ✅ Index for overdue queries!
        comment="SLA deadline for this step"
    )

    # NEW: Approval decision (top-level for reporting)
    decision = Column(
        String(20),
        nullable=True,
        comment="Approval decision: approved, rejected, on_hold (for approval steps only)"
    )

    decided_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id'),
        nullable=True,
        comment="User who made the decision (for approval steps)"
    )

    decided_at = Column(
        DateTime,
        nullable=True,
        comment="When decision was made (for approval steps)"
    )

    # Keep context for step_config only
    context: JSON = {
        'step_config': {...}  # Complete step definition (immutable)
        # Don't store assigned_to, due_at, decision here - they're top-level!
    }

    # Keep result for execution outputs
    result: JSON = {
        'comment': '...',           # Approval comment
        'outputs': {...},           # Automation outputs
        'execution_time_ms': 1234   # Performance metrics
    }
```

**Pros:**
- ✅ Easy SQL queries: `WHERE assigned_to @> ARRAY['user_id']`
- ✅ SLA index: `WHERE due_at < NOW() AND status = 'running'`
- ✅ Approval reporting: `WHERE decision = 'approved'`
- ✅ Better performance
- ✅ Cleaner separation

**Cons:**
- ❌ Requires migration
- ❌ Need to update code to use new fields

---

### Option C: Hybrid (Recommended)

**Move ONLY the most-queried fields:**

```python
class StepRun:
    # ... existing fields ...

    # NEW: Just the essentials for querying
    assigned_to = Column(
        ARRAY(UUID),
        nullable=True,
        index=True,  # ✅ For "my approvals" query!
        comment="Assigned user IDs"
    )

    due_at = Column(
        DateTime,
        nullable=True,
        index=True,  # ✅ For overdue query!
        comment="SLA deadline"
    )

    # Keep context for complete step_config
    context: JSON = {
        'step_config': {...}  # Complete ApprovalStepConfig
    }

    # Keep result for approval decisions
    result: JSON = {
        'decision': 'approved',
        'decided_by': 'user_id',
        'comment': '...'
    }
```

**Pros:**
- ✅ Easy queries for assignments and SLA
- ✅ Minimal migration (2 fields only)
- ✅ Keep flexibility of JSON for other data
- ✅ Balance of performance and simplicity

**Cons:**
- ❌ Still need migration
- ❌ Some data in JSON (decision)

---

## 🎯 Recommendation

**I recommend Option C (Hybrid):**

1. Add `assigned_to` (ARRAY) - for "my approvals" queries
2. Add `due_at` (DateTime) - for SLA/overdue queries
3. Keep rest in JSON for flexibility

**Why?**
- These 2 fields are queried VERY frequently
- Makes approval list queries simple and fast
- Minimal migration impact
- Keeps flexibility for other data

---

## 🔍 Query Patterns to Support

### Query 1: My Pending Approvals
```sql
-- With assigned_to column (FAST! ✅)
SELECT * FROM step_runs
WHERE 'user_id' = ANY(assigned_to)
  AND status = 'pending'
  AND step_type = 'approval';

-- Without (SLOW! ❌)
SELECT * FROM step_runs
WHERE context->'assigned_to' @> '["user_id"]'
  AND status = 'pending';
```

### Query 2: Overdue Steps
```sql
-- With due_at column (FAST! ✅)
SELECT * FROM step_runs
WHERE due_at < NOW()
  AND status IN ('pending', 'running')
ORDER BY due_at ASC;

-- Without (SLOW! ❌)
SELECT * FROM step_runs
WHERE (context->>'due_at')::timestamp < NOW()
  AND status IN ('pending', 'running');
```

### Query 3: Approval Analytics
```sql
-- With decision column (FAST! ✅)
SELECT
    decision,
    COUNT(*),
    AVG(EXTRACT(EPOCH FROM (completed_at - started_at)))
FROM step_runs
WHERE step_type = 'approval'
  AND completed_at >= '2025-01-01'
GROUP BY decision;

-- Without (COMPLEX! ❌)
SELECT
    result->>'decision' as decision,
    COUNT(*),
    ...
```

---

## 🏗️ Proposed Migration

### Step 1: Add Columns
```sql
ALTER TABLE step_runs
ADD COLUMN assigned_to UUID[],
ADD COLUMN due_at TIMESTAMP;

CREATE INDEX ix_step_runs_assigned_to
ON step_runs USING GIN(assigned_to);

CREATE INDEX ix_step_runs_due_at
ON step_runs(due_at)
WHERE status IN ('pending', 'running');
```

### Step 2: Backfill Data
```sql
-- Backfill assigned_to from context
UPDATE step_runs
SET assigned_to = ARRAY(
    SELECT jsonb_array_elements_text(context->'resolved_assignees')::UUID
)
WHERE context->'resolved_assignees' IS NOT NULL;

-- Backfill due_at from context
UPDATE step_runs
SET due_at = (context->>'due_at')::timestamp
WHERE context->>'due_at' IS NOT NULL;
```

### Step 3: Update Code
- Remove `context['resolved_assignees']` → use `assigned_to` column
- Remove `context['due_at']` → use `due_at` column
- Keep `context['step_config']` → complete step definition

---

## 📊 Data Separation (Clean)

### `context` = Step Definition
```json
{
  "step_config": {
    "id": "approval_level_1",
    "type": "approval",
    "assigned_to_type": "business_role",
    "assigned_to_business_role": "GM",
    "sla_hours": 72,
    "level": 1,
    "metadata": {...}
  }
}
```
**Purpose:** Immutable step configuration from workflow definition

---

### Top-Level Columns = Runtime State
```python
assigned_to: ARRAY[UUID]    # Resolved user IDs
due_at: timestamp           # SLA deadline
started_at: timestamp       # When started
completed_at: timestamp     # When finished
status: str                 # Current state
```
**Purpose:** Queryable execution state

---

### `result` = Execution Outcome
```json
{
  "decision": "approved",
  "decided_by": "user_id",
  "decided_at": "2025-11-05T...",
  "comment": "Looks good",
  "execution_time_ms": 1234
}
```
**Purpose:** Step output and decision details

---

## 🎯 Recommendation

**Implement Option C (Hybrid) with 2 new fields:**

1. **`assigned_to` (ARRAY[UUID])**
   - Stores resolved user IDs
   - Indexed for fast "my approvals" queries
   - Updated by runtime resolution

2. **`due_at` (TIMESTAMP)**
   - Stores SLA deadline
   - Indexed for overdue queries
   - Calculated from `sla_hours`

**Keep:**
- `context['step_config']` - complete step definition
- `result` - execution outcome (decision, outputs, etc.)

---

## 🚀 Implementation Plan

### Phase 1: Add Columns (Today)
1. Create migration
2. Add columns: `assigned_to`, `due_at`
3. Create indexes
4. Backfill from context

### Phase 2: Update Code (Today)
1. workflow_submission_service.py:
   - Don't store `resolved_assignees` in context
   - Set `step_run.assigned_to` directly (for USER type)
   - Set `step_run.due_at` from sla_hours

2. workflow_persistence.py:
   - Update `step_run.assigned_to` (not context)
   - Update `step_run.due_at` if changed

### Phase 3: Cleanup Context (Later)
1. Remove `context['resolved_assignees']`
2. Remove `context['due_at']`
3. Remove `context['assigned_on']`
4. Keep only `context['step_config']`

---

## 🎯 Final Structure (Clean!)

```python
class StepRun:
    # Identity
    id: UUID
    workflow_run_id: UUID
    step_id: str              # From step_config.id
    step_name: str            # From step_config.name
    step_type: str            # From step_config.type
    sequence: int

    # Assignment (TOP-LEVEL for querying!)
    assigned_to: ARRAY[UUID]  # ✅ NEW: Resolved user IDs
    due_at: DateTime          # ✅ NEW: SLA deadline

    # Execution State
    status: str               # pending, running, completed, etc.
    actor_id: UUID            # Who acted on this step
    action: str              # Action taken (approve, reject, etc.)

    # Timing
    started_at: DateTime
    completed_at: DateTime

    # Data
    context: JSON = {
        'step_config': {...}  # ✅ ONLY step definition!
    }

    result: JSON = {
        'decision': '...',    # Approval decision
        'comment': '...',     # User comment
        'outputs': {...}      # Automation outputs
    }

    # Error
    error_message: Text
```

---

## 📋 Questions for You

1. **Should we add `assigned_to` and `due_at` as top-level columns?**
   - Improves query performance significantly
   - Requires migration + backfill
   - Worth it for "my approvals" and SLA queries

2. **Should we keep `action` field or remove it?**
   - Option A: Remove, use status="approved"/"rejected"
   - Option B: Keep, action="approve" + status="completed"
   - I prefer Option B (clearer separation)

3. **Should we add `decision`, `decided_by`, `decided_at` as top-level?**
   - Good for approval reporting
   - Or keep in `result` JSON?
   - I prefer keeping in JSON (not queried as often)

4. **Should `context` ONLY contain `step_config`?**
   - Or allow runtime metadata too?
   - I prefer ONLY step_config (clean separation)

---

## 💡 Your Decision

**Which option do you prefer?**

**Option A:** Keep current structure (minimal changes)
**Option B:** Add `assigned_to` + `due_at` columns (recommended)
**Option C:** Full normalization (all fields top-level)

**I recommend Option B** - adds just the 2 most-queried fields!

Let me know and I'll implement it! 🚀

