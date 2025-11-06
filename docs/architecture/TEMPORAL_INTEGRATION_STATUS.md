# Temporal Integration - Current Status & Completion Plan

## Executive Summary

**Goal:** Complete end-to-end Temporal workflow integration for all entity types (CapEx, PO, etc.)

**Current State:**
- ✅ **Basic Flow Working:** Submission → Temporal → Activities
- ⚠️ **Critical Fixes Done:** Task queue, workflow ID, runtime resolution
- 🔴 **Issues Remaining:** 18 of 26 identified issues still need fixing

---

## What's Working ✅

### 1. **Workflow Submission** ✅
- Proposals can be submitted
- Workflow definitions created dynamically
- Step runs created in database
- Temporal workflows start successfully

### 2. **Signal Routing** ✅ (Recently Fixed)
- Signals sent to correct Temporal workflow ID
- Stored in `workflow_runs.temporal_workflow_id`
- Approval/reject/hold/release actions work

### 3. **Runtime User Resolution** ✅ (Recently Fixed)
- Steps created with `BUSINESS_ROLE` assignment
- Users resolved when step becomes active
- No submission failures due to empty roles

### 4. **All 5 Assignment Types** ✅ (Recently Fixed)
- USER, ROLE, BUSINESS_ROLE, DYNAMIC, NONE
- Complete implementation

### 5. **Comprehensive Logging** ✅ (Recently Added)
- Detailed logs for debugging
- Clear error messages
- Visibility into Temporal execution

---

## Critical Issues Fixed (8 of 26)

| # | Issue | Status | Commit |
|---|-------|--------|--------|
| 1 | Wrong task queue | ✅ Fixed | 747e0d25 |
| 2 | Wrong workflow ID for signals | ✅ Fixed | eff1fb80 |
| 3 | User resolution blocks submission | ✅ Fixed | 9984ef08 |
| 4 | Only 1 assignment type | ✅ Fixed | ae7a2586 |
| 5 | Pydantic field mismatches | ✅ Fixed | aba0f33f |
| 6 | Enum value mismatches | ✅ Fixed | 53d38919 |
| 7 | Duplicate step creation | ✅ Fixed | c3e8c272 |
| 8 | JSON serialization errors | ✅ Fixed | d5ab9b72 |

---

## Critical Issues Remaining (5 of 13)

### 🔴 #1: Transaction Boundary Issue

**File:** `workflow_submission_service.py`

**Problem:**
```python
# Current flow:
1. Create workflow_run (adds to session)
2. Create step_runs (adds to session)
3. Start Temporal workflow (might fail!)
4. FastAPI commits (even if Temporal failed!)
   ↓
Result: Orphaned records if Temporal fails
```

**Impact:**
- Proposals stuck in "submitted" status
- Workflow runs with no executor
- Unrecoverable without manual DB fix

**Solution:**
```python
# Fail Fast approach (preferred):
try:
    # 1. Start Temporal FIRST (before DB changes)
    temporal_id = await start_temporal_workflow(...)

    # 2. Only if successful, create DB records
    workflow_run = await create_workflow_run(...)
    step_runs = await create_step_runs(...)

    # 3. Commit
    await session.commit()

except TemporalError:
    # Rollback if Temporal fails
    await session.rollback()
    raise BusinessException("Workflow submission failed")
```

**Status:** 🔴 **HIGH PRIORITY - Fix This Week**

---

### 🔴 #2: Activity Session Not Isolated

**File:** `workflow_persistence.py`

**Problem:**
```python
# Activities create their own session:
async for session in get_async_session():
    # Separate from submission service session
    # Race conditions possible
    # Retries can create duplicates
```

**Impact:**
- Activity might not see submitted workflow run
- Temporal retries create duplicate records
- Inconsistent state

