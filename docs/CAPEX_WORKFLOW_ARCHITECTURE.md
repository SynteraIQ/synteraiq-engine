# CapEx Workflow Architecture

## Overview

The CapEx (Capital Expenditure) system now integrates with the Flow workflow engine to provide dynamic, rule-based approval workflows. The system maintains **two complementary routers** that work together.

## Router Architecture

### 1. Core CapEx Router (`capex_proposal_router.py`)
**Purpose**: Handles all CRUD operations and basic proposal management

**Endpoints**:
- `/api/v1/finance/capex/proposals/` - Create, read, update, delete proposals
- `/api/v1/finance/capex/proposals/dashboard` - Dashboard metrics
- `/api/v1/finance/capex/proposals/{id}/attachments` - File management
- `/api/v1/finance/capex/proposals/{id}/submit` - Basic submission (legacy)
- `/api/v1/finance/capex/proposals/{id}/approve` - Direct approval (legacy)
- `/api/v1/finance/capex/proposals/{id}/reject` - Direct rejection (legacy)

**When to Use**:
- Creating and editing proposals
- Managing attachments
- Viewing proposals and metrics
- Direct approval/rejection (bypassing workflow)

### 2. Workflow Integration Router (`capex_proposal_workflow_router.py`)
**Purpose**: Handles workflow-orchestrated approvals

**Endpoints**:
- `/api/v1/finance/capex/workflow/proposals/{id}/submit` - Submit with workflow
- `/api/v1/finance/capex/workflow/proposals/{id}/workflow-status` - Get workflow status
- `/api/v1/finance/capex/workflow/proposals/{id}/workflow-approve` - Approve via workflow
- `/api/v1/finance/capex/workflow/proposals/{id}/sync-status` - Sync status

**When to Use**:
- Submitting proposals through approval workflow
- Multi-level approval processes
- Tracking workflow progress
- Automated routing based on business rules

## Why Both Routers Are Needed

### Separation of Concerns
1. **Core Router**: Data management and basic operations
2. **Workflow Router**: Process orchestration and automation

### Use Cases

#### Scenario 1: Standard Approval Process
```
1. User creates proposal → Core Router
2. User uploads attachments → Core Router
3. User submits for approval → Workflow Router
4. Approvers review and decide → Workflow Router
5. View final proposal → Core Router
```

#### Scenario 2: Emergency Direct Approval
```
1. User creates proposal → Core Router
2. Executive directly approves → Core Router (bypass workflow)
```

#### Scenario 3: Proposal Editing
```
1. View proposal details → Core Router
2. Update proposal (if draft) → Core Router
3. Manage attachments → Core Router
4. Re-submit with workflow → Workflow Router
```

## Workflow Integration Service

The `CapExWorkflowIntegration` service bridges the gap between proposals and workflows:

### Dynamic Workflow Generation
Based on proposal amount (in base currency):
- **< $10,000**: Department manager only
- **$10,000 - $50,000**: + Finance review
- **$50,000 - $100,000**: + Director approval
- **$100,000 - $500,000**: + VP approval
- **> $500,000**: + Executive approval
- **> $1,000,000**: + Board review

### Priority-Based SLAs
- **Critical**: 50% of standard time
- **High**: 75% of standard time
- **Normal**: Standard time
- **Low**: 150% of standard time

## Status Synchronization

The system maintains bi-directional status sync:

### Proposal Status → Workflow
- DRAFT → Workflow not started
- SUBMITTED → Workflow running
- PENDING_APPROVAL → Workflow at approval step
- APPROVED → Workflow completed successfully
- REJECTED → Workflow completed with rejection

### Workflow Events → Proposal
- Workflow started → SUBMITTED
- Approval step reached → PENDING_APPROVAL
- All approvals complete → APPROVED
- Any rejection → REJECTED
- Workflow error → Status unchanged (logged)

## Migration Path

### Phase 1: Coexistence (Current)
- Both submission methods available
- Users can choose workflow or direct approval
- Backward compatibility maintained

### Phase 2: Workflow Default (Future)
- Workflow becomes default for all submissions
- Direct approval restricted to emergency/admin use
- Audit trail enforced through workflow

### Phase 3: Full Integration (Future)
- All approvals through workflow
- Direct endpoints deprecated
- Complete audit and compliance tracking

## API Usage Examples

### Submit Proposal with Workflow
```bash
POST /api/v1/finance/capex/workflow/proposals/{id}/submit
{
  "submission_notes": "Q4 infrastructure upgrade",
  "priority_override": "high",
  "expedite": true,
  "notify_stakeholders": true
}
```

### Check Workflow Status
```bash
GET /api/v1/finance/capex/workflow/proposals/{id}/workflow-status

Response:
{
  "proposal_id": "...",
  "proposal_status": "pending_approval",
  "workflow_status": "running",
  "current_step": "director-approval",
  "pending_approvals": [...],
  "progress": {
    "completed": 3,
    "total": 5,
    "percentage": 60
  }
}
```

### Approve via Workflow
```bash
POST /api/v1/finance/capex/workflow/proposals/{id}/workflow-approve
{
  "decision": true,
  "comment": "Approved - aligns with Q4 objectives",
  "delegate_to": null
}
```

## Benefits of This Architecture

1. **Flexibility**: Choose between workflow and direct approval
2. **Scalability**: Easy to add new approval rules
3. **Maintainability**: Clear separation of concerns
4. **Auditability**: Complete workflow history
5. **Backward Compatibility**: Existing integrations continue to work
6. **Progressive Enhancement**: Gradual migration to workflow-based approvals

## Best Practices

1. **Use Workflow Router for**:
   - All new proposal submissions
   - Multi-level approvals
   - Audit-critical processes

2. **Use Core Router for**:
   - Proposal creation and editing
   - Attachment management
   - Dashboard and reporting
   - Emergency overrides (with proper authorization)

3. **Never**:
   - Mix workflow and direct approvals for the same proposal
   - Bypass workflow for proposals > $50,000 (unless emergency)
   - Delete proposals with active workflows

## Configuration

Workflow thresholds and rules can be configured in:
- `CapExWorkflowIntegration._build_approval_workflow()`
- `CapExWorkflowIntegration._get_approval_levels()`
- `CapExWorkflowIntegration._estimate_duration()`

To modify approval thresholds, update the amount checks in these methods.