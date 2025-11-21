-- ============================================================================
-- AOP Data Cleanup Script
-- ============================================================================
-- Purpose: Clean up AOP projects, budgets, proposals, and related data
--
-- IMPORTANT: This script will DELETE data. Review carefully before running!
--
-- Order of deletion respects foreign key constraints:
--   1. Budget reservations (references budget_allocations, proposals)
--   2. Budget movements (audit trail for budget changes)
--   3. Budget allocations (references aop_projects)
--   4. Proposals (references aop_projects)
--   5. AOP project years (references aop_projects)
--   6. AOP upload history
--   7. AOP projects
-- ============================================================================

-- ============================================================================
-- OPTION 1: SOFT DELETE (Recommended - preserves audit trail)
-- ============================================================================
-- Sets deleted_at timestamps instead of hard deleting records
-- Allows recovery if needed

BEGIN;

-- Soft delete proposals linked to AOP projects
UPDATE capex_proposals
SET
    deleted_at = NOW(),
    deleted_by = '00000000-0000-0000-0000-000000000000'  -- System cleanup
WHERE
    aop_project_id IS NOT NULL
    AND deleted_at IS NULL;

-- Soft delete budget reservations for AOP-related budgets
UPDATE budget_reservations
SET
    deleted_at = NOW(),
    status = 'released',
    released_at = NOW()
WHERE
    budget_allocation_id IN (
        SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
    )
    AND deleted_at IS NULL;

-- Soft delete budget allocations for AOP projects
UPDATE budget_allocations
SET
    deleted_at = NOW(),
    deleted_by = '00000000-0000-0000-0000-000000000000'  -- System cleanup
WHERE
    aop_project_id IS NOT NULL
    AND deleted_at IS NULL;

-- Soft delete AOP projects (cascades to years via application logic)
UPDATE aop_projects
SET
    deleted_at = NOW(),
    deleted_by = '00000000-0000-0000-0000-000000000000'  -- System cleanup
WHERE
    deleted_at IS NULL;

-- Note: AOP project years don't have deleted_at, so they remain
-- The VIEW aop_project_years_with_budget filters them out via project.deleted_at

SELECT
    'Soft delete complete!' as status,
    (SELECT COUNT(*) FROM aop_projects WHERE deleted_at IS NOT NULL) as deleted_projects,
    (SELECT COUNT(*) FROM budget_allocations WHERE deleted_at IS NOT NULL) as deleted_allocations,
    (SELECT COUNT(*) FROM capex_proposals WHERE deleted_at IS NOT NULL AND aop_project_id IS NOT NULL) as deleted_proposals;

COMMIT;

-- ============================================================================
-- OPTION 2: HARD DELETE (Permanent - cannot be recovered!)
-- ============================================================================
-- Completely removes all records from database
-- ⚠️ WARNING: This is irreversible! Use with extreme caution!

-- BEGIN;

-- -- 1. Delete budget movements (audit trail)
-- DELETE FROM capex_budget_movements
-- WHERE budget_allocation_id IN (
--     SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
-- );

-- -- 2. Delete budget reservations
-- DELETE FROM budget_reservations
-- WHERE budget_allocation_id IN (
--     SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
-- );

-- -- 3. Delete budget allocations
-- DELETE FROM budget_allocations
-- WHERE aop_project_id IS NOT NULL;

-- -- 4. Delete proposals linked to AOP projects
-- DELETE FROM capex_proposals
-- WHERE aop_project_id IS NOT NULL;

-- -- 5. Delete cross-utilization allocations for AOP projects
-- DELETE FROM cross_utilization_allocations
-- WHERE source_aop_project_id IS NOT NULL
--     OR target_aop_project_id IS NOT NULL;

-- -- 6. Delete AOP project years
-- DELETE FROM aop_project_years;

-- -- 7. Delete AOP upload history
-- DELETE FROM aop_upload_history;

-- -- 8. Delete AOP projects
-- DELETE FROM aop_projects;

-- SELECT
--     'Hard delete complete!' as status,
--     (SELECT COUNT(*) FROM aop_projects) as remaining_projects,
--     (SELECT COUNT(*) FROM aop_project_years) as remaining_years,
--     (SELECT COUNT(*) FROM budget_allocations WHERE aop_project_id IS NOT NULL) as remaining_allocations;

-- COMMIT;

-- ============================================================================
-- OPTION 3: SELECTIVE CLEANUP (By Fiscal Year)
-- ============================================================================
-- Clean up specific fiscal year only

-- BEGIN;

-- -- Example: Clean up FY2025 only
-- WITH fy2025_projects AS (
--     SELECT id FROM aop_projects WHERE fiscal_year = 2025
-- )
-- UPDATE capex_proposals
-- SET deleted_at = NOW()
-- WHERE aop_project_id IN (SELECT id FROM fy2025_projects)
--   AND deleted_at IS NULL;

-- UPDATE budget_allocations
-- SET deleted_at = NOW()
-- WHERE aop_project_id IN (SELECT id FROM fy2025_projects)
--   AND deleted_at IS NULL;

-- UPDATE aop_projects
-- SET deleted_at = NOW()
-- WHERE fiscal_year = 2025
--   AND deleted_at IS NULL;

-- DELETE FROM aop_project_years WHERE fiscal_year = 2025;

-- COMMIT;

