# Master Implementation Plan - CapEx Cross-Utilization

**Date:** October 29, 2024  
**Goal:** Production-ready CapEx with complete cross-utilization  
**Approach:** Clean implementation, small PRs, proper review

---

## 🎯 Complete Feature Set

### Core Capabilities:
1. ✅ Proposal creation with budget checking
2. ✅ Internal cross-utilization (same department)
3. ✅ External cross-utilization (cross-department)
4. ✅ Dynamic multi-HOD approval workflow
5. ✅ Dual approval hierarchy (cross-util + proposal)
6. ✅ Budget reservation and tracking
7. ✅ Complete audit trail for AOP visibility
8. ✅ Proposal immutability via locking

---

## 📚 Design Documentation (Complete)

| Document | Purpose | Status |
|----------|---------|--------|
| ENTITY_REVIEW_SUMMARY.md | All 14 entities reviewed | ✅ Done |
| CROSS_UTIL_ENTITIES_AND_BUDGET_TRACKING.md | Budget tracking design | ✅ Done |
| CROSS_UTIL_APPROVAL_MATRIX_DESIGN.md | Approval matrix integration | ✅ Done |
| PROPOSAL_IMMUTABILITY_LOCKING_STRATEGY.md | Locking & immutability | ✅ Done |
| CAPEX_AUDIT_TRAIL_DESIGN.md | Complete audit trail | ✅ Done |
| CROSS_UTIL_COMPLETE_WITH_INITIATOR_HOD.md | Complete flow with HOD first | ✅ Done |
| DYNAMIC_DONOR_HOD_APPROVAL.md | Dynamic step injection | ✅ Done |
| WORKFLOW_SKELETON_AND_EVOLUTION.md | Dry run & placeholders | ✅ Done |

---

## 🗄️ Complete Entity Architecture

### 14 Total Entities:

#### Core Proposal (3):
1. ✅ CapExProposal (update: relationship, locking)
2. ✅ CapExAttachment (no changes)
3. ⚠️ CapExApprovalHistory (enhance)

#### AOP Budget (3):
4. ✅ AOPProject (no changes)
5. ✅ AOPProjectYear (no changes)
6. ✅ AOPUploadHistory (no changes)

#### Budget Tracking (3):
7. ⚠️ BudgetAllocation (add: reserved field)
8. ❌ BudgetReservation (NEW)
9. ❌ BudgetTransaction (NEW - deprecated, use CapExBudgetMovement)

#### Cross-Utilization (2):
10. ⚠️ CrossUtilizationRequest (add: initiator HOD, total_reserved)
11. ⚠️ CrossUtilizationAllocation (add: donor HOD, versioning, dept_id)

#### Approval Configuration (2):
12. ✅ ApprovalMatrix (no changes)
13. ⚠️ ApprovalMatrixLevel (add: applies_to, cross_util thresholds)

#### Audit Trail (3 NEW):
14. ❌ CapExAuditLog (NEW - comprehensive)
15. ❌ CapExBudgetMovement (NEW - budget specific)
16. ❌ CapExCrossUtilHistory (NEW - cross-util specific)

---

## 📋 PR Breakdown

### PR #1: Core Entity Updates (4 hours)
**Branch:** `feature/cross-util-entity-updates`

**Files to Modify:**
```
core_platform/entities/finance/budget_allocation.py
├── Add: reserved field (Numeric(20,2))
└── Update: available_budget property

core_platform/entities/finance/cross_utilization_request.py
├── Add: total_reserved (Numeric(20,2))
├── Add: approved_by_initiator_hod (UUID)
├── Add: approved_by_initiator_hod_at (DateTime)
└── Add: initiator_hod_notes (Text)

core_platform/entities/finance/cross_utilization_allocation.py
├── Add: donor_department_id (UUID)
├── Add: version (Integer)
├── Add: superseded_by (UUID)
├── Add: is_current (Boolean)
├── Add: allocated_by_role (String)
├── Add: modification_reason (Text)
├── Add: approved_by_donor_hod (UUID)
├── Add: approved_by_donor_hod_at (DateTime)
└── Add: donor_hod_notes (Text)

core_platform/entities/finance/capex/capex_proposal.py
├── Update: __allowed_when_locked__ list
└── Add: cross_util_request relationship (viewonly)

alembic/versions/XXXXX_cross_util_core_updates.py
└── Migration for all above changes
```

**Tests:**
- Entity field validations
- Relationship loading
- Locking behavior

