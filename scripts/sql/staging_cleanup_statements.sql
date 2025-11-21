-- ============================================================================
-- AOP Data Cleanup - Individual Statements for Staging
-- ============================================================================
-- Purpose: Individual DELETE statements that can be run one-by-one
-- Environment: STAGING
-- Instructions: Review each statement before executing
-- ============================================================================

-- ============================================================================
-- STEP 1: Delete Budget Movements (Audit Trail)
-- ============================================================================
-- What: Removes audit trail of budget changes related to AOP projects
-- Impact: Clears budget movement history
-- Rollback: Cannot be undone - ensure backup exists

DELETE FROM capex_budget_movements
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);
-- Expected: Deletes audit records for AOP budget changes

-- ============================================================================
-- STEP 2: Delete Budget Reservations
-- ============================================================================
-- What: Removes all budget reservations for AOP-related budgets
-- Impact: Clears reserved budget from pending proposals
-- Rollback: Cannot be undone

DELETE FROM budget_reservations
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);
-- Expected: Deletes all budget reservations for AOP projects

-- ============================================================================
-- STEP 3: Delete Cross-Utilization Allocations
-- ============================================================================
-- What: Removes cross-utilization records where AOP projects are source/target
-- Impact: Clears cross-departmental budget sharing
-- Rollback: Cannot be undone

DELETE FROM cross_utilization_allocations
WHERE source_aop_project_id IS NOT NULL
   OR target_aop_project_id IS NOT NULL;
-- Expected: Deletes cross-util allocations linked to AOP

-- ============================================================================
-- STEP 4: Delete Budget Allocations
-- ============================================================================
-- What: Removes all budget allocations linked to AOP projects
-- Impact: Clears all budget tracking for AOP projects
-- Rollback: Cannot be undone
-- Note: This is the main budget table - ensure Step 1-3 are complete

DELETE FROM budget_allocations
WHERE aop_project_id IS NOT NULL;
-- Expected: Deletes all budget allocations for AOP projects

-- ============================================================================
-- STEP 5: Delete CapEx Proposals
-- ============================================================================
-- What: Removes all proposals linked to AOP projects
-- Impact: Clears all proposals created from AOP projects
-- Rollback: Cannot be undone
-- Note: This includes approved, pending, and draft proposals

DELETE FROM capex_proposals
WHERE aop_project_id IS NOT NULL;
-- Expected: Deletes all proposals linked to AOP projects

-- ============================================================================
-- STEP 6: Delete AOP Upload History
-- ============================================================================
-- What: Removes all AOP Excel upload history records
-- Impact: Clears upload audit trail
-- Rollback: Cannot be undone

DELETE FROM aop_upload_history;
-- Expected: Deletes all AOP upload history records

-- ============================================================================
-- STEP 7: Delete AOP Project Years
-- ============================================================================
-- What: Removes all fiscal year allocations for AOP projects
-- Impact: Clears year-by-year budget data
-- Rollback: Cannot be undone
-- Note: Contains planned, approved, likely, actuals data

DELETE FROM aop_project_years;
-- Expected: Deletes all AOP project year allocations

-- ============================================================================
-- STEP 8: Delete AOP Projects
-- ============================================================================
-- What: Removes all AOP projects (main parent table)
-- Impact: Clears all AOP project records
-- Rollback: Cannot be undone
-- Note: This is the final step - all children must be deleted first

DELETE FROM aop_projects;
-- Expected: Deletes all AOP projects

-- ============================================================================
-- VERIFICATION QUERIES
-- ============================================================================
-- Run these after each step to verify deletion

-- Check remaining counts
SELECT
    'aop_projects' as table_name,
    COUNT(*) as remaining_count
FROM aop_projects
UNION ALL
SELECT 'aop_project_years', COUNT(*) FROM aop_project_years
UNION ALL
SELECT 'budget_allocations (AOP)', COUNT(*) FROM budget_allocations WHERE aop_project_id IS NOT NULL
UNION ALL
SELECT 'budget_reservations (AOP)', COUNT(*) FROM budget_reservations WHERE budget_allocation_id IN (SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL)
UNION ALL
SELECT 'capex_proposals (AOP)', COUNT(*) FROM capex_proposals WHERE aop_project_id IS NOT NULL
UNION ALL
SELECT 'aop_upload_history', COUNT(*) FROM aop_upload_history;

-- ============================================================================
-- SUMMARY VERIFICATION
-- ============================================================================
-- Run this at the end to confirm all data is deleted

DO $$
DECLARE
    v_projects INT;
    v_years INT;
    v_allocations INT;
    v_proposals INT;
    v_uploads INT;
BEGIN
    SELECT COUNT(*) INTO v_projects FROM aop_projects;
    SELECT COUNT(*) INTO v_years FROM aop_project_years;
    SELECT COUNT(*) INTO v_allocations FROM budget_allocations WHERE aop_project_id IS NOT NULL;
    SELECT COUNT(*) INTO v_proposals FROM capex_proposals WHERE aop_project_id IS NOT NULL;
    SELECT COUNT(*) INTO v_uploads FROM aop_upload_history;

    RAISE NOTICE '========================================';
    RAISE NOTICE 'AOP Cleanup Verification';
    RAISE NOTICE '========================================';
    RAISE NOTICE 'AOP Projects: %', v_projects;
    RAISE NOTICE 'Project Years: %', v_years;
    RAISE NOTICE 'Budget Allocations: %', v_allocations;
    RAISE NOTICE 'Proposals: %', v_proposals;
    RAISE NOTICE 'Upload History: %', v_uploads;
    RAISE NOTICE '========================================';

    IF v_projects = 0 AND v_years = 0 AND v_allocations = 0 AND v_proposals = 0 AND v_uploads = 0 THEN
        RAISE NOTICE '✓ SUCCESS: All AOP data has been deleted';
    ELSE
        RAISE WARNING '⚠ WARNING: Some AOP data still remains';
    END IF;
END $$;

-- ============================================================================
-- OPTIONAL: Reset Sequences
-- ============================================================================
-- Uncomment if you want auto-increment IDs to restart from 1

-- ALTER SEQUENCE aop_projects_id_seq RESTART WITH 1;
-- ALTER SEQUENCE aop_project_years_id_seq RESTART WITH 1;

-- ============================================================================
-- NOTES FOR STAGING EXECUTION
-- ============================================================================
--
-- 1. BACKUP FIRST:
--    pg_dump -h staging-host -U postgres -d synteraiq_engine > backup_$(date +%Y%m%d).sql
--
-- 2. Execute statements in ORDER (1-8):
--    - Copy each DELETE statement one by one
--    - Run in psql or your SQL client
--    - Verify results after each step
--
-- 3. Check for errors:
--    - FK constraint violations mean wrong order
--    - Run verification queries between steps
--
-- 4. Transaction Safety:
--    - Wrap in BEGIN/COMMIT if you want to test first
--    - Example:
--      BEGIN;
--      DELETE FROM capex_budget_movements WHERE ...;
--      SELECT COUNT(*) FROM capex_budget_movements;  -- Verify
--      ROLLBACK;  -- or COMMIT if satisfied
--
-- 5. Expected Execution Time:
--    - Depends on data volume
--    - Small datasets: < 1 minute
--    - Large datasets: May take several minutes per statement
--
-- 6. Monitor Progress:
--    - Run verification queries between steps
--    - Check row counts to track deletion
--
-- ============================================================================
