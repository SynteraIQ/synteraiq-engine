# CapEx Entity Review Session

**Date:** October 29, 2024  
**Purpose:** Review ALL entities one-by-one for complete CapEx functionality  
**Status:** 🔄 In Progress

---

## 📊 Entity Review Checklist

| # | Entity | Status | Issues Found | Action Required |
|---|--------|--------|--------------|-----------------|
| 1 | CapExProposal | 🔍 Reviewing | TBD | TBD |
| 2 | AOPProject | ⏸️ Pending | - | - |
| 3 | AOPProjectYear | ⏸️ Pending | - | - |
| 4 | BudgetAllocation | ⏸️ Pending | - | - |
| 5 | CrossUtilizationRequest | ⏸️ Pending | - | - |
| 6 | CrossUtilizationAllocation | ⏸️ Pending | - | - |
| 7 | ApprovalMatrix | ⏸️ Pending | - | - |
| 8 | ApprovalMatrixLevel | ⏸️ Pending | - | - |
| 9 | CapExAttachment | ⏸️ Pending | - | - |
| 10 | CapExApprovalHistory | ⏸️ Pending | - | - |
| 11 | AOPUploadHistory | ⏸️ Pending | - | - |
| 12 | BudgetReservation | ❌ Missing | Need to create | PR #2 |
| 13 | BudgetTransaction | ❌ Missing | Need to create | PR #2 |
| 14 | WorkflowDefinition | ❌ Missing | Need to create | PR #5 |

---

## 1️⃣ CapExProposal

**File:** `core_platform/entities/finance/capex/capex_proposal.py`  
**Lines:** 476 total

### ✅ Current State:

```python
class CapExProposal(BaseEntity, WorkspaceEntityMixin, LockedMixin):
    # Identification
    proposal_no: String(50)
    category: String(50) = "budgeted"  # or "unbudgeted"
    
    # Cross-utilization (EXISTING)
    cross_util_type: String(20)  # "internal" | "external" | null
    cross_util_initiator_selections: JSONB  # For internal cross-util
    
    # References
    playbook_id: UUID → playbooks
    aop_project_id: UUID → aop_projects (nullable)
    department_id: UUID → departments (nullable)
    fiscal_year: Integer
    
    # Basic Info
    name: String(255)
    description: Text
    justification: Text
    payback_roi: Text
    notes_for_approval: Text
    
    # Status & Workflow
    status: String(50) = 'draft'
    submitted_by: UUID → users
    submitted_at: DateTime
    submission_count: Integer = 0
    
    # Budget
    amount: DECIMAL(15,2)
    currency: String(10) = "Lacs"
    cost_breakdown: JSON
    
    # Approval
    approved_by: UUID → users
    approved_at: DateTime
    approval_notes: Text
    rejection_reason: Text
    priority: String(20) = "medium"
    
    # Workflow Integration
    workflow_definition_id: UUID → workflow_definitions
    workflow_run_id: UUID
    workflow_state: JSON
    
    # Relationships
    aop_project
    department
    workflow_definition
    submitter
    approver
    attachments
```

### 🔍 Review Questions:

**Q1: Cross-Util Fields - Are they complete?**
- ✅ `cross_util_type` - Good
- ✅ `cross_util_initiator_selections` - Good for internal
- ❓ Should we add `needs_cross_util` boolean? (computed vs stored)
- ❓ Should we add `cross_util_request_id` link?

**Q2: Budget Fields - Are they sufficient?**
- ✅ `amount` - Main amount
- ❓ Do we need `shortfall_amount` stored here? (or computed from budget check)
- ❓ Do we need `budget_source` (aop/cross_util/unbudgeted)?

**Q3: Workflow Fields - Complete?**
- ✅ `workflow_definition_id` - Good (for dry run)
- ✅ `workflow_run_id` - Good (for actual execution)
- ✅ `workflow_state` - Good (metadata)
- ✅ Looks complete!

**Q4: Status Values - Are they correct?**
```python
# Current statuses:
- 'draft'
- 'submitted'
- 'pending_approval'
- 'approved'
- 'rejected'
- 'on_hold'
- 'cancelled'
```
- ✅ Looks complete
- ❓ Do we need 'pending_cross_util'? (or is 'pending_approval' enough?)

**Q5: Relationships - Any missing?**
- ✅ aop_project
- ✅ department
- ✅ attachments
- ❓ Should we add relationship to CrossUtilizationRequest?
  ```python
  cross_util_request = relationship(
      "CrossUtilizationRequest",
      foreign_keys="CrossUtilizationRequest.triggering_entity_id",
      primaryjoin="and_(CapExProposal.id==CrossUtilizationRequest.triggering_entity_id, "
                  "CrossUtilizationRequest.triggering_entity_type=='CapExProposal')",
      uselist=False
  )
  ```

### 📝 Proposed Changes for CapExProposal:

#### Option A: Minimal Changes (Recommended)
```python
# Add relationship to CrossUtilizationRequest
cross_util_request = relationship(
    "CrossUtilizationRequest",
    foreign_keys="CrossUtilizationRequest.triggering_entity_id",
    primaryjoin="and_(CapExProposal.id==CrossUtilizationRequest.triggering_entity_id, "
                "CrossUtilizationRequest.triggering_entity_type=='CapExProposal')",
    uselist=False,
    viewonly=True  # Don't cascade deletes
)

# Add computed property
@property
def needs_cross_util(self) -> bool:
    """Check if this proposal needs cross-utilization"""
    return self.cross_util_type in ['internal', 'external']
```

#### Option B: Add Explicit Fields (Not Recommended - Denormalization)
```python
# DON'T DO THIS - creates duplication
cross_util_request_id: UUID  # Duplicates relationship
shortfall_amount: DECIMAL  # Should be computed
```

### ✅ Decision for CapExProposal:

**Verdict:** ✅ **Mostly Complete - Minor additions only**

**Changes Needed:**
1. ✅ Add `cross_util_request` relationship (viewonly)
2. ✅ Add `needs_cross_util` computed property
3. ✅ **NO new database columns needed**

**PR:** Include in PR #1 (Entity Updates)

---

## 2️⃣ AOPProject

**File:** `core_platform/entities/finance/capex/aop_project.py`

Let me read this file...