**Solution:**
```python
# Make activities idempotent:
@activity.defn
async def record_step_started(input):
    async for session in get_async_session():
        # Check if already exists (idempotency)
        existing = await repo.get_by_id(input.step_run_id)
        if existing and existing.started_at:
            logger.info("Already started, skipping")
            return  # Idempotent!

        # Otherwise, update
        ...
```

**Status:** 🔴 **HIGH PRIORITY - Fix This Week**

---

### 🔴 #3: Silent Temporal Failures

**File:** `workflow_submission_service.py:402-416`

**Problem:**
```python
except Exception as e:
    logger.warning(f"⚠️ Failed to start Temporal")
    # DON'T FAIL SUBMISSION! ❌
    # Continue without workflow!
```

**Impact:**
- Submission "succeeds" but workflow never starts
- No executor to process approvals
- Silently broken workflows

**Solution:**
```python
except TemporalError as e:
    logger.error(f"Failed to start Temporal: {e}")
    raise BusinessException(
        "Workflow submission failed. Please try again or contact support."
    )
    # Don't hide failures!
```

**Status:** 🔴 **CRITICAL - Fix Immediately**

---

### 🔴 #4: No Foreign Key Constraints

**Database:** `workflow_runs`, `step_runs`, `capex_proposals`

**Problem:**
```sql
-- workflow_runs
workflow_definition_id  | UUID  -- No FK to workflow_definitions!

-- step_runs
workflow_run_id | UUID  -- No FK to workflow_runs!

-- capex_proposals
workflow_run_id | UUID  -- No FK to workflow_runs!
```

**Impact:**
- Orphaned records possible
- No referential integrity
- Cascading deletes don't work

**Solution:**
```sql
-- Migration
ALTER TABLE workflow_runs
ADD CONSTRAINT fk_workflow_runs_definition
FOREIGN KEY (workflow_definition_id)
REFERENCES workflow_definitions(id)
ON DELETE CASCADE;

ALTER TABLE step_runs
ADD CONSTRAINT fk_step_runs_workflow_run
FOREIGN KEY (workflow_run_id)
REFERENCES workflow_runs(id)
ON DELETE CASCADE;

ALTER TABLE capex_proposals
ADD CONSTRAINT fk_capex_proposals_workflow_run
FOREIGN KEY (workflow_run_id)
REFERENCES workflow_runs(id)
ON DELETE SET NULL;
```

**Status:** 🔴 **HIGH PRIORITY - Create Migration**

**Note:** Migration already exists (`20251104_add_workflow_foreign_keys.py`) but might need to be reapplied

---

### 🔴 #5: Activity Retry Without Idempotency

**File:** `workflow_persistence.py`

**Problem:**
```python
# Activities not idempotent
# Temporal retries can create duplicates:
await repo.create(step_run)  # ❌ Duplicate on retry!
```

**Impact:**
- Duplicate step runs
- Duplicate audit trail entries
- Data inconsistency

**Solution:**
```python
# Use deterministic IDs (uuid5) or upsert:
step_run_id = uuid5(NAMESPACE, f"{workflow_run_id}-{step_id}")

existing = await repo.get_by_id(step_run_id)
if existing:
    logger.info(f"Step run {step_run_id} already exists, updating")
    await repo.update(step_run_id, updates)
else:
    await repo.create(StepRun(id=step_run_id, ...))
```

**Status:** 🔴 **HIGH PRIORITY - Fix This Week**

**Note:** Already partially implemented in `workflow_submission_service.py`, needs to be applied to activities

---

## High Priority Issues (8 Remaining)

### 🟠 #6: N+1 Query in Assignee Resolution

**File:** `workflow_persistence.py:record_step_started`

**Problem:**
```python
# For each step:
for user_id in assigned_users:
    user = await user_repo.get_by_id(user_id)  # ❌ N+1 query
```

**Solution:** Batch fetch users

**Priority:** Medium-High (performance)

---

### 🟠 #7: Missing Distributed Tracing

**Problem:** No tracing between API → Temporal → Activities

**Solution:** Add OpenTelemetry spans

**Priority:** High (observability)

---

