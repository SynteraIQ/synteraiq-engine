# CapEx → Workflow → Temporal Integration Issues

**Date:** 2025-11-04
**Status:** 🔴 Issues Identified
**Priority:** High

---

## Executive Summary

This document identifies architectural, technical, and operational issues in the CapEx → Workflow → Temporal integration path.

**Critical Issues:**  13
**High Priority:**  8
**Medium Priority:**  5
**Total:**  26 issues

---

## 1. TRANSACTION BOUNDARY ISSUES

### 1.1 ❌ CRITICAL: Proposal Commit Before Temporal Start

**File:** `workflow_submission_service.py:353-368`

**Problem:**
```python
# Step 3: Create step runs (adds to session)
step_count = await self._create_step_runs(...)  # Session modified
logger.info(f"✅ Created {step_count} step runs")

# Step 4: Start Temporal workflow
try:
    temporal_workflow_id = await self._start_temporal_workflow(...)
except Exception as e:
    logger.warning(f"⚠️ Failed to start Temporal (continuing without orchestration)")
    # Don't fail submission if Temporal isn't available
```

**Issue:**
- FastAPI commits at end of request
- If Temporal start fails AFTER commit, proposal is in "submitted" state but NO workflow executor
- Unrecoverable state: proposal stuck in "submitted" forever

**Impact:**
- **Severity:** Critical
- **Likelihood:** Medium (Temporal downtime, network issues)
- **Recovery:** Manual database update

**Solution:**
```python
# Option A: Two-phase commit (preferred)
try:
    # 1. Start Temporal FIRST (no DB changes yet)
    temporal_workflow_id = await self._start_temporal_workflow(...)

    # 2. If successful, commit proposal + workflow infrastructure
    await self._update_proposal_for_workflow(...)
    await session.commit()

except TemporalError as e:
    # Rollback everything if Temporal fails
    await session.rollback()
    raise BusinessException("Failed to start workflow")

# Option B: Saga pattern
# - Create compensating transaction
# - If Temporal fails after commit, mark proposal as "workflow_failed"
# - Add retry/recovery mechanism
```

---

### 1.2 ❌ HIGH: Activity Database Session Management

**File:** `workflow_persistence.py:115-150`

**Problem:**
```python
async for session in get_async_session():
    # Activity creates its own session
    # Not coordinated with workflow submission service session
    # Potential for:
    # - Read your own writes issues
    # - Isolation level problems
    # - Race conditions
```

**Issue:**
- Activity sees `WorkflowRun` created by submission service
- But might not see it if submission hasn't committed yet
- Temporal retries can create duplicate records

**Solution:**
```python
# Activities should be idempotent with upsert semantics:
stmt = insert(WorkflowRun).values(...)
stmt = stmt.on_conflict_do_update(
    index_elements=['id'],
    set_={'status': stmt.excluded.status, ...}
)
```

---

### 1.3 ❌ MEDIUM: Missing Distributed Transaction Coordinator

**Problem:**
- CapEx database transaction
- Temporal workflow start
- No 2PC (two-phase commit) coordinator

**Solution:**
- Implement Saga pattern
- Use outbox pattern for reliable Temporal start
- Add workflow status monitoring

---

## 2. STATE MANAGEMENT ISSUES

### 2.1 ❌ CRITICAL: Proposal Status Race Condition

**File:** `workflow_submission_service.py:694-730`

**Problem:**
```python
async def _update_proposal_for_workflow(...):
    # Proposal status NOT changed here
    proposal.workflow_run_id = workflow_run.id
    proposal.workflow_state = {'awaiting_executor': True}
    # Status still 'draft'

# Later (in activity callback):
async def _update_proposal_on_first_step_start(...):
    proposal.status = 'pending_approval'
    proposal.is_locked = True
```

**Issue:**
- Proposal is "submitted" but status is still "draft"
- User can:
  - Edit proposal (concurrent modification)
  - Delete proposal (orphan workflow)
  - Submit again (duplicate workflows)
