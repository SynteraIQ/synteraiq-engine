# Workflow Refactoring PR Checklist

Track progress of workflow architecture refactoring.

**Reference:** `WORKFLOW_REFACTORING_PLAN.md`

---

## PR #1: Documentation & Preparation ✅

**Status:** 🟢 Complete
**Date:** 2025-11-04
**Branch:** `refactor/workflow-docs`

### Files
- [x] `docs/architecture/WORKFLOW_REFACTORING_PLAN.md`
- [x] `docs/architecture/WORKFLOW_REFACTORING_PR_CHECKLIST.md`

### Checklist
- [x] Documentation written
- [x] Plan reviewed
- [ ] PR approved
- [ ] Merged to main

---

## PR #2: Add New Method to Resolution Service

**Status:** ⚪ Not Started
**Date:** TBD
**Branch:** `refactor/workflow-resolution-create-method`

### Files
- [ ] `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

### Changes
- [ ] Add `create_workflow_definition_for_proposal()` method
- [ ] Method calls existing `resolve_workflow_for_proposal()` internally
- [ ] Generates dynamic workflow name
- [ ] Creates WorkflowDefinition entity
- [ ] Adds to session (no commit)
- [ ] Returns WorkflowDefinition

### Testing
- [ ] Unit test: New method creates entity correctly
- [ ] Unit test: Dynamic name generation
- [ ] Integration test: Entity added to session
- [ ] Integration test: No commit occurs
- [ ] Verify existing functionality untouched
- [ ] All existing tests still pass

### Review Checklist
- [ ] Code follows clean architecture principles
- [ ] No business logic in wrong layer
- [ ] Docstrings clear and accurate
- [ ] Error handling appropriate
- [ ] Logging added
- [ ] No breaking changes

### Rollback Plan
- Remove new method
- Simple revert if issues

**Notes:**
```
# Key code to add:
async def create_workflow_definition_for_proposal(
    self,
    proposal: CapExProposal,
    account_id: UUID,
    workspace_id: UUID,
    current_user_id: UUID
) -> WorkflowDefinition:
    # Use existing logic + wrap in entity
```

---

## PR #3: Inject Resolution Service (No Lazy Init)

**Status:** ⚪ Not Started
**Date:** TBD
**Branch:** `refactor/workflow-inject-resolution-service`

**Depends On:** PR #2

### Files
- [ ] `core_platform/services/finance/capex/workflow/workflow_submission_service.py`
- [ ] `api_gateway/routers/finance/capex/proposal.py` (caller update)
- [ ] Test files (update mocks)

### Changes
- [ ] Change `__init__` to require `resolution_service` (not Optional)
- [ ] Remove lazy initialization logic
- [ ] Update all callers to inject service
- [ ] Update tests to inject mock service

### Testing
- [ ] All existing tests pass with injection
- [ ] Router integration test works
- [ ] No lazy initialization code executed
- [ ] Service creation verified in router

### Review Checklist
- [ ] Dependency injection proper
- [ ] No lazy initialization remaining
- [ ] All callers updated
- [ ] Tests updated correctly
- [ ] No breaking changes for other modules

### Rollback Plan
- Revert __init__ signature
- Revert caller updates
- Simple revert

**Notes:**
```python
# Before:
def __init__(self, session, resolution_service: Optional[...] = None):
    if self._resolution_service is None:
        # Lazy init...

# After:
def __init__(self, session, resolution_service: 'CapExWorkflowResolutionService'):
    self._resolution_service = resolution_service
```

---

## PR #4: Switch Submission Service to Use New Method

**Status:** ⚪ Not Started
**Date:** TBD
**Branch:** `refactor/workflow-use-new-resolution-method`

**Depends On:** PR #3

### Files
- [ ] `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

### Changes
- [ ] Update `_get_or_create_workflow_definition()` to call new method
- [ ] Add try-except with fallback to old logic (safety)
- [ ] Add logging for fallback usage
- [ ] Keep old method temporarily (for fallback)

### Testing
- [ ] End-to-end: Submit proposal successfully
- [ ] Verify workflow created via new method
- [ ] Test fallback works (mock failure in new method)
- [ ] Verify no fallback warnings in normal operation
- [ ] Integration tests pass
- [ ] Staging environment test

### Monitoring (After Deploy)
- [ ] Monitor logs for fallback warnings
- [ ] Verify all workflows use new method
- [ ] Check for any errors
- [ ] Confirm proposal submissions succeed
- [ ] **Run for 24-48 hours before PR #5**

### Review Checklist
- [ ] Fallback logic correct
- [ ] Error handling comprehensive
- [ ] Logging clear
- [ ] No breaking changes
- [ ] Monitoring plan in place

### Rollback Plan
- Remove try-except
- Direct call to old method
- Simple revert

**Notes:**
```python
# Add fallback for safety during transition:
try:
    return await self._resolution_service.create_workflow_definition_for_proposal(...)
except Exception as e:
    logger.warning(f"Fallback to old method: {e}")
    return await self._create_workflow_from_approval_matrix(...)
```

**⚠️ CRITICAL:** Monitor production for 24-48 hours before proceeding to PR #5

---

## PR #5: Remove Old Logic from Submission Service

**Status:** ⚪ Not Started
**Date:** TBD
**Branch:** `refactor/workflow-remove-old-logic`

**Depends On:** PR #4 + 24-48 hour monitoring

**⚠️ Prerequisites:**
- [ ] PR #4 deployed to production
- [ ] 24-48 hours of successful monitoring
- [ ] ZERO fallback warnings in logs
- [ ] All proposal submissions successful
- [ ] Team approval to proceed

