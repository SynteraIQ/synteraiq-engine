-- =====================================================
-- Cross-Utilization Testing: Master Seed Script
-- =====================================================
-- Description: Runs all seed scripts in order
-- Usage: psql -U <user> -d <database> -f 00_run_all_seeds.sql
-- =====================================================

\echo '======================================================='
\echo 'Cross-Utilization Testing - Master Seed Script'
\echo '======================================================='
\echo ''
\echo 'This script will:'
\echo '  1. Create 15 test users'
\echo '  2. Create 8 platform roles with permissions'
\echo '  3. Create 7 business roles'
\echo '  4. Map users to platform and business roles'
\echo ''
\echo 'Account ID: c3089143-9b1d-4d90-b02f-b43c69a86398'
\echo 'Password for all users: Test@1234'
\echo ''
\echo '======================================================='
\echo ''

-- Begin transaction
BEGIN;

\echo 'Step 1/4: Creating test users...'
\i 01_seed_users.sql

\echo ''
\echo 'Step 2/4: Creating platform roles...'
\i 02_seed_platform_roles.sql

\echo ''
\echo 'Step 3/4: Creating business roles...'
\i 03_seed_business_roles.sql

\echo ''
\echo 'Step 4/4: Mapping users to roles...'
\i 04_seed_role_mappings.sql

-- Commit transaction
COMMIT;

\echo ''
\echo '======================================================='
\echo 'Seeding Complete!'
\echo '======================================================='
\echo ''
\echo 'Next Steps:'
\echo '  1. Verify the data using the verification queries in each script'
\echo '  2. Follow the CROSS_UTILIZATION_TESTING_GUIDE.md for testing'
\echo ''
\echo 'Test User Credentials:'
\echo '  - All users have password: Test@1234'
\echo '  - System Admin: roja.rani@gmrgroup.in'
\echo '  - RBAC Admin: admin.rbac@gmrgroup.in'
\echo '  - CEO: aditya.reddy@gmrgroup.in'
\echo '  - See testing guide for complete user list'
\echo ''
\echo '======================================================='