### 🟠 #8: Mixed Activity Responsibilities

**File:** Multiple activity files

**Problem:**
- Activities doing business logic
- Should delegate to domain services

**Solution:** Activities call service methods

**Priority:** Medium-High (clean architecture)

---

### 🟠 #9: No Authorization in Activities

**Problem:**
- Activities don't check permissions
- Trust signals without validation

**Solution:** Add permission checks in activities

**Priority:** High (security)

---

### 🟠 #10-13: Others

See CAPEX_WORKFLOW_TEMPORAL_ISSUES.md for full list

---

## Medium Priority Issues (5 Remaining)

- Workflow state inconsistency
- Large payloads
- Missing caching
- Sensitive data in context
- No integration tests

See full document for details.

---

## Completion Roadmap

### ✅ Phase 0: Critical Bugs (DONE!)
- [x] Task queue mismatch
- [x] Workflow ID for signals
- [x] Runtime user resolution
- [x] All 5 assignment types
- [x] Pydantic validation
- [x] Comprehensive logging

**Time:** 2 weeks
**Status:** Complete ✅

---

### 🔴 Phase 1: Transaction Safety (This Week - HIGH PRIORITY)

**Goal:** Prevent orphaned records and unrecoverable states

**Tasks:**
1. **Fix transaction boundaries** (Critical #1)
   - [ ] Move Temporal start BEFORE DB writes
   - [ ] Add proper rollback on failure
   - [ ] Fail fast (don't hide errors)
   - **Effort:** 4-6 hours

2. **Make activities idempotent** (Critical #2, #5)
   - [ ] Use deterministic IDs or upsert
   - [ ] Handle Temporal retries gracefully
   - [ ] Add "already processed" checks
   - **Effort:** 4-6 hours

3. **Apply foreign key constraints** (Critical #4)
   - [ ] Run existing migration
   - [ ] Verify referential integrity
   - [ ] Test cascade deletes
   - **Effort:** 1-2 hours

**Total Effort:** 10-15 hours (2-3 days)
**Impact:** Prevents data corruption, unrecoverable states

---

### 🟠 Phase 2: Observability (Next Week)

**Goal:** Visibility into Temporal execution

**Tasks:**
1. **Add distributed tracing**
   - [ ] OpenTelemetry integration
   - [ ] Trace IDs across API → Temporal → Activities
   - **Effort:** 6-8 hours

2. **Add metrics**
   - [ ] Workflow execution metrics
   - [ ] Activity duration metrics
   - [ ] Failure rate metrics
   - **Effort:** 4-6 hours

3. **Integration tests**
   - [ ] End-to-end test (submit → approve → complete)
   - [ ] Failure injection tests
   - [ ] Retry scenarios
   - **Effort:** 8-10 hours

**Total Effort:** 20-25 hours (4-5 days)
**Impact:** Easier debugging, faster issue resolution

---

### 🟡 Phase 3: Architecture Cleanup (Month 2)

**Goal:** Clean architecture, maintainability

**Tasks:**
1. **Refactor activity responsibilities**
   - [ ] Activities delegate to services
   - [ ] No business logic in activities
   - **Effort:** 10-15 hours

2. **Add compensation logic**
   - [ ] Handle failed approvals
   - [ ] Rollback side effects
   - **Effort:** 8-10 hours

3. **Generic application service layer**
   - [ ] Extract common orchestration logic
   - [ ] Reusable across playbooks
   - **Effort:** 15-20 hours

**Total Effort:** 35-45 hours (1-2 weeks)
**Impact:** Scalability, maintainability

---

### 🟢 Phase 4: Performance & Security (Month 3)

**Goal:** Production-ready performance and security

**Tasks:**
1. **Fix N+1 queries**
2. **Add workflow caching**
3. **Remove sensitive data from context**
4. **Add activity authorization**

**Total Effort:** 20-30 hours (1 week)
**Impact:** Production-grade system

---

## Immediate Action Items (This Week)

### Priority 1: Fix Transaction Boundaries (CRITICAL)

**File to modify:** `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

**Current flow (BROKEN):**
```python
async def submit_proposal_to_workflow(...):
    # 1. Create records (adds to session)
    workflow_run = await _create_workflow_run(...)
    step_runs = await _create_step_runs(...)

    # 2. Try Temporal (might fail!)
    try:
        temporal_id = await _start_temporal_workflow(...)
    except:
        logger.warning("Temporal failed, continuing anyway")  # ❌ BAD!

    # 3. Update proposal
    await _update_proposal_for_workflow(...)

    # 4. FastAPI commits (even if Temporal failed!) ❌
```

**Fixed flow (CORRECT):**
```python
async def submit_proposal_to_workflow(...):
    # 1. Validate first (no DB changes)
    await _validate_proposal(...)

    # 2. Start Temporal FIRST (fail fast!)
    try:
        temporal_id = await _start_temporal_workflow(...)
    except TemporalError as e:
        logger.error("Temporal failed")
        raise BusinessException("Workflow submission failed") # ✅ Fail fast!

    # 3. Only if Temporal succeeded, create DB records
    workflow_run = await _create_workflow_run(temporal_id)
    step_runs = await _create_step_runs(...)
    await _update_proposal_for_workflow(...)

    # 4. Commit (safe - Temporal already running)
    return workflow_run
```

**Benefits:**
- ✅ No orphaned records
- ✅ Clear error messages
- ✅ Recoverable failures
- ✅ Transaction safety

**Effort:** 4-6 hours

---

### Priority 2: Activity Idempotency (CRITICAL)

**Files to modify:**
- `flow/temporal/activities/workflow_persistence.py`
- `flow/temporal/activities/workflow_tracking.py`

**Current (NOT idempotent):**
```python
@activity.defn
async def record_step_started(input):
    async for session in get_async_session():
        # ❌ Always creates new record
        step_run = await repo.get_by_id(input.step_run_id)
        step_run.started_at = now()
        await session.commit()
```

**Fixed (idempotent):**
```python
@activity.defn
async def record_step_started(input):
    async for session in get_async_session():
        step_run = await repo.get_by_id(input.step_run_id)

        # ✅ Check if already processed
        if step_run.started_at is not None:
            logger.info(f"Step {input.step_run_id} already started, skipping")
            return  # Idempotent!

        # Only update if not yet started
        step_run.started_at = now()
        step_run.status = 'in_progress'
        await session.commit()
```

**Activities to fix:**
- `record_workflow_started` (check if workflow_run.started_at exists)
- `record_step_started` (check if step_run.started_at exists)
- `record_step_completed` (check if step_run.completed_at exists)
- `record_workflow_completed` (check if workflow_run.completed_at exists)

**Effort:** 4-6 hours

---

### Priority 3: Foreign Key Migration (HIGH)

**File:** Check if migration exists: `alembic/versions/20251104_add_workflow_foreign_keys.py`

**If exists:**
```bash
# Just run it
alembic upgrade head
```

**If not, create:**
```python
# alembic/versions/xxx_add_workflow_foreign_keys.py
def upgrade():
    # Add FKs
    op.create_foreign_key(
        'fk_workflow_runs_definition',
        'workflow_runs', 'workflow_definitions',
        ['workflow_definition_id'], ['id'],
        ondelete='CASCADE'
    )

    op.create_foreign_key(
        'fk_step_runs_workflow_run',
        'step_runs', 'workflow_runs',
        ['workflow_run_id'], ['id'],
        ondelete='CASCADE'
    )

    op.create_foreign_key(
        'fk_capex_proposals_workflow_run',
        'capex_proposals', 'workflow_runs',
        ['workflow_run_id'], ['id'],
        ondelete='SET NULL'
    )
```

**Effort:** 1-2 hours (if migration exists, just run it)

---

## Testing Strategy

### Integration Tests Needed

```python
# tests/integration/test_temporal_workflow.py

@pytest.mark.integration
@pytest.mark.asyncio
async def test_complete_workflow_flow():
    """Test complete flow: submit → approve → complete"""
    # 1. Setup
    proposal = await create_test_proposal()

    # 2. Submit
    result = await submission_service.submit_proposal(proposal.id)

    # 3. Verify workflow started
    assert result.success
    workflow_run = await get_workflow_run(result.data['workflow_run_id'])
    assert workflow_run.status == 'running'
    assert workflow_run.temporal_workflow_id is not None

    # 4. Approve step
    await orchestration_service.approve_step(...)

    # 5. Verify completion
    await wait_for_workflow_completion()
    proposal_refreshed = await get_proposal(proposal.id)
    assert proposal_refreshed.status == 'approved'


@pytest.mark.integration
async def test_temporal_failure_rollback():
    """Test that Temporal failure rolls back transaction"""
    # 1. Stop Temporal server
    # 2. Try to submit proposal
    # 3. Verify submission fails (not succeeds!)
    # 4. Verify no orphaned records
    # 5. Verify proposal still in 'draft'


@pytest.mark.integration
async def test_activity_idempotency():
    """Test that activity retries don't create duplicates"""
    # 1. Submit proposal
    # 2. Force activity retry
    # 3. Verify only one step_run created
    # 4. Verify no duplicate audit trails
```

**Effort:** 8-10 hours

---

## File-by-File Checklist

### Submission Service

**File:** `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

- [ ] Move Temporal start before DB writes
- [ ] Add proper exception handling
- [ ] Remove "continue anyway" logic
- [ ] Add transaction rollback
- [ ] Test with Temporal down

---

### Temporal Activities

**Files:** `flow/temporal/activities/*.py`

- [ ] `workflow_persistence.py` - Make idempotent
- [ ] `workflow_tracking.py` - Make idempotent
- [ ] `capex_activities.py` - Add authorization checks
- [ ] `cross_util_activities.py` - Add authorization checks

---

### Database Migrations

- [ ] Check if `20251104_add_workflow_foreign_keys.py` exists
- [ ] Make it idempotent (check before creating)
- [ ] Run migration: `alembic upgrade head`
- [ ] Verify constraints exist

---

### Integration Tests

- [ ] Create `tests/integration/test_temporal_workflow.py`
- [ ] Test happy path (submit → approve → complete)
- [ ] Test Temporal failure (rollback)
- [ ] Test activity retries (idempotency)
- [ ] Test signal routing (correct workflow ID)

---

## Success Criteria

### You know it's complete when:

1. ✅ **Submit proposal with Temporal down → Clear error message**
   - Not "success" with silent failure
   - Not orphaned records

2. ✅ **Activity retries don't create duplicates**
   - Same step_run, same audit trail
   - Idempotent operations

3. ✅ **Foreign keys enforce integrity**
   - Can't delete workflow_definition if runs exist
   - Cascade deletes work

4. ✅ **Integration tests pass**
   - End-to-end flow works
   - Failure scenarios handled
   - Retries handled

5. ✅ **No manual recovery needed**
   - System self-heals
   - No stuck states
   - Clear error handling

---

## Next Steps (Choose One)

### Option A: Fix Transaction Boundaries (Most Critical)
- Highest impact
- Prevents orphaned records
- 4-6 hours effort

### Option B: Apply Foreign Keys (Quick Win)
- Already have migration
- Just need to run it
- 1-2 hours effort

### Option C: Make Activities Idempotent
- Critical for reliability
- Handles Temporal retries
- 4-6 hours effort

### Option D: All Three (Complete Phase 1)
- Fix all critical issues this week
- 10-15 hours total
- Production-ready

---

**What would you like to tackle first?**

1. Transaction boundaries (prevent orphaned records)
2. Foreign keys (quick win, data integrity)
3. Activity idempotency (handle retries)
4. All three (complete Phase 1)
5. Something else?

