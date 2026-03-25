-- Regression checks after migration 20260325_ba_partial_uq + backfill.
-- Run with: psql "$DATABASE_URL" -f scripts/sql/verify_budget_allocations.sql

-- 1) AOP project years with planned > 0 but no active BudgetAllocation (should be 0 after backfill)
SELECT COUNT(*) AS missing_allocations_planned_positive
FROM aop_project_years apy
JOIN aop_projects ap ON apy.project_id = ap.id
LEFT JOIN budget_allocations ba
  ON ba.aop_project_id = apy.project_id
  AND ba.fiscal_year = apy.fiscal_year
  AND ba.is_active = TRUE
WHERE apy.planned > 0
  AND ba.id IS NULL;

-- 2) Duplicate (aop_project_id, fiscal_year) among active rows (must be 0)
SELECT ba.aop_project_id, ba.fiscal_year, COUNT(*) AS cnt
FROM budget_allocations ba
WHERE ba.aop_project_id IS NOT NULL
  AND ba.is_active = TRUE
GROUP BY ba.aop_project_id, ba.fiscal_year
HAVING COUNT(*) > 1;

-- 3) Two projects same department, same FY: both should have rows (spot-check by department)
-- Replace :fy with a fiscal year, e.g. 2026
-- SELECT ap.department_id, apy.fiscal_year, COUNT(DISTINCT ap.id) AS projects,
--        COUNT(ba.id) AS allocation_rows
-- FROM aop_projects ap
-- JOIN aop_project_years apy ON apy.project_id = ap.id AND apy.planned > 0
-- LEFT JOIN budget_allocations ba ON ba.aop_project_id = ap.id AND ba.fiscal_year = apy.fiscal_year
-- WHERE apy.fiscal_year = 2026
-- GROUP BY ap.department_id, apy.fiscal_year
-- HAVING COUNT(DISTINCT ap.id) > 1
-- ORDER BY projects DESC
-- LIMIT 10;
