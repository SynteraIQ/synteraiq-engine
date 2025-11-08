# AOP Budget Tracking & Visibility

## Goal

Deliver a consolidated view of how AOP project budgets evolve from the original
upload through proposal reservations, approvals, cross-util transfers, and
actual spending. This should let finance teams answer, at any moment:

1. What was the uploaded (baseline) budget for this project/year?
2. How much has been reserved by draft/pending proposals?
3. How much has been formally allocated by approved proposals?
4. What remains available for new requests?
5. Which proposals or transfers account for the deltas?

## Current State (Summary)

- **AOP Upload** stores project/year budgets in `aop_projects` and
  `aop_project_years`.
- **Budget Allocations** track department/category totals, but available budget
  calculations were inconsistent (recently fixed to subtract `reserved`).
- **Proposals** update `reserved_amount` and `allocated_amount`, but visibility
  is scattered across proposal detail pages and raw SQL checks.
- **Cross-utilization** adjusts multiple projects but lacks a unified audit trail
  or UI link back to the originating AOP project.

## Proposed Visibility Model

### 1. Hierarchical Budget Snapshots

| Level            | Data Source                       | View(s)                          |
|------------------|-----------------------------------|----------------------------------|
| Account/Workspace| `budget_allocations`              | Budget dashboard, summaries      |
| Department       | `budget_allocations` grouped      | Department budgets               |
| AOP Project      | `aop_projects` + `aop_project_years` | Project list & detail           |
| Proposal         | `capex_proposals` & workflow data | Proposal sidebar/detail          |

Each level should show:

- Baseline (original upload / total budget)
- Reserved (draft & pending)
- Allocated (approved)
- Spent / Actuals (where available)
- Remaining (Available = Baseline − Reserved − Allocated − Actuals)

### 2. Unified API Response

Expose a new endpoint (example: `GET /api/v1/aop/projects/{id}/budget-tracking`)
returning:

```json
{
  "project": { ... },
  "years": [
    {
      "fiscal_year": 2025,
      "baseline": 15000000,
      "reserved": 3000000,
      "allocated": 5000000,
      "actuals": 1000000,
      "available": 6000000,
      "reservations": [
        {
          "proposal_id": "...",
          "proposal_number": "CAPEX-123",
          "status": "pending_approval",
          "amount": 2000000,
          "reserved_at": "2025-05-12T10:30:00Z"
        }
      ],
      "allocations": [
        {
          "proposal_id": "...",
          "status": "approved",
          "amount": 3000000,
          "approved_at": "2025-06-02T08:45:00Z"
        }
      ],
      "transfers": [
        {
          "cross_util_request_id": "...",
          "direction": "out",
          "amount": 1000000,
          "performed_at": "2025-05-25T13:20:00Z"
        }
      ]
    }
  ]
}
```

### 3. UI Concepts

- **Project Detail Page**
  - Budget summary cards (Baseline, Reserved, Allocated, Available).
  - Timeline of budget adjustments (proposals submitted, approvals, transfers).
  - Drill-down tables showing which proposals account for reservations and
    allocations.

- **Department Dashboard**
  - Same metrics aggregated across projects.
  - Quick links to the underlying projects/proposals causing large swings.

- **Proposal Sidebar**
  - Display the AOP project’s baseline and available amount at the time of
    submission and “now,” highlighting the impact of this proposal.

### 4. Data Requirements

- Ensure every reservation/allocation adjustment logs:
  - `project_year_id`
  - `proposal_id` or `transfer_id`
  - Amount (absolute rupees)
  - Timestamp
  - Actor (user/service)

- Existing services already modify `reserved_amount` and `allocated_amount`.
  We need to capture a side record (e.g., `budget_movements`) or expand the
  existing `CapExBudgetMovement` entity to include project_year references.

### 5. Implementation Phases

1. **Audit & Instrumentation**
   - Confirm every budget change (draft, submit, approve, cross-util, release)
     calls a central “record movement” helper.
   - Extend `CapExBudgetMovement` to reference `aop_project_year_id` where
     applicable.

2. **API Layer**
   - Build repositories/services to aggregate movements per project/year.
   - Expose the unified budget tracking endpoint.

3. **Frontend**
   - Create the consolidated budget view in the new “AOP” section.
   - Wire drill-down links in proposals, cross-util pages, and dashboards.

4. **Exports & Alerts** (Optional)
   - CSV/Excel export of budget movements.
   - Threshold alerts when available budget drops below configurable limits.

### 6. Open Questions

- Do we need to surface historical versions (e.g., “available when proposal
  was created”)? If so, capture snapshots per proposal in addition to the
  live `reserved_amount`.
- Should cross-util transfers display as separate “in/out” columns for clarity?
- How do we reconcile multi-year projects where a proposal spans multiple fiscal
  years?

---

This document outlines the target experience; implementation tickets can break
down the phases above.
