# Test Plan: Recent Cross-Utilization and Proposal Details Fixes

This plan covers manual testing for the following changes:

1. **Same HOD auto-approval** – When the requesting (source) HOD and a contributing (donor) HOD are the same person, the donor HOD step is auto-approved.
2. **Contributing departments in Proposal Details** – Proposal Details section shows a "Contributing Departments" list (department name + amount) for cross-util proposals.
3. **Requesting HOD: Approve only for external cross-util** – For external cross-utilization, the Requesting HOD sees only the "Approve" button (no "Approve & Allocate").

---

## Prerequisites

- CapEx playbook with cross-utilization workflow (Source HOD → Donor HODs → SPG or similar).
- At least two departments with AOP projects and budget (e.g. Engineering, IT).
- Users assigned as HOD for specific departments (e.g. amit.verma = HOD Engineering, deepa.iyer = HOD IT).
- For same-HOD test: one user must be HOD for both the requesting department and at least one contributing department (e.g. same person is HOD for Engineering and also for a donor department that contributes).

Reference: [CROSS_UTILIZATION_TESTING_GUIDE.md](CROSS_UTILIZATION_TESTING_GUIDE.md) for user/role setup.

---

## 1. Same HOD Auto-Approval

**Objective:** When the requesting department’s HOD and a contributing department’s HOD are the same user, the contributing HOD step is auto-approved and does not wait for manual action.

### 1.1 Setup

- Ensure one user (e.g. **amit.verma**) is HOD for **two** departments:  
  - Department A (requesting department).  
  - Department B (contributing/donor department).
- Create an **external** cross-util proposal where:
  - Requesting department = A.  
  - SPG allocates budget from Department B (so B is a donor).

### 1.2 Steps

1. Submit the proposal and let the workflow run until the **Source HOD** step.
2. As the Requesting HOD (amit.verma), complete the **Source HOD** step (Approve).
3. Let the workflow proceed to **SPG**; as SPG, allocate budget from Department B (and any other donors if needed) and approve.
4. After SPG approval, the workflow should create **Donor HOD** steps. One of them is for Department B, assigned to the same user (amit.verma) as the Requesting HOD.

### 1.3 Expected Results

- The **Donor HOD (Department B)** step does **not** appear as "Awaiting Your Approval" for amit.verma (or it is already completed).
- In workflow history / step list, the Donor HOD step for Department B shows as **Approved** with comment **"Auto-approved: Same person as requesting HOD"** (or equivalent).
- No manual approval is required for that donor step; the workflow proceeds to the next step (e.g. next donor or completion).

### 1.4 Optional Verification

- Backend logs: Strategy log line like  
  `"Donor department ... same HOD as requesting (user_id=...) -> will auto-approve at runtime"`.  
  Approval handler log:  
  `"[APPROVAL-HANDLER] Auto-approving step ... Donor HOD same as requesting HOD"`.
- DB: For the donor step_run for Department B, `status` = approved and decision comment indicates auto-approval.

---

## 2. Contributing Departments in Proposal Details

**Objective:** For cross-util proposals, the Proposal Details view shows a "Contributing Departments" block with department name and total amount per department.

### 2.1 Setup

- Create and submit a cross-util proposal (internal or external) where allocations have been made from at least two departments (e.g. Engineering and IT), so that `current_selections` has entries with `department_id` and `department_name` populated.

### 2.2 Steps

1. Open **Proposals** and select the proposal (or open it from Approvals / View Proposal).
2. Open the **Proposal Details** section (sidebar or full view).
3. Scroll to the **Cross-Utilization** section.

### 2.3 Expected Results

- **Source Projects** list is present as before (project name + amount per line).
- A **Contributing Departments** subsection is present below Source Projects.
- Contributing Departments shows one row per **contributing (donor) department** with:
  - Department name (e.g. "Engineering", "IT").
  - Total amount for that department (e.g. "₹10.00 L"), summed across all projects from that department.
- Departments are listed with amounts; multiple projects from the same department are aggregated into one row.
- If no department info is present in selections, the Contributing Departments block is not shown (no error).

### 2.4 Edge Cases

- **Single donor department:** One row in Contributing Departments.
- **No cross-util:** Cross-Utilization section not shown; no Contributing Departments.
- **External before SPG allocation:** If there are no selections yet, Source Projects and Contributing Departments may be empty or absent as per current product behavior.

---

## 3. Requesting HOD: Approve Only for External Cross-Utilization

**Objective:** For **external** cross-utilization, the Requesting (Source) HOD sees only the **Approve** button, not **Approve & Allocate**.

### 3.1 Setup

- Create an **external** cross-util proposal (request from Department A, budget to be allocated from other department(s)).
- Ensure the workflow has a **Source HOD** (Requesting Department) step before SPG / Donor HODs.

### 3.2 Steps

1. Submit the proposal.
2. Log in as the **Requesting HOD** (HOD of the requesting department).
3. Open **Approvals** and open this proposal’s approval.
4. Locate the **Source HOD (Requesting Department)** step in the workflow steps panel when it is in "Awaiting Your Approval" state.

### 3.3 Expected Results

- The button for the Source HOD step is labeled **"Approve"** only (not "Approve & Allocate").
- Clicking **Approve** opens the **approval note / comment** dialog (add comment and submit approval).
- The **allocation / project selection** dialog does **not** open for this step. No option to select projects or allocate amounts for the Requesting HOD in external cross-util.

### 3.4 Contrast: Internal Cross-Utilization

- For an **internal** cross-util proposal, the Requesting HOD step **may** show **"Approve & Allocate"** and allow project selection (as per existing product behavior). This is intentional: internal = same department, so Source HOD can allocate; external = other departments, so Source HOD only approves.

### 3.5 Optional Verification

- Backend: For the Source HOD step_run, `context.metadata.can_edit_allocations` = false when `cross_util_type` = external (e.g. inspect step_run context in DB or via API).

---

## Summary Checklist

| # | Feature | Pass / Fail | Notes |
|---|---------|-------------|--------|
| 1 | Same HOD auto-approval | | Donor step for same user auto-approved, comment visible |
| 2 | Contributing Departments in Proposal Details | | Block visible, departments and amounts correct |
| 3 | Requesting HOD – Approve only (external) | | Button "Approve" only, no Allocate dialog |

---

## References

- Same HOD behavior: [docs/capex/budget/SAME_HOD_AUTO_APPROVAL.md](../capex/budget/SAME_HOD_AUTO_APPROVAL.md)
- Contributing departments plan: [docs/capex/proposals/CONTRIBUTING_DEPARTMENTS_PROPOSAL_DETAILS_PLAN.md](../capex/proposals/CONTRIBUTING_DEPARTMENTS_PROPOSAL_DETAILS_PLAN.md)
- Cross-util testing guide: [CROSS_UTILIZATION_TESTING_GUIDE.md](CROSS_UTILIZATION_TESTING_GUIDE.md)
