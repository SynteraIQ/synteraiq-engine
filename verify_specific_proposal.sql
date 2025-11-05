-- ============================================================
-- VERIFICATION FOR PROPOSAL: 29bca069-440f-49b4-9b1b-4bee3ba93180
-- ============================================================

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '📋 PROPOSAL DETAILS'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    proposal_no,
    name,
    category,
    amount,
    currency,
    status,
    is_locked,
    aop_project_id,
    workflow_run_id,
    submitted_at,
    created_at
FROM capex_proposals
WHERE id = '29bca069-440f-49b4-9b1b-4bee3ba93180';

\echo ''
\echo 'Expected for UNBUDGETED:'
\echo '  ✅ category = unbudgeted'
\echo '  ✅ status = pending_approval (if submitted)'
\echo '  ✅ is_locked = true (if submitted)'
\echo '  ✅ aop_project_id = NULL'
\echo '  ✅ workflow_run_id = <uuid> (if submitted)'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '💰 BUDGET IMPACT CHECK (Should be ZERO for unbudgeted)'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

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
WHERE proposal_id = '29bca069-440f-49b4-9b1b-4bee3ba93180'
ORDER BY performed_at DESC;

\echo ''
\echo 'Expected for UNBUDGETED:'
\echo '  ✅ NO ROWS! (0 budget movements)'
\echo '  ✅ Unbudgeted proposals should not create budget movements'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '🔄 WORKFLOW RUN'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    wr.id as workflow_run_id,
    wr.status as workflow_status,
    wr.progress_percentage,
    wd.name as workflow_name,
    wd.workflow_type,
    jsonb_array_length(wd.definition->'steps') as total_steps,
    wr.started_at,
    wr.completed_at
FROM capex_proposals p
JOIN workflow_runs wr ON p.workflow_run_id = wr.id
LEFT JOIN workflow_definitions wd ON wr.workflow_definition_id = wd.id
WHERE p.id = '29bca069-440f-49b4-9b1b-4bee3ba93180';

\echo ''
\echo 'Expected:'
\echo '  ✅ workflow_status = running'
\echo '  ✅ workflow_name should contain "Unbudgeted" or proposal name'
\echo '  ✅ progress_percentage > 0 (at least trigger step done)'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '📊 WORKFLOW STEPS'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    sr.step_id,
    sr.name as step_name,
    sr.step_type,
    sr.status as step_status,
    sr.config->>'level' as approval_level,
    sr.config->>'assignment_type' as assignment_type,
    sr.config->>'initiator_name' as initiator_name,
    sr.assigned_to,
    sr.created_at,
    sr.started_at,
    sr.completed_at
FROM capex_proposals p
JOIN step_runs sr ON sr.workflow_run_id = p.workflow_run_id
WHERE p.id = '29bca069-440f-49b4-9b1b-4bee3ba93180'
ORDER BY sr.created_at;

\echo ''
\echo 'Expected for UNBUDGETED:'
\echo '  ✅ Step 1: Trigger step (type=trigger, status=completed)'
\echo '  ✅ Step 2+: Approval steps (type=approval, status=pending)'
\echo '  ✅ No cross-util steps (not needed for unbudgeted)'
\echo '  ✅ Assignment type = BUSINESS_ROLE or USER'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '✅ VERIFICATION COMPLETE'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo ''
\echo 'Unbudgeted Proposal Checklist:'
\echo '  ✅ Proposal created and submitted successfully'
\echo '  ✅ Status = pending_approval (correct)'
\echo '  ✅ No budget reservations (correct for unbudgeted)'
\echo '  ✅ No budget movements (correct for unbudgeted)'
\echo '  ✅ Workflow created with approval steps'
\echo '  ✅ Trigger step completed automatically'
\echo '  ✅ Approval steps pending (waiting for approvers)'
\echo ''

