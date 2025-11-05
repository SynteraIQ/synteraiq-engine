-- ============================================================
-- DEBUG: Why did 300 Lacs match the wrong matrix?
-- ============================================================

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '1. PROPOSAL AMOUNT'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    proposal_no,
    name,
    category,
    amount,
    currency,
    status
FROM capex_proposals
WHERE id = '29bca069-440f-49b4-9b1b-4bee3ba93180';

\echo ''
\echo 'CONVERSION LOGIC:'
\echo '  If currency = "Lacs": amount × 100,000'
\echo '  300 Lacs × 100,000 = 30,000,000 rupees'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '2. ALL BUDGETED MATRICES (with ranges in absolute rupees)'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    name,
    priority,
    conditions->>'min_amount' as min_amount,
    conditions->>'max_amount' as max_amount,
    CASE 
        WHEN (conditions->>'min_amount')::numeric IS NULL THEN 'No min'
        ELSE (conditions->>'min_amount')::numeric::text
    END as min_rupees,
    CASE 
        WHEN (conditions->>'max_amount')::numeric IS NULL THEN 'No max'
        ELSE (conditions->>'max_amount')::numeric::text
    END as max_rupees,
    jsonb_array_length(approval_steps) as num_steps
FROM approval_matrices
WHERE is_budgeted = true
  AND is_active = true
ORDER BY priority;

\echo ''
\echo 'For 30,000,000 rupees, which matrix should match?'
\echo '  Check: min_amount <= 30,000,000 AND (max_amount >= 30,000,000 OR max_amount IS NULL)'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '3. WHICH MATRIX WAS ACTUALLY MATCHED?'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    wd.name as workflow_name,
    wd.description,
    jsonb_array_length(wd.definition->'steps') as total_steps,
    am.name as matrix_name,
    am.priority,
    am.conditions->>'min_amount' as matrix_min,
    am.conditions->>'max_amount' as matrix_max
FROM capex_proposals p
JOIN workflow_runs wr ON p.workflow_run_id = wr.id
JOIN workflow_definitions wd ON wr.workflow_definition_id = wd.id
LEFT JOIN approval_matrices am ON am.name = SPLIT_PART(wd.name, ' - ', 1)
WHERE p.id = '29bca069-440f-49b4-9b1b-4bee3ba93180';

\echo ''
\echo 'This shows which matrix was matched and its conditions'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '4. APPROVAL STEPS CREATED'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    sr.name as step_name,
    sr.step_type,
    sr.status,
    sr.config->>'level' as level
FROM capex_proposals p
JOIN step_runs sr ON sr.workflow_run_id = p.workflow_run_id
WHERE p.id = '29bca069-440f-49b4-9b1b-4bee3ba93180'
ORDER BY sr.created_at;

\echo ''
\echo 'Count the approval steps (exclude trigger):'
\echo '  1 approval = Small matrix (0-5L)'
\echo '  2 approvals = Medium matrix (5-25L)'
\echo '  3+ approvals = Large matrix (>25L)'
\echo ''