**Review Checklist:**
- [ ] All fields have proper types
- [ ] Foreign keys correct
- [ ] Indexes added
- [ ] Comments clear
- [ ] Migration tested

---

### PR #2: Approval Matrix Enhancement (2 hours)
**Branch:** `feature/approval-matrix-cross-util`

**Files to Modify:**
```
core_platform/entities/finance/capex/approval_matrix.py
└── ApprovalMatrixLevel:
    ├── Add: applies_to (String) = "both"
    ├── Add: cross_util_min_amount (Numeric, nullable)
    └── Add: cross_util_max_amount (Numeric, nullable)

core_platform/services/finance/capex/approval_matrix_service.py
└── Update: get_approval_chain_for_amount()
    └── Add: approval_type parameter ("proposal" | "cross_util")

alembic/versions/XXXXX_approval_matrix_cross_util.py
└── Migration for approval matrix changes
```

**Tests:**
- Query with approval_type="proposal"
- Query with approval_type="cross_util"
- Different thresholds for cross-util
- applies_to filtering

**Review Checklist:**
- [ ] Backward compatible (default "both")
- [ ] Query logic correct
- [ ] Performance impact minimal

---

### PR #3: Budget Tracking Entities (3 hours)
**Branch:** `feature/budget-tracking-tables`

**Files to Create:**
```
core_platform/entities/finance/budget_reservation.py
└── BudgetReservation (NEW)

core_platform/entities/finance/capex/budget_movement.py
└── CapExBudgetMovement (NEW)

alembic/versions/XXXXX_budget_tracking_tables.py
└── Create tables with indexes
```

**Tests:**
- Create/read reservations
- Budget movement tracking
- Query performance

**Review Checklist:**
- [ ] Proper constraints
- [ ] Indexes for performance
- [ ] Relationships working

---

### PR #4: Audit Trail Entities (3 hours)
**Branch:** `feature/capex-audit-trail`

**Files to Create:**
```
core_platform/entities/finance/capex/audit_log.py
└── CapExAuditLog (NEW)

core_platform/entities/finance/capex/cross_util_history.py
└── CapExCrossUtilHistory (NEW)

core_platform/entities/finance/capex/capex_approval_history.py
└── Enhance existing entity

alembic/versions/XXXXX_capex_audit_trail.py
└── Create audit tables
```

**Tests:**
- Immutability (no updates/deletes)
- Query performance
- Timeline generation

**Review Checklist:**
- [ ] All events covered
- [ ] Immutable design
- [ ] Indexes for queries

---

### PR #5: Budget Tracking Service (4 hours)
**Branch:** `feature/budget-tracking-service`

**Files to Create:**
```
core_platform/services/finance/budget_tracking_service.py
└── BudgetTrackingService (NEW)
    ├── reserve_budget()
    ├── release_reservation()
    ├── convert_reservation_to_allocation()
    ├── transfer_budget()
    └── get_budget_status()

tests/services/finance/test_budget_tracking_service.py
└── Comprehensive tests
```

**Tests:**
- Reserve budget
- Release reservation
- Convert to allocation
- Transfer between departments
- Concurrent operations
- Insufficient budget handling

**Review Checklist:**
- [ ] Atomic operations
- [ ] Proper locking
- [ ] Audit trail created
- [ ] Error handling

---

### PR #6: Audit Service (2 hours)
**Branch:** `feature/capex-audit-service`

**Files to Create:**
```
core_platform/services/finance/capex/audit_service.py
└── CapExAuditService (NEW)
    ├── log_proposal_created()
    ├── log_field_change()
    ├── log_status_change()
    ├── log_budget_movement()
    ├── log_cross_util_event()
    ├── get_proposal_timeline()
    ├── get_budget_trail()
    └── get_aop_summary()

tests/services/finance/capex/test_audit_service.py
└── Tests
```

**Review Checklist:**
- [ ] All events logged
- [ ] Performance acceptable
- [ ] Query helpers work

---

### PR #7: Workflow Resolution Updates (4 hours)
**Branch:** `feature/workflow-dynamic-injection`

**Files to Modify:**
```
core_platform/services/finance/capex/workflow_resolution_service.py
├── Add: Initiator HOD step
├── Add: Placeholder step
├── Add: Dual approval chain generation
└── Add: Dynamic step injection

core_platform/services/finance/cross_utilization_service.py
├── Update: allocate_from_projects()
│   ├── Identify donor departments
│   ├── Remove placeholder
│   ├── Inject donor HOD steps
│   ├── Inject cross-util senior steps
│   └── Renumber subsequent steps
├── Add: mark_department_allocations_approved()
└── Add: handle_donor_hod_rejection()

tests/services/finance/capex/test_workflow_resolution.py
└── Tests for dynamic injection
```

