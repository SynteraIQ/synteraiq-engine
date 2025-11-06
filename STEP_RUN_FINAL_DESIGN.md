# StepRun Entity - Future-Proof Design

## 🎯 Design Principle

**"We will have more types in future"** - Your key insight!

Future step types we'll add:
- ✅ Trigger (done)
- ✅ Approval (done)
- ✅ Automation (defined)
- ✅ Conditional (defined)
- 🔮 AI Agent steps (future)
- 🔮 Integration steps (API calls, webhooks)
- 🔮 Human task steps (data entry, review)
- 🔮 Parallel steps (fan-out/fan-in)
- 🔮 Loop steps (iterate over items)
- 🔮 Delay steps (wait for time/event)

**Each type has different fields!**
- Approval: decision, decided_by, comment
- Automation: outputs, execution_time
- Conditional: condition_result, branch_taken
- AI Agent: model_used, tokens_consumed, reasoning
- Integration: api_response, status_code, retry_count

**Solution:** Don't add type-specific columns! Keep JSON flexible! ✅

---

## ✅ Recommended Structure

### Universal Fields (Top-Level Columns)

**ONLY add fields that are:**
1. ✅ Universal (apply to ALL step types)
2. ✅ Frequently queried (indexable)
3. ✅ Performance-critical

```python
class StepRun:
    # ========== Identity ==========
    id: UUID                    # ✅ Primary key
    workflow_run_id: UUID       # ✅ Parent workflow
    step_id: str                # ✅ Step definition ID
    step_name: str              # ✅ Display name
    step_type: str              # ✅ Type (approval, automation, etc.)
    sequence: int               # ✅ Ordering

    # ========== Assignment (UNIVERSAL!) ==========
    assigned_to: ARRAY[UUID]    # ✅ NEW: Applies to ALL interactive steps
    # - Approval: Who can approve
    # - Human Task: Who should complete
    # - Review: Who should review
    # - Data Entry: Who should enter data

    # ========== SLA (UNIVERSAL!) ==========
    due_at: DateTime            # ✅ NEW: Applies to ALL time-sensitive steps
    # - Approval: Approval deadline
    # - Automation: Max execution time
    # - Human Task: Completion deadline
    # - Integration: Timeout

    # ========== Execution State (UNIVERSAL!) ==========
    status: str                 # ✅ EXISTING: All steps have status
    actor_id: UUID              # ✅ EXISTING: Who acted (if applicable)
    action: str                 # ✅ EXISTING: What action (if applicable)

    # ========== Timing (UNIVERSAL!) ==========
    started_at: DateTime        # ✅ EXISTING: All steps
    completed_at: DateTime      # ✅ EXISTING: All steps

    # ========== Flexible Data (TYPE-SPECIFIC!) ==========
    context: JSON = {
        'step_config': {...}    # ✅ Complete step definition (immutable)
    }

    result: JSON = {
        # Approval-specific:
        'decision': 'approved',
        'decided_by': 'user_id',
        'comment': '...',

        # Automation-specific:
        'outputs': {...},
        'execution_time_ms': 1234,

        # Conditional-specific:
        'condition_result': true,
        'branch_taken': 'approve_path',

        # AI Agent-specific:
        'model': 'gpt-4',
        'tokens': 1500,
        'reasoning': '...',

        # Future types: Add here!
    }

    error_message: Text         # ✅ EXISTING: All steps can fail
```

---

## 🎯 What's Universal? What's Not?

### ✅ Universal (Top-Level Column)

| Field | Universal? | Why |
|-------|-----------|-----|
| `assigned_to` | ✅ YES | Approval, Human Task, Review, Data Entry |
| `due_at` | ✅ YES | All time-sensitive steps (SLA) |
| `status` | ✅ YES | All steps have lifecycle |
| `actor_id` | ✅ YES | Who acted (if someone did) |
| `started_at` | ✅ YES | All steps have start time |
| `completed_at` | ✅ YES | All steps have end time |

### ❌ NOT Universal (Keep in JSON)

| Field | Universal? | Why |
|-------|-----------|-----|
| `decision` | ❌ NO | Only approval steps |
| `decided_by` | ❌ NO | Only approval steps |
| `outputs` | ❌ NO | Only automation steps |
| `condition_result` | ❌ NO | Only conditional steps |
| `model_used` | ❌ NO | Only AI agent steps |
| `api_response` | ❌ NO | Only integration steps |

---

## 🏗️ Migration Plan

### Phase 1: Add Universal Columns (Today!)