- Window: submission → first step start (could be seconds/minutes)

**Race Condition Timeline:**
```
T0: User clicks "Submit"
T1: Workflow infrastructure created (status='draft', workflow_run_id=X)
T2: Temporal workflow started
T3: FastAPI commits
   ⚠️ USER CAN EDIT/DELETE PROPOSAL HERE
T4: Temporal picks up workflow
T5: First activity executes
T6: _update_proposal_on_first_step_start() called
T7: Status → 'pending_approval', is_locked=True
```

**Solution:**
```python
# Option A: Lock immediately (current PR #0a approach)
proposal.status = 'submitted'  # New intermediate state
proposal.is_locked = True  # Lock immediately
proposal.workflow_run_id = workflow_run.id

# Activity updates to 'pending_approval' when processing starts

# Option B: Optimistic locking
proposal.version += 1
# Check version before activity modifies

# Option C: Database-level locking
await session.execute(
    select(CapExProposal)
    .where(CapExProposal.id == proposal_id)
    .with_for_update()
)
```

---

### 2.2 ❌ HIGH: Workflow State Inconsistency

**Files:**
- `CapExProposal.workflow_state` (JSONB, flexible)
- `WorkflowRun.status` (enum, structured)
- `StepRun.status` (enum, structured)

**Problem:**
- Three sources of truth for workflow state
- Can diverge during failures/retries
- No reconciliation mechanism

**Example:**
```python
# Proposal says:
proposal.workflow_state = {'awaiting_executor': True}

# WorkflowRun says:
workflow_run.status = 'running'

# Temporal says:
temporal_workflow.status = 'failed'  # ⚠️ Diverged!
```

**Solution:**
- Single source of truth: `WorkflowRun` table
- `proposal.workflow_state` → read-only computed property
- Add reconciliation job
- Temporal signals for state updates

---

### 2.3 ❌ MEDIUM: Missing Workflow Recovery State

**Problem:**
- If Temporal workflow fails, how to recover?
- No "workflow_failed" state in proposal
- No retry mechanism documented

**Solution:**
```python
# Add recovery states:
'workflow_starting'     # Temporal not started yet
'workflow_failed'       # Temporal failed, can retry
'workflow_orphaned'     # Temporal lost, manual intervention
'workflow_recovering'   # Retry in progress
```

---

## 3. ERROR HANDLING ISSUES

### 3.1 ❌ CRITICAL: Silent Temporal Failure

**File:** `workflow_submission_service.py:363-366`

**Problem:**
```python
except Exception as e:
    logger.warning(f"⚠️ Failed to start Temporal (continuing without orchestration)")
    # Don't fail submission if Temporal isn't available
```

**Issue:**
- Temporal failure is swallowed
- User thinks proposal is submitted
- No workflow executor
- Proposal stuck forever
- No monitoring/alerting

**Solution:**
```python
# FAIL FAST - Don't hide Temporal failures:
try:
    temporal_workflow_id = await self._start_temporal_workflow(...)
except TemporalServerUnavailable as e:
    logger.error(f"❌ Temporal server unavailable: {e}")
    raise BusinessException(
        "Workflow service unavailable. Please try again later.",
        error_code="WORKFLOW_SERVICE_DOWN"
    )
except Exception as e:
    logger.error(f"❌ Failed to start workflow: {e}", exc_info=True)
    raise BusinessException(
        "Failed to start approval workflow. Please contact support.",
        error_code="WORKFLOW_START_FAILED"
    )
```

---

### 3.2 ❌ HIGH: Activity Retry Without Idempotency Keys

**File:** `workflow_persistence.py:75-160`

**Problem:**
```python
@activity.defn(name="create_workflow_run_activity")
async def create_workflow_run_activity(...):
    run_id = run_id or str(uuid4())  # ⚠️ Generates new ID on retry!
```

