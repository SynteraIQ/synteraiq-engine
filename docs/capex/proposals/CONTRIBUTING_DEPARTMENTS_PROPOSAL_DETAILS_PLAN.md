# Plan: Display Contributing Departments and Amount in Proposal Details

## Goal

Show **contributing departments** (donor departments) and their **amounts** in the **Proposal Details** section, so users can see at a glance which departments are contributing budget and how much each contributes.

## Current State

- **Proposal Details** is rendered by [ProposalFullDetails](synteraiq-ui/apps/admin/src/features/playbooks/capex/dynamic-components/components/ProposalFullDetails/ProposalFullDetails.tsx).
- It already has a **Cross-Utilization** section that shows **Source Projects** (from `cross_util_initiator_selections`): project name + amount per line. This is project-level (initiator or SPG selections).
- **Contributing departments** = aggregation by **department**: for each department that contributes budget, show department name and total amount from that department. This is not shown today.

Data source on the backend:

- `CrossUtilizationRequest.current_selections.selections` is a list of items. Each item has:
  - `project_id`, `project_name`, `amount`, `amount_display`, `amount_abs`
  - `department_id`, `department_name`, `department_code`
- The proposal mapper already passes this list to the client as `cross_util_initiator_selections` (enriched with `amount_display`). The mapper does `dict(selection)`, so **department_id and department_name are already present** in each selection item in the API response (if they were set when selections were updated).

## Approach Options

### Option A: Frontend-only (aggregate from existing data)

- **Backend**: No change. Rely on `cross_util_initiator_selections` already including `department_id` and `department_name` per item (ensure the mapper does not strip them; today it only adds `amount_display`).
- **Frontend**: In ProposalFullDetails, aggregate selections by `department_id` (or `department_name`), sum `amount` per department, and render a **Contributing Departments** block: list of (Department name | Amount).

**Pros**: No API change; quick to implement.  
**Cons**: Aggregation logic and formatting live in the UI; if backend ever changes selection shape, UI must be updated.

### Option B: Backend exposes contributing departments summary

- **Backend**: Add a new response field, e.g. `contributing_departments`, to the proposal detail (and optionally list) response: list of `{ department_id, department_name, amount, amount_display }` aggregated from `current_selections.selections` by department.
- **Frontend**: In ProposalFullDetails, render a **Contributing Departments** section from `data.contributing_departments`.

**Pros**: Single source of truth; consistent formatting; API is self-describing.  
**Cons**: Requires contract and mapper change; need to ensure cross_util_request is loaded when building proposal response.

## Recommended: Option A + optional later Option B

1. **Short term (Option A)**  
   - Ensure backend mapper keeps `department_id` and `department_name` in each item of `cross_util_initiator_selections` (they are already copied via `dict(selection)` in `_enrich_cross_util_selections`).  
   - In **ProposalFullDetails**, add a **Contributing Departments** subsection (under Budget or under Cross-Utilization):  
     - Group `data.cross_util_initiator_selections` by `department_id` (fallback to `department_name` if id missing).  
     - Sum `amount` per group; format with same currency style as existing (e.g. reuse `amount_display` or format from sum).  
     - Render a simple list or table: **Department** | **Amount** (e.g. "Finance – ₹10L", "IT – ₹5L").  
   - Only show when `data.cross_util_type` is internal/external and there is at least one selection with department info.

2. **Later (optional)**  
   - If product wants a dedicated API contract for “contributing departments”, add `contributing_departments` to the proposal response and populate it in the mapper by aggregating `current_selections.selections` by department; then switch the UI to use `data.contributing_departments`.

## Implementation Details (Option A)

### 1. Backend (verification only)

- **File**: [api_gateway/mappers/finance/capex/proposal.py](synteraiq-engine/api_gateway/mappers/finance/capex/proposal.py)
- **Check**: `_enrich_cross_util_selections` uses `enriched_selection = dict(selection)`, so all keys from `current_selections.selections` (including `department_id`, `department_name`, `department_code`) are already in the response. No change needed unless something else strips them.

### 2. Frontend – types

- **File**: [ProposalFullDetails.types.ts](synteraiq-ui/apps/admin/src/features/playbooks/capex/dynamic-components/components/ProposalFullDetails/ProposalFullDetails.types.ts)
- **Change**: Extend `CrossUtilSelection` to include optional `department_id?: string`, `department_name?: string` (and optionally `department_code`) so TypeScript reflects the API.

### 3. Frontend – ProposalFullDetails UI

- **File**: [ProposalFullDetails.tsx](synteraiq-ui/apps/admin/src/features/playbooks/capex/dynamic-components/components/ProposalFullDetails/ProposalFullDetails.tsx)
- **Placement**: Add a **Contributing Departments** block:
  - **Option 1**: Inside the existing **Cross-Utilization** section, below **Source Projects** (so all cross-util info is in one place).
  - **Option 2**: In the **Budget** section as an additional row/list (Contributing Departments: Dept A – ₹X, Dept B – ₹Y).
- **Logic**:
  - From `cross_util_initiator_selections`, group by `department_id` (or `department_name` if no id).
  - For each group, sum `amount` (or use `amount_display` if that’s the only numeric; prefer raw `amount` for summing then format once).
  - Sort by amount descending (or by department name).
  - Render: for each department, show department name (or “Unknown department” if missing) and formatted amount (reuse existing currency formatting used for Budget Requested / Source Projects).
- **Edge cases**:
  - No selections or no department info: do not show the Contributing Departments block (or show “No contributing departments” if you want to keep the section visible for cross-util proposals).
  - Internal vs external: show for both when selections exist; for external, SPG/source updates will have set department on selections.

### 4. Where “Proposal Details” appears

- **View proposal (full page)**: [ViewProposalView.tsx](synteraiq-ui/apps/admin/app/[slug]/playbooks/[playbookSlug]/proposals/views/ViewProposalView.tsx) – uses `ProposalFullDetails` with `useFetchSingleCapexProposal` data.
- **List sidebar / chat**: Same `ProposalFullDetails` component with data from list or chat context.

So the change in ProposalFullDetails will automatically apply everywhere Proposal Details is shown.

## Summary

| Step | Action |
|------|--------|
| 1 | Confirm backend leaves `department_id` / `department_name` in `cross_util_initiator_selections` (no code change if already so). |
| 2 | Add optional `department_id`, `department_name` to `CrossUtilSelection` in ProposalFullDetails.types.ts. |
| 3 | In ProposalFullDetails, add “Contributing Departments” (department name + amount) by grouping and summing `cross_util_initiator_selections` by department; show only when cross-util and selections exist. |
| 4 | (Optional) Later: add `contributing_departments` to API and mapper, then switch UI to use it. |

## Out of scope

- Changing how selections are created or updated (source/SPG flows).
- Approval UI or workflow steps (this is read-only proposal details only).
