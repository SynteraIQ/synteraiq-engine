<!-- 0acf915b-0a9d-4646-8955-b8a65ffba07a 647ad821-cc35-4626-94dc-3c970f9449a5 -->
# Approval Dashboard API Implementation

## Overview

Create generic workflow approval endpoints under `/api/workflows/approvals/*` to provide a unified dashboard where users can:

1. View pending approvals assigned to them (actionable items)
2. Track approval requests they've submitted with detailed workflow chain status

## Architecture

### Database Layer Updates

**Add `submitter_id` to ApprovalRequest Entity**

Currently, to find who submitted an approval, we need to join: `ApprovalRequest → WorkflowRun → started_by`. For better query performance, denormalize by adding `submitter_id` directly to `ApprovalRequest`.

Changes needed:

1. **Database Migration** - Add `submitter_id` column to `approval_requests` table
2. **Update Entity** (`core_platform/entities/workflow/approval_request.py`)

                                                                                                                                                                                                - Add `submitter_id: Mapped[UUID]` field (nullable for backwards compatibility)
                                                                                                                                                                                                - Add relationship to User

3. **Update Approval Agent** (`flow/agents/core/approval_agent.py`)

                                                                                                                                                                                                - In `execute()` method: CREATE ApprovalRequest when sending initial notification
                                                                                                                                                                                                                                                                                                                                - Get submitter_id from context (workflow_run.started_by)
                                                                                                                                                                                                                                                                                                                                - Create record with status='pending', submitter_id, assigned_to, etc.
                                                                                                                                                                                                                                                                                                                                - Store approval_request_id in outputs for reference
                                                                                                                                                                                                - Called by workflow signal handler: UPDATE ApprovalRequest when decision received
                                                                                                                                                                                                                                                                                                                                - Update status, decision, decided_by, decided_at, comment
                                                                                                                                                                                                                                                                                                                                - Called from `send_decision_notification()` or similar

4. **Update Workflow Activities** (`flow/temporal/activities/workflow_persistence.py`)

                                                                                                                                                                                                - Keep `create_approval_request_activity` for backwards compatibility
                                                                                                                                                                                                - Ensure it also populates submitter_id

5. **Backfill Migration** - Populate existing records with submitter_id from workflow_run.started_by

### Repository Layer Updates

**File: `core_platform/repositories/workflow/approval_request.py`**

Add new query methods:

1. `get_submitted_by_user()` - Query approval requests for workflows started by a specific user
2. `get_approval_chain_with_details()` - Get all approvals in a workflow with enriched user/role data

### Service Layer

**File: `core_platform/services/workflow/execution/approval_dashboard_service.py` (NEW)**

Create new service with methods:

1. `get_my_pending_approvals()` - Approvals assigned to current user

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Returns: title, status, entity type, requested date, requester name (basic fields per choice 2a)

2. `get_my_submitted_approvals()` - Approvals for workflows user submitted

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Returns: detailed workflow chain with each stage, current approver, timestamps (detailed per choice 3b)
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Group by workflow_run_id
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Show sequence of approval steps with status

3. `get_approval_summary()` - Quick counts for dashboard badges

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Pending count (for me)
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Submitted pending count
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Submitted approved count
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Submitted rejected count

### API Layer

**File: `api_gateway/routers/workflow/approvals.py` (NEW)**

Create generic approval router with endpoints:

```
GET /api/workflows/approvals/pending
 - List approvals waiting for current user's action
 - Query params: page, page_size, sort_by, entity_type filter
 - Response: List with basic fields (title, status, entity_type, requested_date, requester_name)

GET /api/workflows/approvals/submitted
 - List approval requests submitted by current user
 - Query params: page, page_size, status filter
 - Response: List with detailed workflow chain per approval
  - workflow_run_id, entity info
  - approval_chain: [step1, step2, ...] with status, approver, timestamps
  - current_step indicator
    
GET /api/workflows/approvals/summary
 - Quick count summary for dashboard badges
 - Response: { pending_for_me: X, submitted_pending: Y, submitted_approved: Z, submitted_rejected: W }

GET /api/workflows/approvals/{approval_request_id}
 - Get single approval detail
 - Full context and history
```

