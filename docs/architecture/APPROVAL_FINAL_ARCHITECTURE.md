# Approval Architecture - Final Clean Separation

## Overview

Achieved clean domain separation:
- **Domain Routers** (CapEx, PO, Invoice) → Queries only (enriched, domain-specific data)
- **Workflow Router** → Actions only (generic, works for all entities)
- **Temporal Activities** → Domain updates (dispatched by entity type)

---

## Router Responsibilities

### CapEx Approval Router (QUERIES ONLY)
```
File: api_gateway/routers/finance/capex/approval.py
Prefix: /playbooks/capex/approvals

Endpoints:
  GET  /search                      → List approvals with enrichment
  GET  /{workflow_run_id}           → Complete approval detail

Responsibilities:
  ✅ Domain-specific queries (proposals + workflow data)
  ✅ Batch fetching and enrichment
  ✅ Structured responses (proposal + workflow sections)
  ❌ NO actions (approve/reject moved to workflow router)

Service:
  - ApprovalQueryService (read-only orchestration)
```

### Workflow Execution Router (ACTIONS)
```
File: api_gateway/routers/workflow/execution.py
Prefix: /workflows/runs

Endpoints:
  POST /{run_id}/steps/{step_id}/approve  → Approve step (GENERIC)
  POST /{run_id}/steps/{step_id}/reject   → Reject step (GENERIC)

Responsibilities:
  ✅ Generic RBAC validation
  ✅ State validation  
  ✅ Send signal to Temporal
  ❌ NO domain-specific logic

Service:
  - ApprovalOrchestrationService (Temporal-first)
    TODO: Move to workflow domain and rename
```

---

## API Contract

### 1. List Approvals (Domain-Specific)
```bash
GET /api/v1/playbooks/capex/approvals/search?my_approvals=true

Response:
{
  "items": [
    {
      "proposal": {
        "id": "proposal-123",
        "proposal_no": "IT-2025-001",
        "amount_display": "₹15.0L",
        "department_name": "IT",
        "requester_name": "Roja Rani",
        ... // 50+ CapEx-specific enriched fields
      },
      "workflow": {
        "workflow_run_id": "workflow-456",      // ← Use in approve call
        "current_step_id": "approval_step_1",   // ← Use in approve call
        "current_step_name": "Level 1: HOD",
        "progress_percentage": 33,
        "total_steps": 3,
        "completed_steps": 1
      }
    }
  ]
}
```

### 2. Approve Step (Generic - Works for ALL Entities)
```bash
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/approve

Request Body:
{
  "comment": "Approved - looks good"
}

Response:
{
  "success": true,
  "message": "Approval signal sent successfully",
  "data": {
    "workflow_run_id": "workflow-456",
    "step_id": "approval_step_1",
    "step_name": "Level 1: HOD Approval",
    "approved_by": "user-789",
    "next_step": "Level 2: CFO Approval",
    "signal_sent_at": "2025-11-05T..."
  }
}
```

### 3. Reject Step (Generic - Works for ALL Entities)
```bash
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/reject

Request Body:
{
  "reason": "Insufficient budget justification"
}

Response:
{
  "success": true,
  "message": "Rejection signal sent successfully",
  "data": {
    "workflow_run_id": "workflow-456",
    "step_id": "approval_step_1",
    "step_name": "Level 1: HOD Approval",
    "rejected_by": "user-789",
    "rejection_reason": "Insufficient budget justification",
    "signal_sent_at": "2025-11-05T..."
  }
}
```

---

## Frontend Integration

### Complete Flow (TypeScript)
```typescript
// 1. Get approval list (domain-specific endpoint)
const approvals = await apiClient.get('/playbooks/capex/approvals/search', {
  my_approvals: true
});

// Extract IDs from response
const approval = approvals.items[0];
const workflowRunId = approval.workflow.workflow_run_id;  // ← Generic
const stepId = approval.workflow.current_step_id;         // ← Generic

// 2. Approve using GENERIC workflow endpoint
const result = await apiClient.post(
  `/workflows/runs/${workflowRunId}/steps/${stepId}/approve`,  // Generic!
  {
    comment: "Approved - looks good"
  }
);

// 3. Optimistic update + verification (see APPROVAL_UI_INTEGRATION.md)
```

---

## Why This Architecture is Clean

### Before (Domain Duplication)
```
❌ CapEx Approval Router:
   - POST /approvals/{id}/approve
   
❌ PurchaseOrder Approval Router:
   - POST /po-approvals/{id}/approve    // Same logic!
   
❌ Invoice Approval Router:
   - POST /invoice-approvals/{id}/approve  // Same logic!

Problem:
  - 3 implementations of same logic
  - Hard to maintain
  - Bugs must be fixed 3 times
```

### After (Generic Workflow Router)
```
✅ Workflow Execution Router:
   - POST /workflows/runs/{id}/steps/{step_id}/approve
   
✅ Works for ALL entities:
   - CapEx proposals
   - Purchase orders
   - Invoices
   - Any future entity

Benefits:
  - Single implementation
  - Bug fixed once, works everywhere
  - Easy to add new playbooks
  - Clean domain boundaries
```

