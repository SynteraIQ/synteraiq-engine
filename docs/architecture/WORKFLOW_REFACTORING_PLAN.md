# Workflow Architecture Refactoring Plan

## Overview

Refactor CapEx workflow services to achieve:
1. **Clean separation of concerns** - Resolution service owns ALL business logic
2. **One workflow per proposal** - No workflow reuse, no lookup by name
3. **State transitions via callbacks** - Workflow services don't update entity states
4. **Thin orchestration** - Submission service just coordinates

## Current Problems

### 1. Dead Code
- `resolvers/capex_workflow_resolver.py` (274 lines) - NOT imported anywhere
- `resolvers/capex_approver_resolver.py` (146 lines) - NOT imported anywhere
- Duplicate implementations that were never integrated

### 2. Responsibility Confusion
**WorkflowSubmissionService does TOO MUCH:**
- Business logic for extracting approval levels (38 lines)
- Business logic for creating workflows (66 lines)
- Generates workflow names
- Creates WorkflowDefinition entities
- Has lazy initialization
- **Should be:** Thin orchestrator only

**CapExWorkflowResolutionService:**
- ✅ Has correct business logic (match matrix, resolve approvers, cross-util)
- ❌ Returns Dict instead of WorkflowDefinition entity
- **Should be:** Complete workflow creation, return entity

### 3. Workflow Reuse Confusion
- Currently tries to "find" workflows by hardcoded names
- Attempts to reuse workflow definitions
- **Should be:** One unique workflow per proposal

## Target Architecture

### Layer 1: Workflow Creation (What We're Refactoring)

```
┌────────────────────────────────────────────────────────────┐
│ Router (Presentation Layer)                                │
│  - HTTP concerns only                                      │
│  - Parameter validation                                    │
│  - Response formatting                                     │
└──────────────────────┬─────────────────────────────────────┘
                       │
                       ▼
┌────────────────────────────────────────────────────────────┐
│ WorkflowSubmissionService (THIN Orchestrator)              │
│                                                            │
│  Responsibilities:                                         │
│  1. Get proposal from ProposalService                      │
│  2. Call resolution service for workflow definition        │
│  3. Create WorkflowRun entity                              │
│  4. Create StepRun entities                                │
│  5. Link proposal.workflow_run_id (NO status change)       │
│  6. Start Temporal workflow                                │
│                                                            │
│  Does NOT:                                                 │
│  ❌ Match approval matrix                                  │
│  ❌ Resolve approvers                                      │
│  ❌ Check budget/cross-util                                │
│  ❌ Update proposal status                                 │
│  ❌ Update budget allocations                              │
│  ❌ Lock proposal                                          │
└──────────────────────┬─────────────────────────────────────┘
                       │
                       ▼
┌────────────────────────────────────────────────────────────┐
│ CapExWorkflowResolutionService (HEAVY Business Logic)      │
│                                                            │
│  Responsibilities:                                         │
│  1. Match approval matrix (amount, category, dept, etc.)   │
│  2. Resolve approvers for each level                       │
│  3. Check budget availability                              │
│  4. Inject cross-utilization steps (internal/external)     │
│  5. Generate complete workflow definition dict             │
│  6. CREATE WorkflowDefinition entity                       │
│  7. Add to session (but don't commit - FastAPI does that)  │
│  8. RETURN WorkflowDefinition entity (ready to use)        │
│                                                            │
│  Does NOT:                                                 │
│  ❌ Update proposal status                                 │
│  ❌ Update budget allocations                              │
│  ❌ Lock proposal                                          │
│  ❌ Create WorkflowRun                                     │
│  ❌ Create StepRuns                                        │
└────────────────────────────────────────────────────────────┘
```

### Layer 2: Workflow Execution (Already Correct ✅)

```
┌────────────────────────────────────────────────────────────┐
│ DefinitionExecutorWorkflow (Temporal)                      │
│  - Execute steps sequentially                              │
│  - Wait for approvals                                      │
│  - Handle timeouts                                         │
│  - Call activities for business logic                      │
│  ❌ Does NOT update entities directly                      │
└────────────────────────────────────────────────────────────┘
```

### Layer 3: Entity State Transitions (Already Correct ✅)

