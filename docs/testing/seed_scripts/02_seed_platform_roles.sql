-- =====================================================
-- Cross-Utilization Testing: Seed Platform Roles
-- =====================================================
-- Description: Creates 8 platform roles with permissions
-- Based on: CROSS_UTILIZATION_TESTING_GUIDE.md
-- =====================================================

-- Set variables for account_id (GMR Group account)
\set account_id 'c3089143-9b1d-4d90-b02f-b43c69a86398'

-- =====================================================
-- Helper: Get or Create Permission
-- =====================================================
-- This function ensures permissions exist before assigning them to roles

-- =====================================================
-- Role 1: System Admin
-- =====================================================
-- Grants all permissions through system.admin

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'System Admin',
    'system-admin',
    'Full system administration access - grants all permissions',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign system.admin permission
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'System Admin'
  AND p.account_id = :'account_id'::uuid
  AND p.key = 'system.admin'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Role 2: RBAC Administrator
-- =====================================================

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'RBAC Administrator',
    'rbac-administrator',
    'Manage platform roles, permissions, and user role assignments',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign permissions to RBAC Administrator
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'RBAC Administrator'
  AND p.account_id = :'account_id'::uuid
  AND p.key IN (
    'user.create', 'user.update', 'user.delete',
    'role.create', 'role.update', 'role.delete', 'role.assign',
    'core.business_role.create', 'core.business_role.update', 'core.business_role.delete'
  )
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Role 3: Approver
-- =====================================================

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'Approver',
    'approver',
    'Can approve or reject CapEx proposals',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign permissions to Approver
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'Approver'
  AND p.account_id = :'account_id'::uuid
  AND p.key = 'capex.approval.approve'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Role 4: HOD Approver
-- =====================================================

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'HOD Approver',
    'hod-approver',
    'Can approve or reject CapEx proposals as HOD',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign permissions to HOD Approver
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'HOD Approver'
  AND p.account_id = :'account_id'::uuid
  AND p.key = 'capex.approval.approve'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Role 5: SPG Member
-- =====================================================

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'SPG Member',
    'spg-member',
    'Strategic Planning Group - review and approve high-value proposals',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign permissions to SPG Member
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'SPG Member'
  AND p.account_id = :'account_id'::uuid
  AND p.key = 'capex.approval.approve'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Role 6: Initiator
-- =====================================================

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'Initiator',
    'initiator',
    'Can create and submit CapEx proposals',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign permissions to Initiator
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'Initiator'
  AND p.account_id = :'account_id'::uuid
  AND p.key IN (
    'capex.proposal.create', 'capex.proposal.update',
    'capex.proposal.delete', 'capex.proposal.submit'
  )
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Role 7: Viewer
-- =====================================================

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'Viewer',
    'viewer',
    'Read-only access for viewing and auditing',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign permissions to Viewer
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'Viewer'
  AND p.account_id = :'account_id'::uuid
  AND p.key IN ('audit.read', 'audit.export')
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Role 8: SPG Admin
-- =====================================================
-- Note: Description says "Viewer" but this appears to be SPG Admin based on role name

INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    :'account_id'::uuid,
    'SPG Admin',
    'spg-admin',
    'SPG administrator with extended permissions',
    NOW(),
    NOW()
) WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 

-- Assign permissions to SPG Admin (using SPG member + admin permissions)
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT
    r.id,
    p.id,
    NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'SPG Admin'
  AND p.account_id = :'account_id'::uuid
  AND p.key IN (
    'capex.approval.approve',
    'audit.read',
    'audit.export'
  )
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =====================================================
-- Verification Query
-- =====================================================

SELECT
    r.name AS role_name,
    r.slug AS role_slug,
    COUNT(rp.permission_id) AS permission_count,
    string_agg(p.key, ', ' ORDER BY p.key) AS permissions
FROM roles r
LEFT JOIN role_permissions rp ON rp.role_id = r.id
LEFT JOIN permissions p ON p.id = rp.permission_id
WHERE r.account_id = :'account_id'::uuid
  AND r.name IN (
    'System Admin',
    'RBAC Administrator',
    'Approver',
    'HOD Approver',
    'SPG Member',
    'Initiator',
    'Viewer',
    'SPG Admin'
  )
GROUP BY r.id, r.name, r.slug
ORDER BY r.name;
