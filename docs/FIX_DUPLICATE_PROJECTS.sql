-- Fix Duplicate Project Years
-- Run this if you need to clean up duplicate project year records

-- Option 1: Delete ALL AOP project years (if you want fresh start)
-- DELETE FROM aop_project_years;

-- Option 2: Keep only the most recent for each project+year combo
DELETE FROM aop_project_years
WHERE id NOT IN (
    SELECT DISTINCT ON (project_id, fiscal_year) id
    FROM aop_project_years
    ORDER BY project_id, fiscal_year, created_at DESC
);

-- Option 3: Delete specific duplicate
-- DELETE FROM aop_project_years 
-- WHERE project_id = '090509e7-454a-4104-8ae6-00adaf50f734' 
--   AND fiscal_year = 2025;

-- Verify no duplicates remain
SELECT project_id, fiscal_year, COUNT(*) as count
FROM aop_project_years
GROUP BY project_id, fiscal_year
HAVING COUNT(*) > 1;

-- Should return 0 rows