---

## Domain Separation Matrix

| Responsibility | CapEx Router | Workflow Router | Temporal Activities |
|----------------|--------------|-----------------|---------------------|
| List approvals | ✅ | ❌ | ❌ |
| Enrich proposal data | ✅ | ❌ | ❌ |
| Validate RBAC | ✅ (domain-specific) | ✅ (generic) | ❌ |
| Send signal | ❌ | ✅ | ❌ |
| Update proposal status | ❌ | ❌ | ✅ |
| Update workflow state | ❌ | ❌ | ✅ |

**Clear separation of concerns!** ✅

---

## Complete Flow (End-to-End)

```
┌─────────────────────────────────────────────────────────────┐
│ 1. UI Loads Approval List                                   │
│    GET /playbooks/capex/approvals/search                    │
│    (Domain-specific: CapEx knows how to enrich proposals)   │
└─────────────────────────────────────────────────────────────┘
                           ↓
                  Returns enriched data:
                  {
                    proposal: { ...50+ fields },
                    workflow: {
                      workflow_run_id: "abc",
                      current_step_id: "step1"
                    }
                  }
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. User Clicks "Approve"                                    │
│    POST /workflows/runs/{run_id}/steps/{step_id}/approve    │
│    (Generic: Workflow router doesn't know about proposals)  │
└─────────────────────────────────────────────────────────────┘
                           ↓
                  Workflow Router:
                  - Validates RBAC (generic)
                  - Sends signal to Temporal
                  - Returns success
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. Temporal Workflow Receives Signal                        │
│    DefinitionExecutorWorkflow.approve_step()                │
│    (Generic: Works for any entity type)                     │
└─────────────────────────────────────────────────────────────┘
                           ↓
                  Stores decision:
                  self._approval_decisions[step_id] = decision
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ 4. Temporal Calls Activity                                  │
│    handle_approval_decision_activity()                      │
│    (Dispatcher: Routes to correct domain)                   │
└─────────────────────────────────────────────────────────────┘
                           ↓
                  Checks entity_type:
                  if entity_type == \"CapExProposal\":
                      → _handle_capex_proposal_approval()
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ 5. Domain Service Updates Database                          │
│    CapExProposalService.mark_approved()                     │
│    (Domain-specific: Knows about proposals, budgets, etc.)  │
└─────────────────────────────────────────────────────────────┘
                           ↓
                  Updates:
                  - proposal.status = \"approved\"
                  - proposal.approved_by = user_id
                  - Budget allocations
                  - Audit trail
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ 6. UI Refreshes (After 2 seconds)                           │
│    GET /playbooks/capex/approvals/search                    │
│    (Verifies optimistic update was correct)                 │
└─────────────────────────────────────────────────────────────┘
```

---

## Benefits Summary

### Scalability
```
Adding a new playbook (e.g., PurchaseOrders):

OLD (Domain Duplication):
  1. Create PO approval router
  2. Implement approve/reject endpoints
  3. Copy RBAC logic
  4. Copy signal sending logic
  5. Test approve/reject
  📊 ~200 lines of duplicate code

NEW (Generic Workflow):
  1. Create PO query router (list/detail only)
  2. Create PO activity handler
  3. Test with existing workflow endpoints
  📊 ~50 lines, reuses workflow router
```

### Maintenance
```
Bug in approval RBAC logic:

OLD: Fix in 3 places (CapEx, PO, Invoice)
NEW: Fix in 1 place (Workflow router)
```

### Testing
```
OLD: Test approve/reject for each playbook separately
NEW: Test workflow router once, works for all playbooks
```

---

## Next Steps

### Completed ✅
1. ✅ Added approve/reject to workflow execution router
2. ✅ Removed approve/reject from CapEx approval router
3. ✅ CapEx router is now queries-only
4. ✅ Clean domain separation

### TODO
1. Move ApprovalOrchestrationService to workflow domain
2. Rename to WorkflowStepOrchestrationService (generic)
3. Delete old WorkflowApprovalService (database-first logic)
4. Add hold/release to workflow execution router
5. Update frontend to use new endpoint paths
6. Update API documentation

---

## API Endpoint Reference

### CapEx Approval Router (Domain-Specific Queries)
```
GET  /api/v1/playbooks/capex/approvals/search
GET  /api/v1/playbooks/capex/approvals/{workflow_run_id}
```

### Workflow Execution Router (Generic Actions)
```
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/approve
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/reject
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/hold     (TODO)
POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/release  (TODO)
```

### Future Playbooks (No Additional Endpoints Needed!)
```
PurchaseOrder Queries:
  GET  /api/v1/playbooks/purchase-orders/approvals/search
  GET  /api/v1/playbooks/purchase-orders/approvals/{workflow_run_id}

PurchaseOrder Actions:
  (Uses same workflow endpoints - no changes needed!)
  POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/approve ✅
  POST /api/v1/workflows/runs/{run_id}/steps/{step_id}/reject  ✅
```

---

**Clean architecture achieved!** ✅  
**Domain queries separate from generic actions!** ✅  
**Single implementation for all playbooks!** ✅
