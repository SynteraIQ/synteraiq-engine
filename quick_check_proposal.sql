-- Quick check: Is this proposal budgeted or unbudgeted?

SELECT 
    proposal_no,
    name,
    category,
    amount,
    currency,
    aop_project_id,
    status
FROM capex_proposals
WHERE id = '29bca069-440f-49b4-9b1b-4bee3ba93180';

