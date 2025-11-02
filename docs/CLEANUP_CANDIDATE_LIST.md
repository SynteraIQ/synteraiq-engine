# Documentation Cleanup Candidates

## Categories of Docs to Remove

### 1. Session/Progress Docs (Temporary)
These were created during development sessions and are no longer needed:

- SESSION_COMPLETE_OCT26.md
- TODAY_ACCOMPLISHMENTS.md
- TODAY_IMPLEMENTATION_PLAN.md
- TONIGHT_SUMMARY.md
- DAY_SUMMARY_OCT26.md
- WEEKEND_DELIVERY_FINAL_STATUS.md
- WEEKEND_PRODUCTION_CHECKLIST.md

**Reason**: One-time status updates, info now in git history

---

### 2. Review/Audit Docs (Completed)
These were created for code reviews that are now complete:

- ACTIVITY_ARCHITECTURE_REVIEW.md
- ALL_SERVICES_REVIEW.md
- AOP_REPOSITORY_REVIEW.md
- AOP_SERVICES_AUDIT.md
- APPROVAL_FLOW_RBAC_REVIEW.md
- APPROVAL_CHAINS_UI_REVIEW.md
- APPROVAL_THRESHOLDS_UI_REVIEW.md
- ARCHITECTURAL_REVIEW.md
- CODE_QUALITY_REVIEW.md
- ENTITY_REVIEW_SUMMARY.md
- ROUTER_CLEANUP_ANALYSIS.md
- SERVICE_LAYER_REVIEW.md

**Reason**: Reviews completed, changes implemented, info in git commits

---

### 3. Specific Feature Implementation Docs (Completed)
These guided specific implementations that are now done:

**AOP (Annual Operating Plan)**:
- AOP_CLEANUP_TODO.md
- AOP_CURRENCY_UNITS_DESIGN.md
- AOP_DETAIL_VIEW_INTEGRATION.md
- AOP_DUPLICATE_KEY_ISSUE.md
- AOP_FIELDS_COMPLETE_DISPLAY.md
- AOP_FINAL_REVIEW.md
- AOP_METHODS_TO_REMOVE.md
- AOP_PROJECT_SERVICE_VIOLATIONS.md
- AOP_ROUTER_CLEANUP_READY.md
- AOP_ROUTER_REFACTOR.md
- AOP_UPLOAD_SERVICE_REFACTOR_PLAN.md
- AOP_UPLOAD_SERVICE_REVIEW.md

**Approval System**:
- APPROVAL_MATRIX_COMPLETE.md
- APPROVAL_MATRIX_STEP2_REVIEW.md

**Budget**:
- BUDGET_ALLOCATION_AUTO_CREATION.md
- BUDGET_ALLOCATION_INITIALIZATION.md
- BUDGET_AVAILABILITY_ANALYSIS.md
- BUDGET_TRANSFER_REVIEW.md
- BUDGET_MODULE_IMPROVEMENTS.md

**Proposal**:
- PROPOSAL_FLOW_REVIEW.md
- PROPOSAL_IMMUTABILITY_LOCKING_STRATEGY.md
- PROPOSAL_SUBMISSION_UI_FLOW.md
- PROPOSAL_SUBMIT_SANITY_CHECK.md

**Cross Utilization**:
- CROSS_UTIL_*.md (15+ files)

**Reason**: Features completed, implementation details in code/git history

---

### 4. Redundant/Duplicate Docs

- ALL_ENHANCEMENTS_COMPLETE.md (summary of completed work)
- BACKEND_IMPLEMENTATION_COMPLETE.md (duplicates other docs)
- BACKEND_WEEKEND_DELIVERY_COMPLETE.md (session summary)
- COMPLETE_BUDGET_LIFECYCLE_IMPLEMENTATION.md (feature complete)
- COMPLETE_FEATURE_SUMMARY.md (redundant summary)
- COMPLETE_INTEGRATION_SUMMARY.md (redundant)
- CLEAN_ARCHITECTURE_REFACTOR_COMPLETE.md (completed)
- CLEAN_ARCHITECTURE_REFACTOR_SUMMARY.md (summary)

**Reason**: Information captured in other permanent docs or git history

---

### 5. Obsolete Planning Docs

- CRITICAL_NEXT_STEPS.md (outdated)
- PENDING_ENHANCEMENTS.md (outdated)
- POST_GO_TECHNICAL_DEBT.md (outdated)
- REFACTOR_ISSUES_TO_FIX.md (likely fixed)
- REMAINING_TODOS.md (outdated)
- REVISED_PRIORITY.md (outdated)
- WHATS_PENDING_WEEKEND.md (outdated)

**Reason**: Planning docs from old sessions, no longer current

---

### 6. Specific Issue/Bug Docs

- CROSS_UTIL_DUAL_APPROVAL_HIERARCHY.md (specific bug fix)
- AOP_DUPLICATE_KEY_ISSUE.md (bug fixed)
- BUSINESS_ROLE_FK_COMPLETE.md (implementation complete)

**Reason**: Issues resolved, fix details in git commits

---

## Keep These (Important Reference)

### Architecture (KEEP)
- architecture/ folder (all files)
- ARCHITECTURE_RULES.md

### Guides (KEEP)
- api/ folder (infinite scroll, filtering)
- Testing guides in devops/
- Setup guides

### Finance Module (KEEP)
- finance/capex/ folder
- Key reference docs

### Integration Specs (KEEP)
- specs/ folder
- AI integration patterns

---

## Recommended Action

**Delete**: 80+ temporary/obsolete docs  
**Keep**: ~40 permanent reference docs  
**Result**: Cleaner, easier to navigate docs folder

**Safe to delete**: All session summaries, review docs, completed implementation guides
**Risky to delete**: Architecture docs, setup guides, reference material

---

## Execution Plan

1. Move keeper docs to categorized folders
2. Delete obsolete docs
3. Create category READMEs
4. Commit cleanup

