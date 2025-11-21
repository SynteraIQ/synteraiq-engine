-- ============================================================================
-- AOP Data Cleanup - Transactional Version for Staging
-- ============================================================================
-- Purpose: Transaction-wrapped DELETE statements with rollback capability
-- Environment: STAGING
-- Safety: Each step can be rolled back if needed
-- ============================================================================

-- ============================================================================
-- TRANSACTION 1: Delete Budget Movements
-- ============================================================================
BEGIN;

DELETE FROM capex_budget_movements
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);

-- Verify deletion
SELECT
    'capex_budget_movements' as table_name,
    COUNT(*) as remaining_records
FROM capex_budget_movements
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- TRANSACTION 2: Delete Budget Reservations
-- ============================================================================
BEGIN;

DELETE FROM budget_reservations
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);

-- Verify deletion
SELECT
    'budget_reservations' as table_name,
    COUNT(*) as remaining_records
FROM budget_reservations
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
);

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- TRANSACTION 3: Delete Cross-Utilization Allocations
-- ============================================================================
BEGIN;

DELETE FROM cross_utilization_allocations
WHERE source_aop_project_id IS NOT NULL
   OR target_aop_project_id IS NOT NULL;

-- Verify deletion
SELECT
    'cross_utilization_allocations' as table_name,
    COUNT(*) as remaining_records
FROM cross_utilization_allocations
WHERE source_aop_project_id IS NOT NULL
   OR target_aop_project_id IS NOT NULL;

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- TRANSACTION 4: Delete Budget Allocations
-- ============================================================================
BEGIN;

DELETE FROM budget_allocations
WHERE aop_project_id IS NOT NULL;

-- Verify deletion
SELECT
    'budget_allocations' as table_name,
    COUNT(*) as remaining_records
FROM budget_allocations
WHERE aop_project_id IS NOT NULL;

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- TRANSACTION 5: Delete CapEx Proposals
-- ============================================================================
BEGIN;

DELETE FROM capex_proposals
WHERE aop_project_id IS NOT NULL;

-- Verify deletion
SELECT
    'capex_proposals' as table_name,
    COUNT(*) as remaining_records
FROM capex_proposals
WHERE aop_project_id IS NOT NULL;

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- TRANSACTION 6: Delete AOP Upload History
-- ============================================================================
BEGIN;

DELETE FROM aop_upload_history;

-- Verify deletion
SELECT
    'aop_upload_history' as table_name,
    COUNT(*) as remaining_records
FROM aop_upload_history;

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- TRANSACTION 7: Delete AOP Project Years
-- ============================================================================
BEGIN;

DELETE FROM aop_project_years;

-- Verify deletion
SELECT
    'aop_project_years' as table_name,
    COUNT(*) as remaining_records
FROM aop_project_years;

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- TRANSACTION 8: Delete AOP Projects
-- ============================================================================
BEGIN;

DELETE FROM aop_projects;

-- Verify deletion
SELECT
    'aop_projects' as table_name,
    COUNT(*) as remaining_records
FROM aop_projects;

-- DECISION POINT: Review the count above
-- If correct: Type COMMIT;
-- If wrong: Type ROLLBACK;

-- COMMIT;


-- ============================================================================
-- FINAL VERIFICATION
-- ============================================================================
-- Run this after all transactions are committed

SELECT
    'FINAL VERIFICATION' as status,
    (SELECT COUNT(*) FROM aop_projects) as aop_projects,
    (SELECT COUNT(*) FROM aop_project_years) as project_years,
    (SELECT COUNT(*) FROM budget_allocations WHERE aop_project_id IS NOT NULL) as budget_allocations,
    (SELECT COUNT(*) FROM budget_reservations WHERE budget_allocation_id IN (SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL)) as budget_reservations,
    (SELECT COUNT(*) FROM capex_proposals WHERE aop_project_id IS NOT NULL) as proposals,
    (SELECT COUNT(*) FROM aop_upload_history) as upload_history,
    (SELECT COUNT(*) FROM capex_budget_movements WHERE budget_allocation_id IN (SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL)) as budget_movements;

-- ============================================================================
-- EXECUTION INSTRUCTIONS
-- ============================================================================
--
-- 1. Open this file in your SQL client (psql, DBeaver, pgAdmin, etc.)
--
-- 2. For each transaction block:
--    a. Select the entire BEGIN...COMMIT block
--    b. Run only the DELETE and SELECT statements (not the COMMIT yet)
--    c. Review the verification query results
--    d. If correct, run COMMIT
--    e. If wrong, run ROLLBACK and investigate
--
-- 3. Execute transactions in order (1-8)
--
-- 4. After all transactions, run the FINAL VERIFICATION query
--
-- 5. All counts should be 0 for successful cleanup
--
-- ============================================================================