**Issue:**
- Temporal retries activities
- Each retry generates new UUID
- Can create duplicate `WorkflowRun` records
- No idempotency key

**Solution:**
```python
# Use deterministic ID based on inputs:
idempotency_key = f"workflow_run_{workflow_def_id}_{entity_id}_{timestamp}"
run_id = run_id or str(uuid5(NAMESPACE_UUID, idempotency_key))

# Or use database-level uniqueness:
CREATE UNIQUE INDEX idx_workflow_run_idempotent
ON workflow_runs(workflow_definition_id, entity_id, entity_type, created_at);
```

---

### 3.3 ❌ MEDIUM: Missing Compensation Logic

**Problem:**
- If workflow fails mid-execution, no rollback
- Budget allocations not released
- Proposal stuck in intermediate state
- No compensation activities

**Solution:**
```python
# Temporal Saga pattern:
@workflow.defn
class CapExApprovalWorkflowWithSaga:
    async def run(self, input):
        try:
            result = await execute_steps(...)
        except Exception:
            # Compensation
            await execute_activity("release_budget", ...)
            await execute_activity("unlock_proposal", ...)
            await execute_activity("notify_failure", ...)
            raise
```

---

## 4. PERFORMANCE & SCALABILITY ISSUES

### 4.1 ❌ HIGH: N+1 Query in Step Assignee Resolution

**File:** `workflow_submission_service.py:758-776`

**Problem:**
```python
async def _users_for_role_slug(role_slug: str) -> List[str]:
    user_repo = UserRepository(self.session)
    users = await user_repo.get_users_by_role_slug_and_workspace(...)
    return [str(user.id) for user in users]

# Called for EACH step in loop:
for step in workflow_steps:
    assigned_users = await _users_for_role_slug(step.role)  # ⚠️ N+1
```

**Solution:**
```python
# Batch load all roles upfront:
all_roles = {step.get('role') for step in workflow_steps}
users_by_role = await user_repo.get_users_by_roles_bulk(
    role_slugs=list(all_roles),
    account_id=account_id,
    workspace_id=workspace_id
)

# Then O(1) lookup:
for step in workflow_steps:
    assigned_users = users_by_role.get(step.role, [])
```

---

### 4.2 ❌ MEDIUM: Large Workflow Definition in Memory

**File:** `workflow_submission_service.py:828-834`

**Problem:**
```python
flow_workflow_def = FlowWorkflowDefinition(
    name=workflow_def.name,
    step_groups=workflow_def.definition.get('step_groups', [])  # Full JSON loaded
)
```

**Issue:**
- Entire workflow definition JSON loaded into memory
- Passed to Temporal (serialized)
- Large workflows (50+ steps) → memory pressure
- Temporal has payload size limits (2MB default)

**Solution:**
```python
# Option A: Reference by ID
workflow_input = WorkflowInput(
    workflow_definition_id=workflow_def.id,  # Just ID
    # Temporal workflow reads from DB
)

# Option B: Compress
import gzip
compressed_def = gzip.compress(json.dumps(workflow_def.definition).encode())
```

---

### 4.3 ❌ MEDIUM: Missing Workflow Caching

**Problem:**
- Every proposal submission regenerates workflow
- Approval matrix query
- Approver resolution
- Cross-util checks
- No caching

**Solution:**
```python
# Cache resolved workflows by (matrix_id, amount_range, department):
cache_key = f"workflow:{matrix.id}:{amount_bucket}:{dept_id}"
workflow_def = await cache.get(cache_key)
if not workflow_def:
    workflow_def = await resolve_workflow(...)
    await cache.set(cache_key, workflow_def, ttl=3600)
```

---

## 5. OBSERVABILITY ISSUES

### 5.1 ❌ HIGH: Missing Distributed Tracing

**Problem:**
- No correlation ID across:
  - HTTP request
  - Workflow submission service
  - Temporal workflow
  - Activity executions
