-- ============================================================
-- VERIFICATION SCRIPT FOR LATEST UNBUDGETED PROPOSAL
-- ============================================================

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '📋 1. LATEST PROPOSAL DETAILS'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    id,
    proposal_no,
    name,
    category,
    amount,
    currency,
    status,
    priority,
    is_locked,
    aop_project_id,
    department_id,
    workflow_run_id,
    created_at,
    submitted_at,
    submitted_by
FROM capex_proposals
WHERE category = 'unbudgeted'
ORDER BY created_at DESC
LIMIT 1;

\echo ''
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '💰 2. BUDGET ALLOCATIONS (Should be NONE for unbudgeted)'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

WITH latest AS (
    SELECT id FROM capex_proposals 
    WHERE category = 'unbudgeted'
    ORDER BY created_at DESC LIMIT 1
)
SELECT 
    ba.id,
    ba.reserved,
    ba.allocated_amount,
    ba.available_budget,
    ba.department_id,
    ba.fiscal_year
FROM budget_allocations ba
JOIN latest l ON ba.department_id IN (
    SELECT department_id FROM capex_proposals WHERE id = l.id
)
WHERE ba.fiscal_year = EXTRACT(YEAR FROM CURRENT_DATE)::int
LIMIT 5;

\echo ''
\echo 'Expected: Empty result (unbudgeted proposals dont reserve budget)'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '📝 3. BUDGET MOVEMENTS (Should be NONE for unbudgeted)'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

WITH latest AS (
    SELECT id FROM capex_proposals 
    WHERE category = 'unbudgeted'
    ORDER BY created_at DESC LIMIT 1
)
SELECT 
    movement_type,
    amount,
    currency,
    before_reserved,
    after_reserved,
    before_allocated,
    after_allocated,
    reason,
    performed_at
FROM capex_budget_movements
WHERE proposal_id IN (SELECT id FROM latest)
ORDER BY performed_at DESC;

\echo ''
\echo 'Expected: Empty result (unbudgeted proposals have no budget movements)'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '🔄 4. WORKFLOW RUN (If submitted)'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

WITH latest AS (
    SELECT id, workflow_run_id FROM capex_proposals 
    WHERE category = 'unbudgeted'
    ORDER BY created_at DESC LIMIT 1
)
SELECT 
    wr.id as workflow_run_id,
    wr.status as workflow_status,
    wr.progress_percentage,
    wd.name as workflow_name,
    wd.workflow_type,
    wr.started_at,
    wr.completed_at
FROM workflow_runs wr
JOIN latest l ON wr.id = l.workflow_run_id
LEFT JOIN workflow_definitions wd ON wr.workflow_definition_id = wd.id;

\echo ''
\echo 'Expected: If proposal is draft, no workflow run'
\echo '          If proposal is submitted, workflow run exists with status=running'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '📊 5. WORKFLOW STEPS (If submitted)'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

WITH latest AS (
    SELECT workflow_run_id FROM capex_proposals 
    WHERE category = 'unbudgeted'
    ORDER BY created_at DESC LIMIT 1
)
SELECT 
    sr.step_id,
    sr.name as step_name,
    sr.step_type,
    sr.status as step_status,
    sr.config->>'level' as approval_level,
    sr.config->>'assignment_type' as assignment_type,
    sr.assigned_to,
    sr.created_at,
    sr.completed_at
FROM step_runs sr
JOIN latest l ON sr.workflow_run_id = l.workflow_run_id
ORDER BY sr.created_at;

\echo ''
\echo 'Expected: Trigger step (completed) + Approval steps based on unbudgeted matrix'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '✅ VERIFICATION SUMMARY'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo ''
\echo 'For UNBUDGETED Proposal:'
\echo '  ✅ Proposal created with category=unbudgeted'
\echo '  ✅ No budget reservations (reserved_amount = 0)'
\echo '  ✅ No budget movements'
\echo '  ✅ aop_project_id should be NULL'
\echo '  ✅ If submitted: Workflow matches "Unbudgeted" approval matrix'
\echo '  ✅ If submitted: Approval steps created (typically HOD → VP)'
\echo ''