### Response Format Examples

**Pending Approvals (Basic - Choice 2a):**

```json
{
  "items": [
    {
      "approval_request_id": "uuid",
      "title": "CapEx Proposal #1234 - Equipment Purchase",
      "status": "pending",
      "entity_type": "capex_proposal",
      "requested_at": "2025-10-20T10:00:00Z",
      "requester_name": "John Smith",
      "priority": "high",
      "timeout_at": "2025-10-23T10:00:00Z"
    }
  ],
  "total": 5,
  "page": 1
}
```

**Submitted Approvals (Detailed Chain - Choice 3b):**

```json
{
  "items": [
    {
      "workflow_run_id": "uuid",
      "entity_type": "capex_proposal",
      "entity_id": "uuid",
      "entity_name": "Equipment Purchase #1234",
      "submitted_at": "2025-10-20T09:00:00Z",
      "submitted_by": "me",
      "overall_status": "pending_approval",
      "current_step": 2,
      "approval_chain": [
        {
          "sequence": 1,
          "step_id": "manager-approval",
          "step_name": "Manager Approval",
          "status": "approved",
          "approver_name": "Jane Manager",
          "decided_at": "2025-10-20T10:30:00Z",
          "comment": "Approved for budget"
        },
        {
          "sequence": 2,
          "step_id": "director-approval",
          "step_name": "Director Approval",
          "status": "pending",
          "approver_names": ["Bob Director", "Alice Director"],
          "requested_at": "2025-10-20T10:30:00Z",
          "is_current": true
        },
        {
          "sequence": 3,
          "step_id": "finance-approval",
          "step_name": "Finance Approval",
          "status": "not_started"
        }
      ]
    }
  ]
}
```

## Implementation Steps

1. **Add Repository Methods** (`approval_request.py`)

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Implement `get_submitted_by_user()` with joins to WorkflowRun
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Implement enriched approval chain query with user lookups

2. **Create Dashboard Service** (`approval_dashboard_service.py`)

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Implement three main methods
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Add user name resolution helper
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Add workflow chain enrichment logic

3. **Create API Router** (`api_gateway/routers/workflow/approvals.py`)

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Implement 4 endpoints
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Add proper permission checks (`workflow.approval.read`)
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Add pagination and filtering

4. **Create Contracts** (`api_gateway/contracts/v1/workflow/approval.py`)

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Define request/response schemas for type safety

5. **Create Mappers** (`api_gateway/mappers/workflow/approval.py`)

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Transform entity data to API responses
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Handle user name lookups

6. **Register Routes** (Update `api_gateway/main.py`)

                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                - Add new approval router to app

## Testing Requirements

- Test pending approvals query with multi-tenant filtering
- Test submitted approvals with workflow chain enrichment
- Test summary counts accuracy
- Test pagination and filtering
- Verify permission enforcement

## Frontend Integration Notes

Frontend can implement tabbed dashboard:

- Tab 1: "For My Approval" - calls `/approvals/pending`
- Tab 2: "My Submissions" - calls `/approvals/submitted`
- Badge counts from `/approvals/summary`

### To-dos

- [ ] Create database migration to add submitter_id to approval_requests table
- [ ] Update ApprovalRequest entity with submitter_id field and relationship
- [ ] Update ApprovalAgent to create/update ApprovalRequest records
- [ ] Add repository methods: get_submitted_by_user() and enriched queries
- [ ] Create ApprovalDashboardService with pending, submitted, and summary methods
- [ ] Create API contracts for request/response schemas
- [ ] Create mappers to transform entities to API responses
- [ ] Create workflow approvals router with 4 endpoints
- [ ] Register new approval router in main.py