- Debugging failures is painful

**Solution:**
```python
# Add trace context propagation:
import opentelemetry

@app.post("/proposals/{id}/submit")
async def submit_proposal(id: UUID, request: Request):
    trace_id = request.headers.get("X-Trace-ID") or str(uuid4())

    # Pass to service
    result = await service.submit_proposal(
        proposal_id=id,
        trace_id=trace_id  # Add parameter
    )

    # Service passes to Temporal
    workflow_input = WorkflowInput(
        ...,
        trace_context={'trace_id': trace_id}
    )
```

---

### 5.2 ❌ MEDIUM: Insufficient Metrics

**Problem:**
- No metrics for:
  - Workflow submission latency
  - Temporal start failures
  - Activity retry counts
  - Workflow duration by type
  - Step execution times

**Solution:**
```python
from prometheus_client import Counter, Histogram

workflow_submissions = Counter('workflow_submissions_total', ['status', 'workflow_type'])
workflow_duration = Histogram('workflow_duration_seconds', ['workflow_type'])
temporal_start_failures = Counter('temporal_start_failures_total', ['reason'])

# Instrument code:
with workflow_duration.labels(workflow_type='capex_approval').time():
    result = await submit_workflow(...)
    workflow_submissions.labels(status='success', workflow_type='capex_approval').inc()
```

---

### 5.3 ❌ MEDIUM: No Workflow Execution Dashboard

**Problem:**
- No UI to view:
  - Active workflows
  - Failed workflows
  - Workflow execution timeline
  - Step execution details
- Ops team blind

**Solution:**
- Build admin dashboard
- Integrate Temporal Web UI
- Add workflow execution API
- Metrics dashboard (Grafana)

---

## 6. DESIGN & ARCHITECTURE ISSUES

### 6.1 ❌ HIGH: Mixed Responsibilities in Activities

**File:** `workflow_persistence.py:777-868`

**Problem:**
```python
async def _update_proposal_on_first_step_start(...):
    """Updates proposal status AND locks it."""

    # Activity doing:
    # 1. Querying proposal (data access)
    # 2. Business logic (should lock?)
    # 3. State transition (status change)
    # 4. Database update
```

**Issue:**
- Activities should be thin
- Business logic belongs in service layer
- Activity should call `ProposalService.lock_for_workflow()`

**Solution:**
```python
@activity.defn
async def update_proposal_status_activity(proposal_id: UUID, status: str):
    """Thin activity - delegates to service."""
    async for session in get_async_session():
        service = CapExProposalService(session)
        await service.update_status_for_workflow(proposal_id, status)
        await session.commit()
```

---

### 6.2 ❌ MEDIUM: Temporal Workflow Too Tightly Coupled to CapEx

**File:** `definition_executor_workflow.py:148-157`

**Problem:**
```python
self.state.context = {
    "entity": input.entity_data,  # CapEx-specific structure
    "entity_type": input.entity_type,
    # Assumes CapEx proposal schema
}
```

**Issue:**
- Workflow claims to be "universal"
- But tightly coupled to CapEx entities
- Cannot reuse for Procurement, Contracts, etc.

**Solution:**
- True generic workflow execution
- Entity-agnostic context
- Plugin architecture for entity-specific logic

---

### 6.3 ❌ MEDIUM: Missing Generic Application Service Layer

