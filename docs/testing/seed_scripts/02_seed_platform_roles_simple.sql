-- Cross-Utilization Testing: Seed Platform Roles (Simplified)
-- Note: This version only creates roles with system.admin permission
-- Other permissions need to be added separately

\set account_id 'c3089143-9b1d-4d90-b02f-b43c69a86398'

-- Role 1: System Admin
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'System Admin', 'system-admin', 
       'Full system administration access - grants all permissions', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'System Admin');

-- Role 2: RBAC Administrator  
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'RBAC Administrator', 'rbac-administrator',
       'Manage platform roles, permissions, and user role assignments', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'RBAC Administrator');

-- Role 3: Approver
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'Approver', 'approver',
       'Can approve or reject CapEx proposals', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'Approver');

-- Role 4: HOD Approver
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'HOD Approver', 'hod-approver',
       'Can approve or reject CapEx proposals as HOD', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'HOD Approver');

-- Role 5: SPG Member
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'SPG Member', 'spg-member',
       'Strategic Planning Group - review and approve high-value proposals', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'SPG Member');

-- Role 6: Initiator
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'Initiator', 'initiator',
       'Can create and submit CapEx proposals', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'Initiator');

-- Role 7: Viewer
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'Viewer', 'viewer',
       'Read-only access for viewing and auditing', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'Viewer');

-- Role 8: SPG Admin
INSERT INTO roles (id, account_id, name, slug, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'SPG Admin', 'spg-admin',
       'SPG administrator with extended permissions', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE account_id = :'account_id'::uuid AND name = 'SPG Admin');

-- Assign system.admin permission to System Admin role
INSERT INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
CROSS JOIN permissions p
WHERE r.account_id = :'account_id'::uuid
  AND r.name = 'System Admin'
  AND p.account_id = :'account_id'::uuid
  AND p.key = 'system.admin'
  AND NOT EXISTS (
    SELECT 1 FROM role_permissions rp
    WHERE rp.role_id = r.id AND rp.permission_id = p.id
  );

-- Verification
SELECT name, slug, description FROM roles 
WHERE account_id = :'account_id'::uuid
ORDER BY name;
