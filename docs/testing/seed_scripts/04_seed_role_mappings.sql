-- =====================================================
-- Cross-Utilization Testing: Seed Role Mappings
-- =====================================================
-- Description: Maps users to platform roles and business roles
-- Based on: CROSS_UTILIZATION_TESTING_GUIDE.md
-- =====================================================

-- Set variables for account_id (GMR Group account)
\set account_id 'c3089143-9b1d-4d90-b02f-b43c69a86398'

-- =====================================================
-- PART 1: PLATFORM ROLE ASSIGNMENTS (user_roles table)
-- =====================================================

-- System Admin: roja.rani@gmrgroup.in
INSERT INTO user_roles (id, user_id, role_id, account_id, created_at, updated_at)
SELECT
    gen_random_uuid(),
    u.id,
    r.id,
    :'account_id'::uuid,
    NOW(),
    NOW()
FROM users u
CROSS JOIN roles r
WHERE u.email = 'roja.rani@gmrgroup.in'
  AND r.account_id = :'account_id'::uuid
  AND r.name = 'System Admin'
  AND NOT EXISTS (
    SELECT 1 FROM user_roles ur
    WHERE ur.user_id = u.id AND ur.role_id = r.id AND ur.account_id = :'account_id'::uuid
  );

-- RBAC Administrator: admin.rbac@gmrgroup.in
INSERT INTO user_roles (id, user_id, role_id, account_id, created_at, updated_at)
SELECT
    gen_random_uuid(),
    u.id,
    r.id,
    :'account_id'::uuid,
    NOW(),
    NOW()
FROM users u
CROSS JOIN roles r
WHERE u.email = 'admin.rbac@gmrgroup.in'
  AND r.account_id = :'account_id'::uuid
  AND r.name = 'RBAC Administrator'
  AND NOT EXISTS (
    SELECT 1 FROM user_roles ur
    WHERE ur.user_id = u.id AND ur.role_id = r.id AND ur.account_id = :'account_id'::uuid
  );

-- Approver: CEO, EVP, DCEO, VPs, GMs
INSERT INTO user_roles (id, user_id, role_id, account_id, created_at, updated_at)
SELECT
    gen_random_uuid(),
    u.id,
    r.id,
    :'account_id'::uuid,
    NOW(),
    NOW()
FROM users u
CROSS JOIN roles r
WHERE u.email IN (
    'aditya.reddy@gmrgroup.in',     -- CEO
    'priya.sharma@gmrgroup.in',      -- EVP
    'rahul.kumar@gmrgroup.in',       -- DCEO
    'meera.patel@gmrgroup.in',       -- VP Finance
    'vikram.singh@gmrgroup.in',      -- VP Operations
    'suresh.nair@gmrgroup.in',       -- GM Engineering
    'kavita.desai@gmrgroup.in'       -- GM IT
  )
  AND r.account_id = :'account_id'::uuid
  AND r.name = 'Approver'
  AND NOT EXISTS (
    SELECT 1 FROM user_roles ur
    WHERE ur.user_id = u.id AND ur.role_id = r.id AND ur.account_id = :'account_id'::uuid
  );

-- HOD Approver: HODs
INSERT INTO user_roles (id, user_id, role_id, account_id, created_at, updated_at)
SELECT
    gen_random_uuid(),
    u.id,
    r.id,
    :'account_id'::uuid,
    NOW(),
    NOW()
FROM users u
CROSS JOIN roles r
WHERE u.email IN (
    'amit.verma@gmrgroup.in',       -- HOD Engineering
    'deepa.iyer@gmrgroup.in'        -- HOD IT
  )
  AND r.account_id = :'account_id'::uuid
  AND r.name = 'HOD Approver'
  AND NOT EXISTS (
    SELECT 1 FROM user_roles ur
    WHERE ur.user_id = u.id AND ur.role_id = r.id AND ur.account_id = :'account_id'::uuid
  );

-- SPG Member: SPG members
INSERT INTO user_roles (id, user_id, role_id, account_id, created_at, updated_at)
SELECT
    gen_random_uuid(),
    u.id,
    r.id,
    :'account_id'::uuid,
    NOW(),
    NOW()
FROM users u
CROSS JOIN roles r
WHERE u.email IN (
    'anand.krishnan@gmrgroup.in',   -- SPG Member
    'neha.gupta@gmrgroup.in'        -- SPG Member
  )
  AND r.account_id = :'account_id'::uuid
  AND r.name = 'SPG Member'
  AND NOT EXISTS (
    SELECT 1 FROM user_roles ur
    WHERE ur.user_id = u.id AND ur.role_id = r.id AND ur.account_id = :'account_id'::uuid
  );

-- Initiator: Employees
INSERT INTO user_roles (id, user_id, role_id, account_id, created_at, updated_at)
SELECT
    gen_random_uuid(),
    u.id,
    r.id,
    :'account_id'::uuid,
    NOW(),
    NOW()
FROM users u
CROSS JOIN roles r
WHERE u.email IN (
    'rajesh.menon@gmrgroup.in',     -- Initiator
    'sneha.pillai@gmrgroup.in'      -- Initiator
  )
  AND r.account_id = :'account_id'::uuid
  AND r.name = 'Initiator'
  AND NOT EXISTS (
    SELECT 1 FROM user_roles ur
    WHERE ur.user_id = u.id AND ur.role_id = r.id AND ur.account_id = :'account_id'::uuid
  );

-- Viewer: Auditor
INSERT INTO user_roles (id, user_id, role_id, account_id, created_at, updated_at)
SELECT
    gen_random_uuid(),
    u.id,
    r.id,
    :'account_id'::uuid,
    NOW(),
    NOW()