**Status:** Already in tech debt (docs/TECH_DEBT.md#7)

**Problem:**
- `ProposalService` has orchestration logic (lazy property)
- `WorkflowSubmissionService` called directly
- Not reusable for other playbooks

**Solution:**
```python
# Generic orchestration layer:
class PlaybookApplicationService:
    def __init__(
        self,
        entity_service: EntityService,
        workflow_resolution_service: WorkflowResolutionService,
        workflow_submission_service: WorkflowSubmissionService
    ):
        ...

    async def submit_entity_for_approval(self, entity_id, user_id):
        # Generic orchestration
        # Works for CapEx, Procurement, Contracts, etc.
```

---

## 7. DATA INTEGRITY ISSUES

### 7.1 ❌ CRITICAL: No Foreign Key Constraints

**Problem:**
```sql
-- Missing constraints:
ALTER TABLE capex_proposals
ADD CONSTRAINT fk_proposal_workflow_run
FOREIGN KEY (workflow_run_id) REFERENCES workflow_runs(id)
ON DELETE SET NULL;

ALTER TABLE workflow_runs
ADD CONSTRAINT fk_workflow_run_definition
FOREIGN KEY (workflow_definition_id) REFERENCES workflow_definitions(id)
ON DELETE RESTRICT;
```

**Impact:**
- Orphaned proposals (workflow_run deleted)
- Orphaned workflow runs (definition deleted)
- Data integrity violations

---

### 7.2 ❌ HIGH: Race Condition in Step Run Creation

**File:** `workflow_submission_service.py:622-692`

**Problem:**
```python
# Service creates StepRuns:
for step in workflow_steps:
    step_run = StepRun(...)
    self.session.add(step_run)

# Temporal activity ALSO creates StepRuns:
await workflow.execute_activity("initialize_step_runs_activity", ...)
```

**Issue:**
- Duplicate step run creation
- Which one wins?
- Primary key violations possible

**Solution:**
```python
# EITHER service creates OR activity creates (not both)
# Prefer: Activity creates (closer to execution)
```

---

### 7.3 ❌ MEDIUM: Missing Unique Constraints

**Problem:**
```sql
-- No constraint preventing duplicate workflows:
-- User can submit same proposal twice if:
-- 1. Click submit
-- 2. Before FastAPI commits, click submit again
-- Result: 2 workflows for same proposal

-- Add:
CREATE UNIQUE INDEX idx_proposal_active_workflow
ON capex_proposals(id)
WHERE workflow_run_id IS NOT NULL AND status IN ('submitted', 'pending_approval');
```

---

## 8. SECURITY ISSUES

### 8.1 ❌ HIGH: Missing Authorization Checks in Activities

**File:** `workflow_persistence.py` (all activities)

**Problem:**
```python
@activity.defn
async def record_step_completed_activity(...):
    # NO authorization check
    # Anyone who can call this activity can complete ANY step
```

**Issue:**
- Activities bypass API authorization
- Temporal server is trusted (but should verify)
- Malicious workflow could complete steps

**Solution:**
```python
@activity.defn
async def record_step_completed_activity(
    workflow_run_id: UUID,
    step_id: str,
    completed_by: UUID,  # Add actor
    auth_token: str  # Add token
):
    # Verify token
    user = await verify_token(auth_token)

    # Check authorization
    if not await can_complete_step(user, workflow_run_id, step_id):
        raise UnauthorizedException()

    # Proceed
    ...
```

---

### 8.2 ❌ MEDIUM: Sensitive Data in Workflow Context

**File:** `workflow_submission_service.py:814-825`

**Problem:**
```python
entity_data = {
    "proposal_id": str(proposal.id),
    "amount": float(proposal.amount),  # Sensitive!
    "department_id": str(proposal.department_id),
    # All data passed to Temporal
}
```

**Issue:**
- Temporal stores workflow state
- Sensitive financial data in Temporal
- Compliance risk (SOX, GDPR)
- Should reference by ID, not include data

**Solution:**
```python
entity_data = {
    "proposal_id": str(proposal.id),  # Just ID
    "entity_type": "CapExProposal"
}

# Activities fetch data from database as needed
```

---

## 9. TESTING ISSUES

### 9.1 ❌ HIGH: No Integration Tests

**Problem:**
- Unit tests exist
- But no end-to-end tests for:
  - Proposal submission → Temporal start
  - Activity execution → DB updates
  - Workflow failure → Recovery

**Solution:**
```python
@pytest.mark.integration
async def test_proposal_submission_to_temporal():
    # Start Temporal test server
    # Create proposal
    # Submit proposal
    # Verify:
    #   - WorkflowRun created
    #   - StepRuns created
    #   - Temporal workflow started
    #   - Proposal status updated
    #   - No orphaned records
```

---

### 9.2 ❌ MEDIUM: No Failure Injection Tests

**Problem:**
- What if Temporal fails mid-workflow?
- What if database connection drops?
- What if activity times out?
- Not tested

**Solution:**
```python
@pytest.mark.chaos
async def test_temporal_failure_during_submission():
    with mock.patch('temporalio.client.Client.start_workflow') as mock_start:
        mock_start.side_effect = TemporalServerUnavailable()

        with pytest.raises(BusinessException):
            await service.submit_proposal(...)

        # Verify:
        # - No WorkflowRun created
        # - Proposal still in draft
        # - Transaction rolled back
```

---

## PRIORITY MATRIX

### 🔴 Critical (Fix Immediately)
1. Proposal commit before Temporal start (1.1)
2. Proposal status race condition (2.1)
3. Silent Temporal failure (3.1)
4. No foreign key constraints (7.1)

### 🟠 High (Fix Within Sprint)
5. Activity session management (1.2)
6. Workflow state inconsistency (2.2)
7. Activity retry without idempotency (3.2)
8. N+1 query in assignee resolution (4.1)
9. Missing distributed tracing (5.1)
10. Mixed responsibilities in activities (6.1)
11. Race condition in step run creation (7.2)
12. Missing authorization in activities (8.1)
13. No integration tests (9.1)

### 🟡 Medium (Fix Within Month)
14. Missing distributed transaction coordinator (1.3)
15. Missing workflow recovery state (2.3)
16. Missing compensation logic (3.3)
17. Large workflow definition in memory (4.2)
18. Missing workflow caching (4.3)
19. Insufficient metrics (5.2)
20. No workflow execution dashboard (5.3)
21. Temporal workflow too coupled to CapEx (6.2)
22. Missing generic application service (6.3)
23. Missing unique constraints (7.3)
24. Sensitive data in workflow context (8.2)
25. No failure injection tests (9.2)

---

## RECOMMENDED FIX ORDER

### Phase 1: Critical Stability (Week 1)
1. Fix transaction boundaries (1.1, 1.2)
2. Fix proposal status race (2.1)
3. Fail fast on Temporal errors (3.1)
4. Add foreign key constraints (7.1)

### Phase 2: Data Integrity (Week 2)
5. Add idempotency keys (3.2)
6. Fix step run duplication (7.2)
7. Add unique constraints (7.3)
8. Reconcile workflow state (2.2)

### Phase 3: Observability (Week 3)
9. Add distributed tracing (5.1)
10. Add metrics (5.2)
11. Add integration tests (9.1)
12. Failure injection tests (9.2)

### Phase 4: Architecture (Week 4)
13. Refactor activity responsibilities (6.1)
14. Add compensation logic (3.3)
15. Generic application service (6.3)
16. Decouple Temporal workflow (6.2)

### Phase 5: Performance (Week 5)
17. Fix N+1 queries (4.1)
18. Add workflow caching (4.3)
19. Optimize payload size (4.2)

### Phase 6: Security & Compliance (Week 6)
20. Add activity authorization (8.1)
21. Remove sensitive data from context (8.2)

---

## NEXT STEPS

1. **Review** this document with team
2. **Prioritize** fixes based on business impact
3. **Create** PRs for Phase 1 issues
4. **Document** temporary workarounds
5. **Monitor** production for these issues

---

## REFERENCES

- WORKFLOW_REFACTORING_PLAN.md
- TECH_DEBT.md
- Temporal Best Practices: https://docs.temporal.io/dev-guide/
- Saga Pattern: https://microservices.io/patterns/data/saga.html