```
┌────────────────────────────────────────────────────────────┐
│ Temporal Activities (Callback Pattern)                     │
│                                                            │
│  📌 record_step_started_activity()                         │
│     └─> _update_proposal_on_first_step_start()            │
│         └─> proposal.status = 'pending_approval'          │
│         └─> proposal.is_locked = True                     │
│                                                            │
│  📌 handle_approval_decision_activity()                    │
│     └─> _handle_capex_proposal_approval()                 │
│         └─> CapExProposalService.process_approval()       │
│         └─> CapExBudgetService.move_to_actuals()          │
│                                                            │
│  📌 update_entity_status_activity()                        │
│     └─> _update_proposal_status()                         │
│         └─> proposal.status = 'approved'/'rejected'       │
│         └─> CapExBudgetService.allocate_or_release()      │
│                                                            │
│  📌 handle_rejection_activity()                            │
│     └─> CapExProposalService.mark_rejected()              │
│     └─> CapExBudgetService.release_reserved()             │
└────────────────────────────────────────────────────────────┘
```

## Separation of Concerns

### Workflow Services (Layer 1)
**What they DO:**
- ✅ Create workflow infrastructure (definitions, runs, steps)
- ✅ Generate workflow configurations based on business rules
- ✅ Start Temporal workflows

**What they DON'T DO:**
- ❌ Update proposal status
- ❌ Update budget allocations
- ❌ Lock/unlock entities
- ❌ Send notifications
- ❌ Execute business state transitions

### Activities (Layer 3)
**What they DO:**
- ✅ Update entity states (proposal status, locks)
- ✅ Execute budget movements
- ✅ Send notifications
- ✅ Call domain services for business logic

**When they're called:**
- `record_step_started` → proposal status to 'pending_approval'
- `handle_approval_decision` → move budget, update proposal
- `update_entity_status` → final proposal status

## State Transition Flow

```
User Submits Proposal
         ↓
WorkflowSubmissionService.submit_proposal_to_workflow()
├─> CapExWorkflowResolutionService.create_workflow_definition_for_proposal()
│   ├─> Match approval matrix
│   ├─> Resolve approvers
│   ├─> Check cross-util
│   ├─> Generate workflow definition dict
│   └─> CREATE WorkflowDefinition entity
├─> Create WorkflowRun
├─> Create StepRuns
├─> Link proposal.workflow_run_id
├─> proposal.status = 'draft' ← STAYS DRAFT
├─> proposal.is_locked = False ← STAYS UNLOCKED
└─> Start Temporal workflow
         ↓
         ↓ (Workflow execution starts)
         ↓
Temporal: First step starts
         ↓
Activity: record_step_started()
├─> _update_proposal_on_first_step_start() ← CALLBACK
├─> proposal.status = 'pending_approval' ← STATE CHANGE #1
└─> proposal.is_locked = True ← STATE CHANGE #2
         ↓
         ↓ (Wait for approval)
         ↓
User approves
         ↓
Activity: handle_approval_decision()
├─> CapExProposalService.process_approval() ← CALLBACK
├─> CapExBudgetService.move_reserved_to_actuals() ← CALLBACK
└─> Send notification
         ↓
         ↓ (All steps complete)
         ↓
Temporal: Workflow completes
         ↓
Activity: update_entity_status()
├─> CapExProposalService.mark_approved() ← CALLBACK
├─> proposal.status = 'approved' ← STATE CHANGE #3
└─> Final notifications
```

## Refactoring Breakdown (Small PRs)

### PR #1: Documentation & Preparation ✅ (This document)
**Files:**
- `docs/architecture/WORKFLOW_REFACTORING_PLAN.md` (new)
- `docs/architecture/WORKFLOW_REFACTORING_PR_CHECKLIST.md` (new)

**No code changes**
**Status:** In Progress

---

### PR #2: Add New Method to Resolution Service
**Goal:** Add complete workflow creation method without breaking existing code

**Files Changed:**
- `capex_workflow_resolution_service.py`

