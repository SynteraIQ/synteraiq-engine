-- =====================================================
-- Cross-Utilization Testing: Seed Business Roles
-- =====================================================
-- Description: Creates 7 business roles for the hierarchy
-- Based on: CROSS_UTILIZATION_TESTING_GUIDE.md
-- Note: These roles are already created as per the guide
-- =====================================================

-- Set variables for account_id (GMR Group account)
\set account_id 'c3089143-9b1d-4d90-b02f-b43c69a86398'

-- =====================================================
-- Business Role 1: CEO
-- =====================================================

INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'CEO',
    'Chief Executive Officer',
    'executive',
    'account',
    'Top-level executive with account-wide authority',
    NOW(),
    NOW()
) ON CONFLICT ON CONSTRAINT uq_business_role_code DO NOTHING;

-- =====================================================
-- Business Role 2: EVP (Executive Vice President)
-- =====================================================

INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'EVP',
    'Executive Vice President',
    'executive',
    'account',
    'Senior executive with account-wide authority',
    NOW(),
    NOW()
) ON CONFLICT ON CONSTRAINT uq_business_role_code DO NOTHING;

-- =====================================================
-- Business Role 3: DCEO (Deputy CEO)
-- =====================================================

INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'DCEO',
    'Deputy Chief Executive Officer',
    'executive',
    'account',
    'Deputy to CEO with account-wide authority',
    NOW(),
    NOW()
) ON CONFLICT ON CONSTRAINT uq_business_role_code DO NOTHING;

-- =====================================================
-- Business Role 4: VP (Vice President)
-- =====================================================

INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'VP',
    'Vice President',
    'senior_management',
    'account',
    'Senior management with account-wide authority',
    NOW(),
    NOW()
) ON CONFLICT ON CONSTRAINT uq_business_role_code DO NOTHING;

-- =====================================================
-- Business Role 5: GM (General Manager)
-- =====================================================

INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'GM',
    'General Manager',
    'management',
    'account',
    'General management role with account-wide scope',
    NOW(),
    NOW()
) ON CONFLICT ON CONSTRAINT uq_business_role_code DO NOTHING;

-- =====================================================
-- Business Role 6: HOD (Head of Department)
-- =====================================================

INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'HOD',
    'Head of Department',
    'management',
    'department',
    'Department head with department-specific authority',
    NOW(),
    NOW()
) ON CONFLICT ON CONSTRAINT uq_business_role_code DO NOTHING;

-- =====================================================
-- Business Role 7: SPG (Strategic Planning Group)
-- =====================================================

INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'SPG',
    'Strategic Planning Group Member',
    'strategic',
    'account',
    'Member of Strategic Planning Group for high-value proposal reviews',
    NOW(),
    NOW()
) ON CONFLICT ON CONSTRAINT uq_business_role_code DO NOTHING;

-- =====================================================
-- Verification Query
-- =====================================================

SELECT
    br.code,
    br.name,
    br.category,
    br.scope,
    br.description
FROM business_roles br
WHERE br.account_id = :'account_id'::uuid
  AND br.deleted_at IS NULL
  AND br.code IN ('CEO', 'EVP', 'DCEO', 'VP', 'GM', 'HOD', 'SPG')
ORDER BY
    CASE br.code
        WHEN 'CEO' THEN 1
        WHEN 'EVP' THEN 2
        WHEN 'DCEO' THEN 3
        WHEN 'VP' THEN 4
        WHEN 'GM' THEN 5
        WHEN 'HOD' THEN 6
        WHEN 'SPG' THEN 7
    END;
