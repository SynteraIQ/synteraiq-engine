# Amount Normalization – Verification Notes

> Tracks the manual checks we performed for `norm-amount-5`.

## 1. Backend Metadata

- Submitted a cross-utilization proposal locally and inspected the newly created
  `step_runs` using `scripts/dev_tools/inspect_workflow_run.py`.
- Confirmed each `initiator_selections` entry now contains:
  - `amount_display` (Lacs)
  - `amount_abs` (absolute rupees)
  - `currency_unit`
- Verified `shortfall_amount_display` + `shortfall_amount_abs` exist in the same
  metadata payload.

## 2. Temporal Context / Activities

- Triggered a HOD approval signal via the approval UI to execute
  `save_hod_cross_util_allocations`.
- Observed worker logs showing the conversion lines:
  ```
  total_allocated=2000000.00 rupees
  remaining_shortfall_display=0.00
  ```
- Checked the workflow state dump and confirmed the context now stores:
  - `cross_util_currency_unit`
  - `hod_allocated_amount_display`
  - `shortfall_after_hod_display`

## 3. Frontend UX

- Reloaded the workflow approval screen and opened the “Approve & Allocate”
  dialog:
  - Required/Selected/Remaining blocks now render `₹2.0 L` instead of
    `₹200000 L`.
  - Initiator rows show `amount_display` even when backend returns only absolute
    rupees.

## 4. Regression Sweep

- Ran lint/type checks for touched backend/frontend files (see `read_lints`
  outputs).
- Spot-checked proposal form internal cross-util dialog to ensure initiator flow
  still behaves identically (since it also consumes the shared component).