-- ============================================================================
-- OPTION 4: SELECTIVE CLEANUP (By Department)
-- ============================================================================
-- Clean up specific department only

-- BEGIN;

-- -- Replace with actual department_id
-- WITH dept_projects AS (
--     SELECT id FROM aop_projects WHERE department_id = '550e8400-e29b-41d4-a716-446655440000'
-- )
-- UPDATE capex_proposals
-- SET deleted_at = NOW()
-- WHERE aop_project_id IN (SELECT id FROM dept_projects)
--   AND deleted_at IS NULL;

-- UPDATE budget_allocations
-- SET deleted_at = NOW()
-- WHERE aop_project_id IN (SELECT id FROM dept_projects)
--   AND deleted_at IS NULL;

-- UPDATE aop_projects
-- SET deleted_at = NOW()
-- WHERE department_id = '550e8400-e29b-41d4-a716-446655440000'
--   AND deleted_at IS NULL;

-- COMMIT;

-- ============================================================================
-- VERIFICATION QUERIES
-- ============================================================================
-- Run these to verify cleanup results

-- Count active (non-deleted) records
SELECT
    'Active Records After Cleanup' as category,
    (SELECT COUNT(*) FROM aop_projects WHERE deleted_at IS NULL) as active_projects,
    (SELECT COUNT(*) FROM aop_project_years) as total_years,
    (SELECT COUNT(*) FROM budget_allocations WHERE aop_project_id IS NOT NULL AND deleted_at IS NULL) as active_allocations,
    (SELECT COUNT(*) FROM budget_reservations WHERE deleted_at IS NULL) as active_reservations,
    (SELECT COUNT(*) FROM capex_proposals WHERE aop_project_id IS NOT NULL AND deleted_at IS NULL) as active_proposals;

-- Count deleted (soft-deleted) records
SELECT
    'Soft-Deleted Records' as category,
    (SELECT COUNT(*) FROM aop_projects WHERE deleted_at IS NOT NULL) as deleted_projects,
    (SELECT COUNT(*) FROM budget_allocations WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL) as deleted_allocations,
    (SELECT COUNT(*) FROM capex_proposals WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL) as deleted_proposals;

-- Show remaining AOP projects by fiscal year
SELECT
    fiscal_year,
    COUNT(*) as project_count,
    SUM(CASE WHEN deleted_at IS NULL THEN 1 ELSE 0 END) as active_count,
    SUM(CASE WHEN deleted_at IS NOT NULL THEN 1 ELSE 0 END) as deleted_count
FROM aop_projects
GROUP BY fiscal_year
ORDER BY fiscal_year DESC;

-- Show budget allocation summary
SELECT
    ba.fiscal_year,
    COUNT(*) as allocation_count,
    SUM(ba.total_budget) as total_budget,
    SUM(ba.allocated_amount) as total_allocated,
    SUM(ba.reserved) as total_reserved,
    SUM(ba.spent_amount) as total_spent
FROM budget_allocations ba
WHERE ba.aop_project_id IS NOT NULL
  AND ba.deleted_at IS NULL
GROUP BY ba.fiscal_year
ORDER BY ba.fiscal_year DESC;

-- ============================================================================
-- RECOVERY QUERIES (Undo Soft Delete)
-- ============================================================================
-- Use these to recover soft-deleted data if needed

-- Recover all AOP data
-- BEGIN;

-- UPDATE aop_projects
-- SET
--     deleted_at = NULL,
--     deleted_by = NULL
-- WHERE deleted_at IS NOT NULL;

-- UPDATE budget_allocations
-- SET
--     deleted_at = NULL,
--     deleted_by = NULL
-- WHERE aop_project_id IS NOT NULL
--   AND deleted_at IS NOT NULL;

-- UPDATE capex_proposals
-- SET
--     deleted_at = NULL,
--     deleted_by = NULL
-- WHERE aop_project_id IS NOT NULL
--   AND deleted_at IS NOT NULL;

-- UPDATE budget_reservations
-- SET
--     deleted_at = NULL,
--     status = 'active'
-- WHERE budget_allocation_id IN (
--     SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
-- )
-- AND deleted_at IS NOT NULL;

-- COMMIT;

-- ============================================================================
-- NOTES
-- ============================================================================
--
-- 1. SOFT DELETE is recommended for production environments
--    - Preserves audit trail
--    - Allows recovery
--    - Filtered by application logic
--
-- 2. HARD DELETE should only be used for:
--    - Development/testing environments
--    - Complete data resets
--    - After confirming soft-deleted data is no longer needed
--
-- 3. Always backup before running cleanup scripts:
--    pg_dump -h localhost -U postgres -d synteraiq_engine > backup_$(date +%Y%m%d_%H%M%S).sql
--
-- 4. Foreign key relationships:
--    aop_projects (parent)
--      ├── aop_project_years (cascade delete via FK)
--      ├── budget_allocations (aop_project_id)
--      ├── capex_proposals (aop_project_id)
--      └── cross_utilization_allocations (source/target)
--
-- 5. Soft delete fields:
--    - deleted_at: timestamp (NULL = active, NOT NULL = deleted)
--    - deleted_by: UUID of user who deleted (or system UUID)
--
-- 6. Budget reservations have status field:
--    - 'active': Currently reserved
--    - 'released': Released/cancelled
--    - 'converted': Converted to allocation (proposal approved)
--
-- ============================================================================
