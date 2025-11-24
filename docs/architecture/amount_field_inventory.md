# CapEx Amount Field Inventory

> Reference for `norm-amount-1`: list every layer that persists or emits monetary
> values so we can normalize absolute rupees + display metadata.

## 1. AOP Upload / Projects / Budget Tables

- `core_platform/services/finance/capex/aop/aop_upload_service.py`
  - `total_budget`, `available_budget`, `forecast_budget` parsed from Excel
  - Currently stored on `AOPProjectYear.total_budget`, `AOPProject.total_available`
- `core_platform/services/finance/capex/aop/aop_project_service.py`
  - Exposes `total_available`, `total_available_display`
- `core_platform/entities/finance/capex/aop_project_year.py`
  - Columns: `total_budget`, `allocated_amount`, `available_amount`
- `core_platform/services/finance/capex/budget/query_service.py`
  - Budget dashboards, emits `allocated_amount`, `reserved_amount`
- `core_platform/services/finance/capex/budget/mutation_service.py`
  - Accepts `amount` for reserve/release operations
- `core_platform/services/finance/capex/budget/cross_utilization_service.py`
  - `requested_amount`, `shortfall_amount`, `allocated_amount`

## 2. Proposal Lifecycle

- `core_platform/services/finance/capex/proposal/proposal_service.py`
  - `proposal.amount`, `budget_shortfall`, `cross_util_initiator_selections[].amount`
- `api_gateway/routers/finance/capex/proposal.py`
  - Request/response DTOs expose `amount`, `amount_display`
- `core_platform/entities/finance/capex/capex_proposal.py`
  - `amount`, `budget_shortfall`, `currency`

## 3. Approval Matrices / Workflow Definition

- `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
  - Matches approval matrix `amount_min/amount_max` vs `proposal.amount`
  - Generates workflow JSON with `budget_shortfall`, `requested_amount`
- `core_platform/services/finance/capex/approval/approval_matrix_service.py`
  - CRUD for matrix levels: `range`, `min_amount`, `max_amount`
- `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`
  - Builds cross-util steps with `shortfall_amount`, `initiator_selections[].amount`

## 4. Workflow Runs / Step Runs

- `core_platform/services/finance/capex/workflow/workflow_submission_service.py`
  - Saves `StepRun.context` for approval chain steps with `shortfall_amount`,
    `initiator_selections`, `hod_allocations`
- `core_platform/entities/workflow/step_run.py`
  - Stores serialized context JSON; consumer expects `metadata.amount`
- `core_platform/services/workflow/execution/query_service.py`
  - Filters approvals; surfaces `step.context.metadata.shortfall_amount`

## 5. Cross-Util Metadata & Activities

- `core_platform/services/finance/capex/workflow/cross_util_metadata_enricher.py`
  - Adds `initiator_selections[].amount`, `shortfall_amount` to metadata
- `core_platform/services/finance/capex/workflow/cross_util_preview_service.py`
  - Summaries for UI include `amount_required`, `amount_allocated`
- `flow/temporal/activities/capex_activities.py`
  - `save_hod_cross_util_allocations` consumes `project_selections[].amount`,
    outputs `total_allocated`, `remaining_shortfall`
- `flow/temporal/workflows/definition_executor_workflow.py`
  - Places `shortfall_after_hod`, `hod_allocated_amount` in workflow context

## 6. Budget Movements / Accounting

- `core_platform/services/finance/capex/budget/mixins.py`
  - `RupeeConversionMixin` used by movement factories
- `core_platform/entities/finance/capex/capex_budget_movement.py`
  - Columns: `amount`, `available_before`, `available_after`
- `core_platform/services/finance/capex/budget/mutation_service.py`
  - Emits `BudgetMutationResult` with `reserved_amount`, `released_amount`

## 7. Frontend API Consumers

- `apps/admin/src/features/capex/proposals/ui/FormProposal.tsx`
  - Handles `cross_util_initiator_selections[].amount`, `budget_shortfall`
- `apps/admin/src/features/capex/ui/dialogs/ApprovalWithProjectsDialog.tsx`
  - Displays `shortfall_amount`, `initiator_selections[].amount`
- `apps/admin/src/features/capex/finance/cross-utilization/ui/ProjectAllocationForm.tsx`
  - Works with `allocation.allocated_amount`
- `apps/admin/src/features/shared/workflow/ui/WorkflowVerticalStepsPanel.tsx`
  - Renders `step.context.metadata.shortfall_amount`, `hod_allocated_amount`
- Proposal/budget list views show `amount_display`, `total_available_display`

## 8. API Gateway Mappers (all must emit `{amount_abs, amount_display, currency_unit}`)

- `api_gateway/mappers/finance/capex/proposal.py`
  - Proposal list/detail: `amount`, `budget_shortfall`, `budget_reserved`, `cross_util_initiator_selections`
- `api_gateway/mappers/finance/capex/approval.py`
  - Approval list/search: `amount`, `requested_amount`, per-step metadata for workflow panels
- `api_gateway/mappers/workflow/step_run_mapper.py`
  - Workflow step records returned to UI (`metadata.shortfall_amount`, `hod_allocated_amount`)
- `api_gateway/mappers/workflow/workflow_run_mapper.py`
  - Workflow summary cards showing `amount`, `shortfall_after_hod`
- `api_gateway/mappers/finance/capex/cross_utilization.py`
  - Cross-util request detail/list: `requested_amount`, `allocations[].amount`, `shortfall_amount`
- `api_gateway/mappers/finance/capex/aop_mapper.py`
  - AOP project lists/year breakdowns: `total_available`, `total_budget`, per-year amounts
- `api_gateway/mappers/finance/budget_mapper.py` (if/when used for CapEx budget dashboards)
  - Department/LOB budget tables: `allocated_amount`, `reserved_amount`, `available_amount`
- `api_gateway/mappers/finance/capex/approval_matrix.py`
  - Matrix level payloads for builder: `min_amount`, `max_amount`, `range` values
- `api_gateway/mappers/base_display_mapper.py`
  - Shared helper used by all mappers to format currency; needs to surface both absolute + display fields

---

This inventory covers the layers that currently set or read monetary fields and
will require dual-field normalization (absolute + display metadata).