### Files
- [ ] `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

### Changes
- [ ] Remove `_create_workflow_from_approval_matrix()` method (~66 lines)
- [ ] Remove `_extract_approval_levels_from_workflow()` method (~38 lines)
- [ ] Remove try-except fallback from `_get_or_create_workflow_definition()`
- [ ] Simplify to direct call

### Testing
- [ ] All unit tests pass
- [ ] All integration tests pass
- [ ] End-to-end workflow submission works
- [ ] No missing method errors
- [ ] Code coverage maintained

### Review Checklist
- [ ] Old methods completely removed
- [ ] No references to old methods
- [ ] Simplified code is correct
- [ ] All tests updated
- [ ] Documentation accurate

### Rollback Plan
- Full PR revert
- Restore old methods
- Restore fallback logic

**Notes:**
Expected line reduction: ~100 lines
WorkflowSubmissionService: 993 → ~890 lines

---

## PR #6: Delete Dead Code (Resolvers)

**Status:** ⚪ Not Started
**Date:** TBD
**Branch:** `refactor/workflow-delete-resolvers`

**Depends On:** PR #5

### Files Deleted
- [ ] `core_platform/services/finance/capex/workflow/resolvers/capex_workflow_resolver.py`
- [ ] `core_platform/services/finance/capex/workflow/resolvers/capex_approver_resolver.py`
- [ ] `core_platform/services/finance/capex/workflow/resolvers/__init__.py`
- [ ] `core_platform/services/finance/capex/workflow/resolvers/` (entire folder)

### Verification Commands
```bash
# Verify no imports of deleted files:
grep -r "from.*capex_workflow_resolver" core_platform/
grep -r "from.*capex_approver_resolver" core_platform/
grep -r "CapExWorkflowResolver" core_platform/
grep -r "CapExApproverResolver" core_platform/
# All should return: No results
```

### Testing
- [ ] Run verification commands (no results)
- [ ] All tests pass
- [ ] No import errors
- [ ] Application starts successfully
- [ ] Linting passes

### Review Checklist
- [ ] Verified no usage of deleted files
- [ ] All tests pass
- [ ] No breaking changes
- [ ] Git history preserved (not force delete)

### Rollback Plan
- Restore files from git
- Simple: `git checkout main -- core_platform/services/finance/capex/workflow/resolvers/`

**Notes:**
Line reduction: ~420 lines of dead code removed

---

## PR #7: Final Cleanup & Documentation

**Status:** ⚪ Not Started
**Date:** TBD
**Branch:** `refactor/workflow-final-cleanup`

**Depends On:** PR #6

### Files
- [ ] `core_platform/services/finance/capex/workflow/workflow_submission_service.py`
- [ ] `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
- [ ] `core_platform/services/finance/capex/workflow/__init__.py`
- [ ] Related test files (docstrings)

### Changes (Documentation Only)
- [ ] Update all docstrings to reflect new architecture
- [ ] Remove outdated comments
- [ ] Add architecture references
- [ ] Update module-level documentation
- [ ] Update __init__.py exports and comments
- [ ] Add inline comments for complex sections

### Testing
- [ ] Documentation builds correctly
- [ ] No code logic changes
- [ ] All tests still pass
- [ ] Linting passes

### Review Checklist
- [ ] Docstrings clear and accurate
- [ ] Architecture references correct
- [ ] No outdated comments
- [ ] Module docs updated
- [ ] Examples accurate

### Rollback Plan
- Simple revert (low risk, docs only)

**Notes:**
Final state:
- WorkflowSubmissionService: ~500 lines (from 993)
- Clean separation of concerns
- Well documented

---

## Summary Statistics

### Code Reduction
| Component | Before | After | Reduction |
|-----------|--------|-------|-----------|
| WorkflowSubmissionService | 993 lines | ~500 lines | **-493 lines (-50%)** |
| Dead resolvers | 420 lines | 0 lines | **-420 lines (-100%)** |
| **Total** | 1413 lines | 500 lines | **-913 lines (-65%)** |

### Responsibilities Clarified
| Service | Before | After |
|---------|--------|-------|
| WorkflowSubmissionService | Orchestration + Business Logic | **Orchestration Only** |
| CapExWorkflowResolutionService | Business Logic (returns Dict) | **Business Logic (returns Entity)** |
| Resolvers | Duplicate, unused | **Deleted** |

---

## Overall Progress

- [x] **PR #1:** Documentation ✅
- [ ] **PR #2:** Add new method (⏳ Next)
- [ ] **PR #3:** Inject service
- [ ] **PR #4:** Switch to new method
- [ ] **PR #5:** Remove old logic
- [ ] **PR #6:** Delete dead code
- [ ] **PR #7:** Final cleanup

**Current Status:** 🟡 PR #1 Complete, Ready for PR #2

---

## Success Criteria (Final Verification)

After all PRs merged:

### ✅ Functionality
- [ ] Proposals submit successfully
- [ ] Workflows created dynamically per proposal
- [ ] Approvers resolved correctly
- [ ] Cross-utilization works
- [ ] State transitions at correct times
- [ ] Budget movements correct

### ✅ Architecture
- [ ] WorkflowSubmissionService < 500 lines
- [ ] No business logic in submission service
- [ ] All business logic in resolution service
- [ ] No dead code
- [ ] Clean dependency injection
- [ ] One workflow per proposal

### ✅ Code Quality
- [ ] All tests pass
- [ ] No linting errors
- [ ] Clear separation of concerns
- [ ] Well-documented
- [ ] Easy to understand and maintain

---

## Notes & Decisions

**Date:** 2025-11-04
**Decision:** Break refactoring into 7 small PRs for reviewability and safety

**Key Insight:** State transitions must stay in activity callbacks (Layer 3), not in workflow services (Layer 1)

**Timeline:** ~1-2 days with testing between each PR