```sql
-- Add assigned_to (ARRAY of UUIDs)
ALTER TABLE step_runs
ADD COLUMN assigned_to UUID[];

-- Add due_at (TIMESTAMP)
ALTER TABLE step_runs
ADD COLUMN due_at TIMESTAMP;

-- Create indexes
CREATE INDEX ix_step_runs_assigned_to
ON step_runs USING GIN(assigned_to);

CREATE INDEX ix_step_runs_due_at
ON step_runs(due_at)
WHERE status IN ('pending', 'running');

-- Backfill from context
UPDATE step_runs
SET assigned_to = ARRAY(
    SELECT jsonb_array_elements_text(context->'resolved_assignees')::UUID
)
WHERE context ? 'resolved_assignees'
  AND jsonb_typeof(context->'resolved_assignees') = 'array';

UPDATE step_runs
SET due_at = (context->>'due_at')::timestamp
WHERE context ? 'due_at';
```

### Phase 2: Update Code (Today!)

**workflow_submission_service.py:**
```python
# Build context - ONLY step_config!
step_context = {
    'step_config': step  # Complete ApprovalStepConfig
}

# Set top-level fields
step_run = StepRun(
    # ... other fields ...
    assigned_to=assigned_to if assigned_to_type == 'user' else [],  # ✅ Top-level!
    due_at=due_at if sla_hours else None,  # ✅ Top-level!
    context=step_context  # Just step_config
)
```

**workflow_persistence.py:**
```python
# Runtime resolution - update top-level field!
assigned_to = await resolve_assignment(...)

# Update step_run (not context!)
stmt = update(StepRun).where(...).values(
    assigned_to=assigned_to,  # ✅ Top-level column!
    status='running'
)
```

### Phase 3: Remove from Context (Later)
```python
# Remove these from context (now top-level):
# - context['resolved_assignees'] → assigned_to column
# - context['due_at'] → due_at column
# - context['assigned_on'] → Not needed (use created_at)

# Keep ONLY this in context:
context = {
    'step_config': {...}  # Complete step definition
}
```

---

## 📊 Query Performance

### Before (JSON queries - SLOW!)
```sql
-- My pending approvals
SELECT * FROM step_runs
WHERE context->'resolved_assignees' @> '["user_id"]'::jsonb
  AND status = 'pending';
-- Seq Scan! ❌ Can't use index on JSONB array contains

-- Overdue steps
SELECT * FROM step_runs
WHERE (context->>'due_at')::timestamp < NOW();
-- Seq Scan! ❌ Can't index computed column
```

### After (Column queries - FAST!)
```sql
-- My pending approvals
SELECT * FROM step_runs
WHERE 'user_id' = ANY(assigned_to)
  AND status = 'pending';
-- Index Scan! ✅ GIN index on assigned_to

-- Overdue steps
SELECT * FROM step_runs
WHERE due_at < NOW()
  AND status = 'running';
-- Index Scan! ✅ B-tree index on due_at
```

**Performance gain:** 10-100x faster for approval lists!

---

## 🎯 Future-Proof Benefits

### New Step Type: AI Agent
```python
# No schema changes needed!
result: JSON = {
    'model': 'gpt-4',
    'tokens': 1500,
    'reasoning': '...',
    'confidence': 0.95
}
```

### New Step Type: Integration
```python
# No schema changes needed!
result: JSON = {
    'api_endpoint': 'https://...',
    'status_code': 200,
    'response': {...},
    'retry_count': 2
}
```

### New Step Type: Parallel Fan-Out
```python
# No schema changes needed!
result: JSON = {
    'child_steps': ['step_1', 'step_2', 'step_3'],
    'all_completed': true,
    'aggregated_output': {...}
}
```

**The schema doesn't need to change! JSON handles it all!** ✅

---

## ✅ Recommended Final Design

### Top-Level Columns (Fixed Schema)
```python
# Only truly universal fields!
assigned_to: ARRAY[UUID]   # ✅ Who should act
due_at: DateTime           # ✅ When it's due
status: str                # ✅ Current state
actor_id: UUID             # ✅ Who acted
started_at: DateTime       # ✅ When started
completed_at: DateTime     # ✅ When finished
```

### JSON Columns (Flexible Schema)
```python
context: JSON = {
    'step_config': {...}  # Complete step definition (ALL types)
}

result: JSON = {
    # Type-specific outputs (different for each type)
    # No schema constraints - fully flexible!
}
```

---

## 🚀 Implementation Decision Needed

**Should I implement Option B (add `assigned_to` + `due_at`)?**

**YES:**
- Significantly improves query performance
- Universal across all step types
- Worth the migration effort

**NO:**
- Keep everything in JSON for now
- Optimize later when we have performance issues

**What do you prefer?** 🤔
