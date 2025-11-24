# CapEx Mapper Amount Audit

_Last updated: 2025-11-23_

This note captures all CapEx-related API mappers that emit monetary fields and whether
they currently provide the dual representation (`amount_abs`, `amount_display`,
`currency_unit`). Use it as the source for mapper upgrades.

---

## `api_gateway/mappers/finance/capex/proposal.py`

Fields:
- `amount` (ProposalResponse, ProposalListItemResponse, ProposalHistoryResponse, etc.)
- `capex_amount`, `opex_amount`, `total_cost`
- `budget_shortfall`, `total_budget`, `cost_breakdown` sub-values (raw floats)

State:
- Only `amount` uses `build_amount_fields`. All other monetary fields expose
  raw floats plus ad-hoc display strings (e.g., `format_currency(amount)`).
- List response still emits legacy `amount_display` string but no `_abs`.

Action:
- Extend mapper to generate `{field_abs, field_display, field_currency_unit}`
  for every monetary property (`capex_amount`, `opex_amount`, `budget_shortfall`,
  `total_budget`, etc.).

## `api_gateway/mappers/finance/capex/approval.py`

Fields:
- Rule configs: `min_amount`, `max_amount`
- Request payloads: `budget_requested`, `pending_amount`, `total_capex`, `total_cost`
- Approval cards: `amount`, `amount_display`

State:
- Mix of formatted strings and floats; only `budget_requested_abs` piggybacks off
  proposal mapper data if present.

Action:
- Normalize rule configs to expose absolute thresholds + display values.
- Add `{*_abs, *_display, currency_unit}` for approval request/response fields.

## `api_gateway/mappers/finance/capex/cross_utilization.py`

Fields:
- `requested_amount`, `total_allocated`, `allocated_amount`, `donor_available_budget`

State:
- Raw floats plus `₹{:,}` strings. No currency metadata or `_abs` fields.

Action:
- Emit dual fields for request + allocation responses so UI can rely on mapper
  output instead of reformatting.

## `api_gateway/mappers/finance/capex/aop_mapper.py`

Fields:
- Project/year aggregates: `total_budget`, `planned_amount`, `allocated_amount`,
  `reserved_amount`, `available_amount`, `total_likely`, etc.
- Formatter currently converts absolute rupees to strings with implicit units.

State:
- No `_abs` vs display metadata; units inferred from string (Lacs/Cr).

Action:
- Standardize each reported amount: keep absolute rupees, add `*_display` and
  `*_currency_unit`.

## `api_gateway/mappers/finance/capex/approval_matrix.py`

Fields:
- Level configs contain `min_amount` / `max_amount` inside JSON.

State:
- Mapper passes JSON through untouched (values are whatever DB stored).

Action:
- When serving approval matrices to the builder, ensure each level carries both
  absolute rupees and display metadata so the UI does not guess units.

## Other Related Mappers

- `api_gateway/mappers/workflow/workflow.py` → step metadata currently mirrors
  DB context. After backend normalization, ensure mapper surfaces both absolute
  and display values when summarizing `StepRun`.
- `api_gateway/mappers/finance/capex/attachment.py` (no amounts) – no action.
- Any new mapper should import `BaseDisplayMapper` helpers or the shared
  `currency_utils` to stay consistent.

---

Next Steps:
1. Introduce helper methods in `BaseDisplayMapper` for building `{abs, display, currency}` payloads.
2. Update each mapper listed above to call the helper for every monetary field.
3. Update corresponding contracts (if necessary) to accept the new fields.

