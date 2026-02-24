# Same HOD Auto-Approval (Cross-Util Donor Step)

When the **requesting (source) HOD** and the **contributing (donor) HOD** are the same user, the donor HOD approval step is auto-approved at runtime and does not wait for a manual decision.

## Implementation Summary

The behaviour is implemented in three places:

1. **Strategy** – At approval-chain expansion, the strategy resolves both HODs and stores their user IDs (and a `may_auto_approve` flag) in each donor step’s metadata.
2. **Executor** – When creating step_runs for expanded donor steps, the full step (including metadata) is serialized into each step_run’s `context`, so `context.metadata` contains `requesting_hod_user_id` and `donor_hod_user_id`.
3. **Approval handler** – When waiting for an approval decision, the handler reads those IDs from the step’s metadata; if both are present and equal, it immediately records an approval and returns without waiting for a signal.

## Code References

| Layer        | File | What it does |
|-------------|------|------------------|
| Strategy    | `core_platform/services/workflow/strategies/approval_matrix_strategy.py` | For resolver `donors`: resolves `requesting_hod_user_id` once and `donor_hod_user_id` per donor department; sets `extra_metadata['requesting_hod_user_id']`, `extra_metadata['donor_hod_user_id']`, `extra_metadata['may_auto_approve']` and passes to `_build_step_metadata()`. |
| Executor    | `core_platform/services/workflow/approval_chain_executor.py` | Expanded `ApprovalStep` is serialized with `model_dump()` (includes `metadata`); result is stored in `StepRun.context`. |
| Load step   | `flow/temporal/activities/workflow_persistence.py` | `load_step_for_execution` returns `metadata: context.get("metadata", {})` so the workflow receives step metadata. |
| Handler     | `flow/temporal/workflows/helpers/approval_handler.py` | At start of `wait_for_approval_decision`, reads `requesting_hod_user_id` and `donor_hod_user_id` from `step.metadata`; if both set and equal, auto-approves with comment "Auto-approved: Same person as requesting HOD". |

## If It Does Not Auto-Approve: What to Check

1. **Requesting department in workflow context**  
   Requesting HOD is resolved from `workflow_context.get('requesting_department_id')` and the entity’s department. If `requesting_department_id` is missing or wrong at expansion time, `requesting_hod_user_id` can be `None` and the auto-approval condition will not run.

2. **Donor HOD resolution**  
   Donor HOD is resolved per donor department in the strategy. If role/department data is missing or the resolver returns `None` for that department, `donor_hod_user_id` will be missing and the condition will not run.

3. **Expansion path**  
   Auto-approval only applies when donor steps are created by **approval chain expansion** (ApprovalMatrixStrategy + ApprovalChainExecutor). Steps created by other paths (e.g. a flat list without expansion) may not have this metadata in their step_run context.

4. **Step_run context shape**  
   For the step to receive metadata at runtime, the step_run’s `context` must contain a `metadata` dict. Verify by inspecting the step_run row for the donor HOD step and checking `context.metadata` for `requesting_hod_user_id` and `donor_hod_user_id`.

5. **Logs**  
   - **Strategy** (at expansion): look for  
     `"Donor department {dept_name} ({dept_id}): same HOD as requesting (user_id=...) -> will auto-approve at runtime"`.  
   - **Approval handler** (at runtime): look for  
     `"[APPROVAL-HANDLER] Auto-approving step ... Donor HOD same as requesting HOD"`.  
   If the first log appears but the second does not, metadata may not be reaching the handler (e.g. context not loaded). If neither appears, requesting or donor HOD resolution failed at expansion.
