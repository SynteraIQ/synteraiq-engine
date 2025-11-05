-- ============================================================
-- CHECK APPROVAL MATRIX UNITS AND MATCHING
-- ============================================================

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '📊 ALL BUDGETED APPROVAL MATRICES'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    name,
    priority,
    is_budgeted,
    conditions->>'min_amount' as min_amount,
    conditions->>'max_amount' as max_amount,
    conditions->>'currency' as currency,
    jsonb_array_length(approval_steps) as num_approval_steps,
    is_active
FROM approval_matrices
WHERE is_budgeted = true
  AND is_active = true
ORDER BY 
    (conditions->>'min_amount')::numeric NULLS FIRST;

\echo ''
\echo 'KEY QUESTION: What units are min_amount and max_amount stored in?'
\echo '  - If in Lacs: 300 would match 0-500 range'
\echo '  - If in absolute rupees: 30,000,000 would match >2,500,000 range'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '🔍 TEST: What should 300 Lacs (₹3Cr) match?'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

\echo ''
\echo 'Proposal Amount: 300 Lacs = ₹3 Crores'
\echo ''
\echo 'In Absolute Rupees:'
\echo '  300 Lacs × 100,000 = 30,000,000 rupees'
\echo ''
\echo 'Matrix Ranges (if in absolute rupees):'
\echo '  Small:  0 - 500,000 (0-5L)'
\echo '  Medium: 500,001 - 2,500,000 (5-25L)'
\echo '  Large:  2,500,001+ (>25L)'
\echo ''
\echo '  30,000,000 rupees > 2,500,000'
\echo '  → Should match: LARGE matrix ✅'
\echo ''
\echo 'Matrix Ranges (if in Lacs):'
\echo '  Small:  0 - 5'
\echo '  Medium: 5 - 25'
\echo '  Large:  25+'
\echo ''
\echo '  300 Lacs > 25'
\echo '  → Should match: LARGE matrix ✅'
\echo ''
\echo 'EITHER WAY: 300 Lacs should match LARGE matrix!'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '🎯 WHICH MATRIX WAS MATCHED FOR YOUR PROPOSAL?'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    wd.name as workflow_name,
    wd.workflow_type,
    wd.definition->>'description' as description,
    jsonb_array_length(wd.definition->'steps') as total_steps,
    wd.definition->'steps' as steps_summary
FROM capex_proposals p
JOIN workflow_runs wr ON p.workflow_run_id = wr.id
JOIN workflow_definitions wd ON wr.workflow_definition_id = wd.id
WHERE p.id = '29bca069-440f-49b4-9b1b-4bee3ba93180';

\echo ''
\echo 'Check the workflow_name - does it make sense for ₹3Cr proposal?'
\echo ''

\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
\echo '📝 APPROVAL STEPS FOR THIS PROPOSAL'
\echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'

SELECT 
    sr.name as step_name,
    sr.step_type,
    sr.status,
    sr.config->>'level' as level,
    sr.assigned_to
FROM capex_proposals p
JOIN step_runs sr ON sr.workflow_run_id = p.workflow_run_id
WHERE p.id = '29bca069-440f-49b4-9b1b-4bee3ba93180'
  AND sr.step_type = 'approval'
ORDER BY (sr.config->>'level')::int;

\echo ''
\echo 'For ₹3Cr (300 Lacs) budgeted proposal, expected:'
\echo '  ✅ Level 1: HOD Approval'
\echo '  ✅ Level 2: VP Approval'
\echo '  ✅ Level 3: CFO Approval (large amount)'
\echo ''
\echo 'How many approval levels do you see?'
\echo ''

