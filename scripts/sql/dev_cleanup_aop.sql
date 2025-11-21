-- ============================================================================
-- Quick AOP Cleanup for Development/Testing
-- ============================================================================
-- Purpose: Fast cleanup of all AOP data for fresh testing
-- Environment: DEVELOPMENT ONLY - DO NOT RUN IN PRODUCTION!
-- ============================================================================

-- Safety check: Uncomment the line below to confirm this is development
-- SET application_name = 'dev_cleanup_confirmed';

BEGIN;

-- ============================================================================
-- Quick Stats BEFORE Cleanup
-- ============================================================================
DO $$
DECLARE
    v_projects INT;
    v_years INT;
    v_allocations INT;
    v_proposals INT;
    v_reservations INT;
BEGIN
    SELECT COUNT(*) INTO v_projects FROM aop_projects WHERE deleted_at IS NULL;
    SELECT COUNT(*) INTO v_years FROM aop_project_years;
    SELECT COUNT(*) INTO v_allocations FROM budget_allocations WHERE aop_project_id IS NOT NULL AND deleted_at IS NULL;
    SELECT COUNT(*) INTO v_proposals FROM capex_proposals WHERE aop_project_id IS NOT NULL AND deleted_at IS NULL;
    SELECT COUNT(*) INTO v_reservations FROM budget_reservations WHERE deleted_at IS NULL;

    RAISE NOTICE '=== BEFORE CLEANUP ===';
    RAISE NOTICE 'AOP Projects: %', v_projects;
    RAISE NOTICE 'Project Years: %', v_years;
    RAISE NOTICE 'Budget Allocations: %', v_allocations;
    RAISE NOTICE 'Proposals: %', v_proposals;
    RAISE NOTICE 'Budget Reservations: %', v_reservations;
END $$;

-- ============================================================================
-- HARD DELETE (Complete Removal)
-- ============================================================================

-- 1. Delete audit trails
DELETE FROM capex_budget_movements
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);

-- 2. Delete budget reservations
DELETE FROM budget_reservations
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);

-- 3. Delete cross-utilization allocations
DELETE FROM cross_utilization_allocations
WHERE source_aop_project_id IS NOT NULL
   OR target_aop_project_id IS NOT NULL;

-- 4. Delete budget allocations
DELETE FROM budget_allocations
WHERE aop_project_id IS NOT NULL;

-- 5. Delete proposals
DELETE FROM capex_proposals
WHERE aop_project_id IS NOT NULL;

-- 6. Delete upload history
DELETE FROM aop_upload_history;

-- 7. Delete project years
DELETE FROM aop_project_years;

-- 8. Delete projects
DELETE FROM aop_projects;

-- ============================================================================
-- Quick Stats AFTER Cleanup
-- ============================================================================
DO $$
DECLARE
    v_projects INT;
    v_years INT;
    v_allocations INT;
    v_proposals INT;
    v_reservations INT;
BEGIN
    SELECT COUNT(*) INTO v_projects FROM aop_projects;
    SELECT COUNT(*) INTO v_years FROM aop_project_years;
    SELECT COUNT(*) INTO v_allocations FROM budget_allocations WHERE aop_project_id IS NOT NULL;
    SELECT COUNT(*) INTO v_proposals FROM capex_proposals WHERE aop_project_id IS NOT NULL;
    SELECT COUNT(*) INTO v_reservations FROM budget_reservations;

    RAISE NOTICE '=== AFTER CLEANUP ===';
    RAISE NOTICE 'AOP Projects: %', v_projects;
    RAISE NOTICE 'Project Years: %', v_years;
    RAISE NOTICE 'Budget Allocations: %', v_allocations;
    RAISE NOTICE 'Proposals: %', v_proposals;
    RAISE NOTICE 'Budget Reservations: %', v_reservations;

    IF v_projects > 0 OR v_years > 0 OR v_allocations > 0 THEN
        RAISE EXCEPTION 'Cleanup incomplete! Rolling back.';
    ELSE
        RAISE NOTICE '✓ Cleanup successful! All AOP data removed.';
    END IF;
END $$;

COMMIT;

-- Reset sequences (optional - use if you want IDs to start from 1 again)
-- ALTER SEQUENCE aop_projects_id_seq RESTART WITH 1;
-- ALTER SEQUENCE aop_project_years_id_seq RESTART WITH 1;

SELECT '✓ AOP cleanup complete! Database is ready for fresh testing.' as status;
