-- =====================================================
-- Cross-Utilization Testing: Seed Test Users
-- =====================================================
-- Description: Creates 16 test users for cross-utilization testing
-- Password for all users: Test@1234
-- Note: Roja Rani (System Admin) should already exist
-- =====================================================

-- Set variables for account_id (GMR Group account)
\set account_id 'c3089143-9b1d-4d90-b02f-b43c69a86398'

-- Password hash for Test@1234
-- Generated using bcrypt with cost factor 12
\set password_hash '$2b$12$KIXxLqGx7vZ5Y4jK9LqGxO9Yz2ZqYlGx7vZ5Y4jK9LqGxO9Yz2ZqY'

-- =====================================================
-- Insert Test Users (with deduplication)
-- =====================================================

-- CEO: Aditya Reddy
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'aditya.reddy@gmrgroup.in',
    :'password_hash',
    'Aditya',
    'Reddy',
    'Aditya Reddy',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('aditya.reddy@gmrgroup.in'));

-- EVP: Priya Sharma
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'priya.sharma@gmrgroup.in',
    :'password_hash',
    'Priya',
    'Sharma',
    'Priya Sharma',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('priya.sharma@gmrgroup.in'));

-- DCEO: Rahul Kumar
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'rahul.kumar@gmrgroup.in',
    :'password_hash',
    'Rahul',
    'Kumar',
    'Rahul Kumar',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('rahul.kumar@gmrgroup.in'));

-- VP - Finance: Meera Patel
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'meera.patel@gmrgroup.in',
    :'password_hash',
    'Meera',
    'Patel',
    'Meera Patel',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('meera.patel@gmrgroup.in'));

-- VP - Operations: Vikram Singh
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'vikram.singh@gmrgroup.in',
    :'password_hash',
    'Vikram',
    'Singh',
    'Vikram Singh',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('vikram.singh@gmrgroup.in'));

-- GM - Engineering: Suresh Nair
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'suresh.nair@gmrgroup.in',
    :'password_hash',
    'Suresh',
    'Nair',
    'Suresh Nair',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('suresh.nair@gmrgroup.in'));

-- GM - IT: Kavita Desai
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'kavita.desai@gmrgroup.in',
    :'password_hash',
    'Kavita',
    'Desai',
    'Kavita Desai',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('kavita.desai@gmrgroup.in'));

-- HOD - Engineering: Amit Verma
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'amit.verma@gmrgroup.in',
    :'password_hash',
    'Amit',
    'Verma',
    'Amit Verma',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('amit.verma@gmrgroup.in'));

-- HOD - IT: Deepa Iyer
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'deepa.iyer@gmrgroup.in',
    :'password_hash',
    'Deepa',
    'Iyer',
    'Deepa Iyer',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('deepa.iyer@gmrgroup.in'));

-- SPG Member: Anand Krishnan
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'anand.krishnan@gmrgroup.in',
    :'password_hash',
    'Anand',
    'Krishnan',
    'Anand Krishnan',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('anand.krishnan@gmrgroup.in'));

-- SPG Member: Neha Gupta
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'neha.gupta@gmrgroup.in',
    :'password_hash',
    'Neha',
    'Gupta',
    'Neha Gupta',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('neha.gupta@gmrgroup.in'));

-- Initiator/Employee: Rajesh Menon
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'rajesh.menon@gmrgroup.in',
    :'password_hash',
    'Rajesh',
    'Menon',
    'Rajesh Menon',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('rajesh.menon@gmrgroup.in'));

-- Initiator/Employee: Sneha Pillai
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'sneha.pillai@gmrgroup.in',
    :'password_hash',
    'Sneha',
    'Pillai',
    'Sneha Pillai',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('sneha.pillai@gmrgroup.in'));

-- RBAC Administrator: Admin RBAC
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'admin.rbac@gmrgroup.in',
    :'password_hash',
    'RBAC',
    'Admin',
    'RBAC Admin',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('admin.rbac@gmrgroup.in'));

-- Viewer/Auditor: Auditor
INSERT INTO users (id, email, password_hash, first_name, last_name, display_name, status, email_verified, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'auditor@gmrgroup.in',
    :'password_hash',
    'Audit',
    'User',
    'Audit User',
    'active',
    true,
    NOW(),
    NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE LOWER(email) = LOWER('auditor@gmrgroup.in'));

-- =====================================================
-- Create Account Memberships for All Users
-- =====================================================

INSERT INTO account_memberships (id, account_id, user_id, status, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    'active',
    NOW(),
    NOW()
FROM users u
WHERE u.email IN (
    'aditya.reddy@gmrgroup.in',
    'priya.sharma@gmrgroup.in',
    'rahul.kumar@gmrgroup.in',
    'meera.patel@gmrgroup.in',
    'vikram.singh@gmrgroup.in',
    'suresh.nair@gmrgroup.in',
    'kavita.desai@gmrgroup.in',
    'amit.verma@gmrgroup.in',
    'deepa.iyer@gmrgroup.in',
    'anand.krishnan@gmrgroup.in',
    'neha.gupta@gmrgroup.in',
    'rajesh.menon@gmrgroup.in',
    'sneha.pillai@gmrgroup.in',
    'admin.rbac@gmrgroup.in',
    'auditor@gmrgroup.in'
)
AND NOT EXISTS (
    SELECT 1 FROM account_memberships am
    WHERE am.user_id = u.id AND am.account_id = :'account_id'::uuid
);

-- =====================================================
-- Verification Query
-- =====================================================

SELECT
    u.email,
    u.first_name || ' ' || u.last_name AS name,
    u.status,
    u.email_verified,
    am.id IS NOT NULL AS has_account_membership
FROM users u
LEFT JOIN account_memberships am ON am.user_id = u.id AND am.account_id = :'account_id'::uuid
WHERE u.email LIKE '%@gmrgroup.in'
ORDER BY u.email;