**Review Checklist:**
- [ ] Placeholder creation
- [ ] Dynamic injection works
- [ ] Sequence renumbering correct
- [ ] Approval matrix queried properly

---

### PR #8: API Endpoints (3 hours)
**Branch:** `feature/cross-util-api-endpoints`

**Files to Modify:**
```
api_gateway/routers/finance/capex/proposal.py
├── Update: submit_proposal() - auto-lock
├── Update: Cross-util request creation
└── Add: Audit logging calls

api_gateway/routers/finance/capex/workflow.py
├── Add: POST /workflow/steps/{id}/approve-initiator-hod
├── Add: POST /workflow/steps/{id}/approve-donor-allocation
├── Add: POST /workflow/steps/{id}/reject-donor-allocation
└── Add: GET /workflow/{id}/audit-trail

api_gateway/routers/finance/capex/cross_utilization.py
├── Update: allocate_from_projects endpoint
└── Add: GET /cross-utilization/{id}/history
```

**Review Checklist:**
- [ ] Permissions checked
- [ ] Error handling
- [ ] Audit logging
- [ ] Response format consistent

---

### PR #9: Frontend - Placeholder & Locking (3 hours)
**Branch:** `feature/frontend-workflow-placeholder`

**Files to Modify:**
```
apps/admin/src/features/workflow/ui/PlaceholderStepCard.tsx (NEW)
└── Render placeholder with "dry run" messaging

apps/admin/src/features/proposals/ui/FormProposal.tsx
├── Add: Lock indicator
├── Add: Disable inputs when locked
└── Add: Immutable cross-util selections display

apps/admin/src/features/workflow/ui/WorkflowStepCard.tsx
└── Add: Detect and render placeholder
```

**Review Checklist:**
- [ ] Lock indicator clear
- [ ] Inputs properly disabled
- [ ] Placeholder looks good
- [ ] User messaging clear

---

### PR #10: Frontend - Donor HOD Approval (3 hours)
**Branch:** `feature/frontend-donor-hod-approval`

**Files to Create:**
```
apps/admin/src/features/workflow/ui/DonorHODApprovalCard.tsx (NEW)
└── Approve/reject donor allocation

apps/admin/src/features/workflow/api/useApproveDonorAllocation.ts (NEW)
└── API hook

apps/admin/src/features/workflow/api/useRejectDonorAllocation.ts (NEW)
└── API hook
```

**Review Checklist:**
- [ ] Approval flow works
- [ ] Rejection flow works
- [ ] Notifications shown
- [ ] Workflow updates

---

### PR #11: Frontend - Audit Trail Viewer (2 hours)
**Branch:** `feature/frontend-audit-viewer`

**Files to Create:**
```
apps/admin/src/features/proposals/ui/ProposalAuditTrail.tsx (NEW)
└── Complete timeline viewer

apps/admin/src/features/proposals/ui/BudgetMovementTrail.tsx (NEW)
└── Budget movement visualization

apps/admin/src/features/proposals/api/useFetchAuditTrail.ts (NEW)
└── API hooks
```

**Review Checklist:**
- [ ] Timeline readable
- [ ] Budget movements clear
- [ ] Export works
- [ ] Performance acceptable

---

## ⏰ Total Implementation Timeline

### Week 1: Backend Foundation (20 hours)
- **Monday:** PR #1 (4h) + PR #2 (2h) = 6 hours
- **Tuesday:** PR #3 (3h) + PR #4 (3h) = 6 hours  
- **Wednesday:** PR #5 (4h) + PR #6 (2h) = 6 hours
- **Thursday:** Testing & bug fixes = 4 hours

### Week 2: Integration & UI (18 hours)
- **Monday:** PR #7 (4h) + PR #8 (3h) = 7 hours
- **Tuesday:** PR #9 (3h) + PR #10 (3h) = 6 hours
- **Wednesday:** PR #11 (2h) + Integration testing = 5 hours
- **Thursday:** End-to-end testing & polish = 4 hours

### **Total: ~38 hours over 2 weeks**

---

## 🎯 Monday Demo Strategy

### What to Show:

**Option A: Design & Partial Implementation**
```
Show:
✅ Complete design documentation
✅ Entity architecture diagrams
✅ PR #1-2 completed (entities)
✅ Working budget tracking service
✅ Roadmap for remaining work (1 week)

Message:
"We have complete architecture designed and foundation in place.
 Full implementation takes 1 week. Do you want us to proceed?"
```