FROM users u
CROSS JOIN roles r
WHERE u.email = 'auditor@gmrgroup.in'
  AND r.account_id = :'account_id'::uuid
  AND r.name = 'Viewer'
  AND NOT EXISTS (
    SELECT 1 FROM user_roles ur
    WHERE ur.user_id = u.id AND ur.role_id = r.id AND ur.account_id = :'account_id'::uuid
  );

-- =====================================================
-- PART 2: BUSINESS ROLE MAPPINGS (role_maps table)
-- =====================================================

-- CEO (Account-wide, no department)
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'aditya.reddy@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'CEO'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- EVP (Account-wide, no department)
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'priya.sharma@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'EVP'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- DCEO (Account-wide, no department)
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'rahul.kumar@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'DCEO'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- VP (Account-wide, no department) - Finance
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'meera.patel@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'VP'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- VP (Account-wide, no department) - Operations
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'vikram.singh@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'VP'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- GM (Account-wide, no department) - Engineering
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'suresh.nair@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'GM'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- GM (Account-wide, no department) - IT
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'kavita.desai@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'GM'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- HOD (Department-specific) - Engineering Department
-- Note: Update the department code if different
INSERT INTO role_maps (id, account_id, user_id, business_role_id, department_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    d.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
CROSS JOIN departments d
WHERE u.email = 'amit.verma@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'HOD'
  AND br.deleted_at IS NULL
  AND d.account_id = :'account_id'::uuid
  AND d.code = 'ENGINEERING'  -- Update this if the department code is different
  AND d.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id
      AND rm.account_id = :'account_id'::uuid AND rm.department_id = d.id
  );

-- HOD (Department-specific) - IT Department
INSERT INTO role_maps (id, account_id, user_id, business_role_id, department_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    d.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
CROSS JOIN departments d
WHERE u.email = 'deepa.iyer@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'HOD'
  AND br.deleted_at IS NULL
  AND d.account_id = :'account_id'::uuid
  AND d.code = 'IT'  -- Update this if the department code is different
  AND d.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id
      AND rm.account_id = :'account_id'::uuid AND rm.department_id = d.id
  );

-- SPG (Account-wide, no department) - Member 1
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'anand.krishnan@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'SPG'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- SPG (Account-wide, no department) - Member 2
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    :'account_id'::uuid,
    u.id,
    br.id,
    true,
    NOW(),
    NOW()
FROM users u
CROSS JOIN business_roles br
WHERE u.email = 'neha.gupta@gmrgroup.in'
  AND br.account_id = :'account_id'::uuid
  AND br.code = 'SPG'
  AND br.deleted_at IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM role_maps rm
    WHERE rm.user_id = u.id AND rm.business_role_id = br.id AND rm.account_id = :'account_id'::uuid
  );

-- =====================================================
-- Verification Queries
-- =====================================================

-- Check Platform Role Assignments
SELECT
    u.email,
    u.first_name || ' ' || u.last_name AS name,
    r.name AS platform_role,
    ur.account_id IS NOT NULL AS account_scoped,
    ur.workspace_id IS NOT NULL AS workspace_scoped
FROM users u
JOIN user_roles ur ON ur.user_id = u.id
JOIN roles r ON r.id = ur.role_id
WHERE u.email LIKE '%@gmrgroup.in'
  AND ur.account_id = :'account_id'::uuid
ORDER BY u.email, r.name;

-- Check Business Role Mappings
SELECT
    u.email,
    u.first_name || ' ' || u.last_name AS name,
    br.code AS business_role_code,
    br.name AS business_role_name,
    br.scope,
    d.code AS department_code,
    d.name AS department_name,
    rm.is_primary
FROM users u
JOIN role_maps rm ON rm.user_id = u.id
JOIN business_roles br ON br.id = rm.business_role_id
LEFT JOIN departments d ON d.id = rm.department_id
WHERE u.email LIKE '%@gmrgroup.in'
  AND rm.account_id = :'account_id'::uuid
ORDER BY
    CASE br.code
        WHEN 'CEO' THEN 1
        WHEN 'EVP' THEN 2
        WHEN 'DCEO' THEN 3
        WHEN 'VP' THEN 4
        WHEN 'GM' THEN 5
        WHEN 'HOD' THEN 6
        WHEN 'SPG' THEN 7
    END,
    u.email;

-- Summary Report
SELECT
    'Total Users' AS metric,
    COUNT(DISTINCT u.id)::text AS value
FROM users u
WHERE u.email LIKE '%@gmrgroup.in'

UNION ALL

SELECT
    'Users with Platform Roles',
    COUNT(DISTINCT ur.user_id)::text
FROM user_roles ur
JOIN users u ON u.id = ur.user_id
WHERE u.email LIKE '%@gmrgroup.in'
  AND ur.account_id = :'account_id'::uuid

UNION ALL

SELECT
    'Users with Business Roles',
    COUNT(DISTINCT rm.user_id)::text
FROM role_maps rm
JOIN users u ON u.id = rm.user_id
WHERE u.email LIKE '%@gmrgroup.in'
  AND rm.account_id = :'account_id'::uuid

UNION ALL

SELECT
    'Platform Roles Created',
    COUNT(*)::text
FROM roles r
WHERE r.account_id = :'account_id'::uuid

UNION ALL

SELECT
    'Business Roles Created',
    COUNT(*)::text
FROM business_roles br
WHERE br.account_id = :'account_id'::uuid
  AND br.deleted_at IS NULL;
