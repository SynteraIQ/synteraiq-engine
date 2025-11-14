-- Cross-Utilization Testing: Seed Business Roles (Simplified)

\set account_id 'c3089143-9b1d-4d90-b02f-b43c69a86398'

-- CEO
INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'CEO', 'Chief Executive Officer', 'executive', 'account',
       'Top-level executive with account-wide authority', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM business_roles WHERE account_id = :'account_id'::uuid AND code = 'CEO' AND playbook_id IS NULL);

-- EVP
INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'EVP', 'Executive Vice President', 'executive', 'account',
       'Senior executive with account-wide authority', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM business_roles WHERE account_id = :'account_id'::uuid AND code = 'EVP' AND playbook_id IS NULL);

-- DCEO
INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'DCEO', 'Deputy Chief Executive Officer', 'executive', 'account',
       'Deputy to CEO with account-wide authority', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM business_roles WHERE account_id = :'account_id'::uuid AND code = 'DCEO' AND playbook_id IS NULL);

-- VP
INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'VP', 'Vice President', 'senior_management', 'account',
       'Senior management with account-wide authority', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM business_roles WHERE account_id = :'account_id'::uuid AND code = 'VP' AND playbook_id IS NULL);

-- GM
INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'GM', 'General Manager', 'management', 'account',
       'General management role with account-wide scope', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM business_roles WHERE account_id = :'account_id'::uuid AND code = 'GM' AND playbook_id IS NULL);

-- HOD
INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'HOD', 'Head of Department', 'management', 'department',
       'Department head with department-specific authority', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM business_roles WHERE account_id = :'account_id'::uuid AND code = 'HOD' AND playbook_id IS NULL);

-- SPG
INSERT INTO business_roles (id, account_id, code, name, category, scope, description, created_at, updated_at)
SELECT gen_random_uuid(), :'account_id'::uuid, 'SPG', 'Strategic Planning Group Member', 'strategic', 'account',
       'Member of Strategic Planning Group for high-value proposal reviews', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM business_roles WHERE account_id = :'account_id'::uuid AND code = 'SPG' AND playbook_id IS NULL);

-- Verification
SELECT code, name, category, scope FROM business_roles
WHERE account_id = :'account_id'::uuid AND deleted_at IS NULL
ORDER BY code;
