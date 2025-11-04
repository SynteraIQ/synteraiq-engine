-- ============================================
-- Budget Tracking Migration Verification
-- ============================================

-- 1. Verify new columns exist
\d aop_project_years

-- Should show:
-- allocated_amount | numeric(15,2) | not null | 0
-- reserved_amount  | numeric(15,2) | not null | 0

-- 2. Check for any existing data
SELECT 
    ap.name as project_name,
    apy.fiscal_year,
    apy.planned / 100000 as planned_L,
    apy.allocated_amount / 100000 as allocated_L,
    apy.reserved_amount / 100000 as reserved_L,
    apy.actuals_till_date / 100000 as actuals_L,
    (apy.planned - apy.allocated_amount - apy.reserved_amount - apy.actuals_till_date) / 100000 as available_L
FROM aop_project_years apy
JOIN aop_projects ap ON apy.project_id = ap.id
WHERE apy.fiscal_year = 2025
ORDER BY ap.name;

-- 3. Check budget_allocations table
SELECT 
    ap.name as project_name,
    ba.fiscal_year,
    ba.total_budget / 100000 as total_L,
    ba.allocated_amount / 100000 as allocated_L,
    ba.reserved / 100000 as reserved_L,
    ba.spent_amount / 100000 as spent_L,
    ba.available_budget / 100000 as available_L
FROM budget_allocations ba
JOIN aop_projects ap ON ba.aop_project_id = ap.id
WHERE ba.fiscal_year = 2025
AND ba.is_active = true
ORDER BY ap.name;