**Option B: Simplified MVP**
```
Show:
✅ Basic cross-util without donor HOD approval
✅ Working internal cross-util
✅ Basic external cross-util (SPG allocates, auto-complete)
✅ Roadmap for complete flow (1 week)

Message:
"Working MVP ready. Full donor HOD approval flow takes 1 more week."
```

---

## 📊 Entity Dependency Graph

```
┌─────────────────┐
│  CapExProposal  │
└────────┬────────┘
         │ Creates (if shortfall)
         ↓
┌──────────────────────────┐
│ CrossUtilizationRequest  │
└────────┬─────────────────┘
         │ Has Many
         ↓
┌──────────────────────────────┐
│ CrossUtilizationAllocation   │
└────────┬─────────────────────┘
         │ References
         ↓
┌──────────────────┐        ┌──────────────────┐
│ BudgetAllocation │◄───────┤  BudgetReservation│
└────────┬─────────┘        └──────────────────┘
         │ Linked to                    │
         ↓                               │ Tracks
┌──────────────────┐                    │
│   AOPProject     │                    │
└────────┬─────────┘                    │
         │ Has                           │
         ↓                               ↓
┌──────────────────┐        ┌──────────────────────┐
│ AOPProjectYear   │        │  CapExBudgetMovement │
└──────────────────┘        └──────────────────────┘
                                        │
                            ┌───────────┴───────────┐
                            ↓                       ↓
                   ┌─────────────────┐   ┌──────────────────┐
                   │ CapExAuditLog   │   │CapExCrossUtilHist│
                   └─────────────────┘   └──────────────────┘
```

---

## ✅ Key Design Principles

1. **Immutability Where It Matters:**
   - Proposals locked after submission
   - Audit records never modified
   - Original selections preserved

2. **Flexibility Where Needed:**
   - Allocations versioned (HOD can modify)
   - Workflow steps dynamic
   - Approval matrix configurable

3. **Complete Visibility:**
   - Every budget movement tracked
   - Every decision recorded
   - Full AOP-level reporting

4. **Performance Optimized:**
   - Proper indexes
   - Efficient queries
   - Minimal joins

5. **Compliance Ready:**
   - Immutable audit trail
   - Before/after states
   - Complete justifications

---

## 🎯 Implementation Dependencies

### Must Do First:
```
PR #1 (Entities) 
  ↓
PR #3 (Budget Tracking Entities)
  ↓
PR #5 (Budget Tracking Service)
  ↓
PR #7 (Workflow Resolution)
  ↓
PR #8 (API Endpoints)
  ↓
PR #9-11 (Frontend)
```

### Can Do in Parallel:
```
PR #2 (Approval Matrix) ║ Independent
PR #4 (Audit Entities)   ║ Independent
PR #6 (Audit Service)    ║ Depends on PR #4
```

---

## 📝 Review Session Outcomes

### Decisions Made:
1. ✅ Use existing `LockedMixin` for immutability
2. ✅ `cross_util_initiator_selections` immutable via locking
3. ✅ Allocations versioned in separate table
4. ✅ Single approval matrix, dual query approach
5. ✅ Budget = Total - Allocated - Reserved
6. ✅ Three specialized audit entities
7. ✅ Dynamic workflow step injection
8. ✅ Placeholder for dry run UX

### Questions Resolved:
1. ✅ How to handle selection changes? → Versioning
2. ✅ How to ensure immutability? → LockedMixin
3. ✅ How to track budget? → Reserved field + BudgetReservation
4. ✅ How to integrate approval matrix? → applies_to + type parameter
5. ✅ How to show dry run? → Placeholder steps
6. ✅ How to inject donor HODs? → Dynamic after SPG allocation
7. ✅ How to audit everything? → Three specialized audit entities

---

## 🚀 Next Steps

**For You:**
1. Review all design documents
2. Approve or request changes
3. Decide on Monday demo strategy (Option A or B)

**For Implementation (After Approval):**
1. Start PR #1 (Core entities)
2. Get PR #1 reviewed and merged
3. Start PR #2 & PR #3 in parallel
4. Continue sequentially

---

## 📞 Customer Communication

### If Asked About Timeline:
"We have complete architecture designed with:
- 14 entities fully spec'd
- Complete budget tracking
- Full audit trail for AOP visibility
- Dynamic approval workflows

Implementation: ~2 weeks for full feature set
OR: 1 week for MVP + 1 week for enhancements"

---

**All design work complete! Ready to implement when you approve!** ✅