**Changes:**
```python
# Add new method (existing resolve_workflow_for_proposal stays untouched):
async def create_workflow_definition_for_proposal(
    self,
    proposal: CapExProposal,
    account_id: UUID,
    workspace_id: UUID,
    current_user_id: UUID
) -> WorkflowDefinition:
    """
    Complete workflow creation - returns WorkflowDefinition entity.

    Calls existing resolve_workflow_for_proposal() internally,
    then wraps result in WorkflowDefinition entity.
    """
    # 1. Call existing method
    workflow_dict = await self.resolve_workflow_for_proposal(proposal)

    # 2. Generate dynamic name
    matrix_name = workflow_dict.get('matched_matrix_name', 'Unknown')
    workflow_name = f"WF_{proposal.category.upper()}_{proposal.id.hex[:8]}_{matrix_name[:20].replace(' ', '_')}"

    # 3. Create entity
    workflow_def = WorkflowDefinition(
        id=uuid4(),
        account_id=account_id,
        workspace_id=workspace_id,
        name=workflow_name,
        description=workflow_dict.get('description', f"Auto-generated workflow (Matrix: {matrix_name})"),
        workflow_type="capex_approval",
        definition=workflow_dict,
        is_active=True,
        created_by=current_user_id,
        updated_by=current_user_id
    )

    self.session.add(workflow_def)
    # NO commit - FastAPI handles

    return workflow_def
```

**Testing:**
- ✅ Unit test new method
- ✅ Integration test: create workflow definition
- ✅ Verify entity is added to session
- ✅ Verify no existing functionality broken

**Rollback Plan:**
- Simple: Remove new method

---

### PR #3: Inject Resolution Service (No Lazy Init)
**Goal:** Use proper dependency injection instead of lazy initialization

**Files Changed:**
- `workflow_submission_service.py` (__init__ only)

**Changes:**
```python
class WorkflowSubmissionService(BaseService):
    def __init__(
        self,
        session: AsyncSession,
        resolution_service: 'CapExWorkflowResolutionService'  # Required, not Optional
    ):
        super().__init__(session)
        self._resolution_service = resolution_service  # No lazy init
```

**Update All Callers:**
- Router: Create resolution_service, inject it
- Tests: Update to inject mock service

**Testing:**
- ✅ All existing tests pass
- ✅ Router integration test works
- ✅ No lazy initialization warnings

**Rollback Plan:**
- Revert __init__ signature
- Revert caller updates

---

### PR #4: Switch Submission Service to Use New Method
**Goal:** Use new resolution service method, keeping fallback for safety

**Files Changed:**
- `workflow_submission_service.py`

**Changes:**
```python
async def _get_or_create_workflow_definition(
    self,
    proposal: CapExProposal,
    workspace_id: Optional[UUID],
    account_id: UUID,
    current_user_id: UUID
) -> WorkflowDefinition:
    """Use resolution service (new method with fallback)."""

    logger.info(f"Getting workflow definition for proposal {proposal.id}")

    # Use new method with try-except fallback
    try:
        return await self._resolution_service.create_workflow_definition_for_proposal(
            proposal=proposal,
            account_id=account_id,
            workspace_id=workspace_id,
            current_user_id=current_user_id
        )
    except Exception as e:
        logger.warning(f"New method failed, using fallback: {e}")
        # Fallback to old logic (for safety during transition)
        return await self._create_workflow_from_approval_matrix(
            account_id=account_id,
            workspace_id=workspace_id,
            proposal=proposal,
            current_user_id=current_user_id
        )
```

**Testing:**
- ✅ End-to-end: Submit proposal
- ✅ Verify workflow created correctly
- ✅ Verify fallback works if new method fails
- ✅ Monitor logs for fallback usage

**Rollback Plan:**
- Remove try-except
- Revert to direct fallback call

---

### PR #5: Remove Old Logic from Submission Service
**Goal:** Clean up after successful transition

**Files Changed:**
- `workflow_submission_service.py`

**Changes:**
- Remove `_create_workflow_from_approval_matrix()` method (66 lines)
- Remove `_extract_approval_levels_from_workflow()` method (38 lines)
- Remove fallback try-except from PR #4
- Simplify `_get_or_create_workflow_definition()` to direct call

**Before:**
```python
async def _get_or_create_workflow_definition(...):
    try:
        return await self._resolution_service.create_workflow_definition_for_proposal(...)
    except Exception as e:
        logger.warning(f"Fallback: {e}")
        return await self._create_workflow_from_approval_matrix(...)
```

**After:**
```python
async def _get_or_create_workflow_definition(
    self,
    proposal: CapExProposal,
    workspace_id: Optional[UUID],
    account_id: UUID,
    current_user_id: UUID
) -> WorkflowDefinition:
    """Get workflow definition from resolution service."""
    return await self._resolution_service.create_workflow_definition_for_proposal(
        proposal=proposal,
        account_id=account_id,
        workspace_id=workspace_id,
        current_user_id=current_user_id
    )
```

**Testing:**
- ✅ All integration tests pass
- ✅ End-to-end workflow submission works
- ✅ No fallback warnings in logs

**Rollback Plan:**
- Revert entire PR
- Restore old methods

---

### PR #6: Delete Dead Code (Resolvers)
**Goal:** Remove unused resolver implementations

**Files Deleted:**
- `core_platform/services/finance/capex/workflow/resolvers/capex_workflow_resolver.py`
- `core_platform/services/finance/capex/workflow/resolvers/capex_approver_resolver.py`
- `core_platform/services/finance/capex/workflow/resolvers/__init__.py`
- `core_platform/services/finance/capex/workflow/resolvers/` (entire folder)

**Changes:**
```bash
rm -rf core_platform/services/finance/capex/workflow/resolvers/
```

**Verification:**
```bash
# Verify no imports of deleted files:
grep -r "from.*capex_workflow_resolver" .
grep -r "from.*capex_approver_resolver" .
grep -r "CapExWorkflowResolver" .
grep -r "CapExApproverResolver" .
# Should return NO results
```

**Testing:**
- ✅ All tests still pass
- ✅ No import errors
- ✅ Application starts successfully

**Rollback Plan:**
- Restore files from git

---

### PR #7: Final Cleanup & Documentation
**Goal:** Update comments, docstrings, and inline documentation

**Files Changed:**
- `workflow_submission_service.py` (comments/docstrings only)
- `capex_workflow_resolution_service.py` (comments/docstrings only)
- `__init__.py` files (update exports)

**Changes:**
- Update docstrings to reflect new architecture
- Remove outdated comments
- Add architecture references to key methods
- Update module-level documentation

**Testing:**
- ✅ Documentation builds correctly
- ✅ No code logic changes
- ✅ All tests pass

**Rollback Plan:**
- Revert docstring changes (low risk)

---

## Success Criteria

After all PRs are merged:

### Functionality
- ✅ Proposals can be submitted successfully
- ✅ Workflows are created dynamically per proposal
- ✅ Approvers are resolved correctly
- ✅ Cross-utilization works
- ✅ State transitions happen at correct times
- ✅ Budget movements occur correctly

### Architecture
- ✅ WorkflowSubmissionService is < 500 lines (from 993)
- ✅ No business logic in submission service
- ✅ All business logic in resolution service
- ✅ No dead code
- ✅ Clean dependency injection
- ✅ One workflow per proposal

### Code Quality
- ✅ All tests pass
- ✅ No linting errors
- ✅ Clear separation of concerns
- ✅ Well-documented
- ✅ Easy to understand and maintain

## Rollback Strategy

Each PR is designed to be independently reversible:
- **PR #1:** No code changes (documentation only)
- **PR #2:** Add new method (doesn't affect existing code)
- **PR #3:** Change injection (simple revert)
- **PR #4:** Switch with fallback (fallback provides safety)
- **PR #5:** Remove old code (after successful transition)
- **PR #6:** Delete dead code (can restore from git)
- **PR #7:** Documentation only (low risk)

If issues arise at any stage:
1. Identify problematic PR
2. Revert that PR only
3. Fix issues
4. Re-submit PR
5. Continue with remaining PRs

## Timeline

**Estimated:** 1-2 days (with testing between each PR)

- PR #1: 1 hour (documentation)
- PR #2: 2 hours (new method + tests)
- PR #3: 1 hour (injection + update callers)
- PR #4: 1 hour (switch with fallback)
- **Testing & Monitoring:** 4-8 hours (run in staging/production)
- PR #5: 1 hour (cleanup after successful monitoring)
- PR #6: 30 mins (delete dead code)
- PR #7: 1 hour (documentation updates)

**Critical:** Allow time for testing between PRs #4 and #5.

## References

- Workflow execution: `flow/temporal/workflows/definition_executor_workflow.py`
- Activity callbacks: `flow/temporal/activities/workflow_persistence.py`
- Entity updates: `flow/temporal/activities/entity_updates.py`
- Approval decisions: `flow/temporal/activities/decision_handler.py`

