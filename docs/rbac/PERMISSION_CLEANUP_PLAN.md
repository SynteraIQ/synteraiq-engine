# Permission Cleanup & RBAC Configuration Plan

## 🔍 Current Issues

### **1. Missing Permissions in CapExPermissions Class**

The following permissions are **USED in code but NOT DEFINED**:

```python
# Approval Matrix (used in api_gateway/routers/finance/capex/approval_matrix.py)
finance.approval_matrix.create
finance.approval_matrix.read
finance.approval_matrix.update
finance.approval_matrix.delete

# Business Roles (currently using generic "system.admin")
# Should have:
core.business_role.create
core.business_role.read
core.business_role.update
core.business_role.delete

# Role Maps (for assigning business roles to users)
core.role_map.create
core.role_map.read
core.role_map.update
core.role_map.delete

# Cross-Utilization (no permissions defined)
capex.cross_utilization.create
capex.cross_utilization.read
capex.cross_utilization.update
capex.cross_utilization.delete
capex.cross_utilization.allocate  # HOD budget allocation
```

### **2. Current Permission File Issues**

**File**: `core_platform/configuration/capex_permissions.py`

**Problems**:
- ❌ Approval Matrix permissions missing
- ❌ Business Role permissions missing
- ❌ Role Map permissions missing
- ❌ Cross-Utilization permissions missing
- ❌ No distinction between HOD allocation vs regular approval

---

## ✅ Proposed Solution

### **New Permission Structure**

See updated file: `core_platform/configuration/capex_permissions_updated.py`

**Added Permissions:**

| Category | Permissions | Purpose |
|----------|------------|---------|
| **Approval Matrix** | finance.approval_matrix.{read, create, update, delete} | Manage approval workflow configurations |
| **Business Roles** | core.business_role.{read, create, update, delete} | Manage business role definitions (CEO, GM, HOD, etc.) |
| **Role Maps** | core.role_map.{read, create, update, delete} | Assign business roles to users |
| **Cross-Utilization** | capex.cross_utilization.{read, create, update, delete, allocate} | Manage cross-department budget requests |

---

## 📋 Recommended Platform Roles

### **For Testing Scenarios**

| Platform Role | Slug | Permissions | Who Gets It |
|---------------|------|-------------|-------------|
| **Admin** | admin | All CapEx + RBAC permissions | Roja Rani (account admin) |
| **Approver** | approver | approval.read, approval.approve, proposal.read | GM, VP, CEO users |
| **HOD Approver** | hod_approver | Approver + cross_util.allocate | HOD users (cross-util workflow) |
| **SPG** | spg | Approver + cross_util.read | SPG users (cross-util workflow) |
| **Initiator** | initiator | proposal.create, proposal.read, proposal.submit | Regular employees |
| **RBAC Admin** | rbac_admin | business_role.*, role_map.*, approval_matrix.* | System administrators |
| **Viewer** | viewer | *.read only | Read-only observers |

---

## 🎯 Permission Mapping for Test Users

### **Scenario 1: Regular Budgeted Proposal (₹20L)**

**Users Needed:**

| User | Email | Platform Role | Business Role | Permissions |
|------|-------|--------------|---------------|-------------|
| Requester | requester@gmrgroup.in | Initiator | - | proposal.create, proposal.read |
| GM | gm@gmrgroup.in | Approver | GM | approval.read, approval.approve |
| VP | vp@gmrgroup.in | Approver | VP | approval.read, approval.approve |
| CEO | ceo@gmrgroup.in | Approver | CEO | approval.read, approval.approve |

**Approval Flow**: Requester → GM → VP → CEO

---

### **Scenario 2: Cross-Utilization (₹60L with Shortfall)**

**Users Needed:**

| User | Email | Platform Role | Business Role(s) | Department | Permissions |
|------|-------|--------------|------------------|------------|-------------|
| Requester | requester@gmrgroup.in | Initiator | - | CEO Office | proposal.create, cross_util.create |
| CEO HOD | ceo.hod@gmrgroup.in | HOD Approver | HOD | CEO Office | approval.approve, **cross_util.allocate** |
| SPG | spg@gmrgroup.in | SPG | SPG | (account) | approval.approve, cross_util.read |
| IT HOD | it.hod@gmrgroup.in | HOD Approver | HOD | IT Dept | approval.approve, **cross_util.allocate** |
| GM | gm@gmrgroup.in | Approver | GM | (account) | approval.approve |
| VP | vp@gmrgroup.in | Approver | VP | (account) | approval.approve |
| CEO | ceo@gmrgroup.in | Approver | CEO | (account) | approval.approve |

**Approval Flow**:
- **Phase 1 (Budget Assembly)**: Requester → CEO HOD (allocates ₹40L) → SPG → IT HOD (donates ₹20L)
- **Phase 2 (Proposal Approval)**: GM → VP → CEO

---

## 🔒 Security Model

### **Two-Layer RBAC**

**Layer 1: Platform Role** (System Access)
- Determines: Can user login? What features can they access?
- Example: "Approver" role → Has `approval.approve` permission

**Layer 2: Business Role** (Workflow Participation)
- Determines: Which approvals does user see?
- Example: User mapped to "GM" business role → Sees approvals requiring GM

**Combined Check**:
```
User wants to approve a proposal:
  1. Check Platform Role: Has "approval.approve" permission? ✅
  2. Check Business Role: Mapped to "GM" role? ✅
  3. Check Workflow: Is GM required at this step? ✅
  → ALLOW approval
```

### **Special Permission: cross_util.allocate**

**Purpose**: HODs need special permission to **allocate budget** from their department's projects.

**Why Separate?**:
- Regular approval: Just approve/reject
- HOD allocation: Must select projects and amounts
- Higher responsibility → Separate permission

**Who Gets It**: Only HOD users in `hod_approver` platform role

---

## 📝 Implementation Steps

### **Step 1: Replace Permission File**
```bash
# Backup old file
mv core_platform/configuration/capex_permissions.py \
   core_platform/configuration/capex_permissions_old.py

# Use updated file
mv core_platform/configuration/capex_permissions_updated.py \
   core_platform/configuration/capex_permissions.py
```

### **Step 2: Create Platform Roles**

Run SQL script to create roles:

```sql
-- Admin (full access)
INSERT INTO roles (id, account_id, name, slug, description, is_system)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  'Admin',
  'admin',
  'Full administrative access to CapEx and RBAC',
  false
);

-- Approver (GM, VP, CEO)
INSERT INTO roles (id, account_id, name, slug, description, is_system)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  'Approver',
  'approver',
  'Can review and approve proposals',
  false
);

-- HOD Approver (with budget allocation)
INSERT INTO roles (id, account_id, name, slug, description, is_system)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  'HOD Approver',
  'hod_approver',
  'Can approve and allocate budget (cross-utilization)',
  false
);

-- SPG
INSERT INTO roles (id, account_id, name, slug, description, is_system)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  'SPG',
  'spg',
  'Strategic Planning Group - reviews budget reallocation',
  false
);

-- Initiator
INSERT INTO roles (id, account_id, name, slug, description, is_system)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  'Initiator',
  'initiator',
  'Can create and submit proposals',
  false
);

-- RBAC Admin
INSERT INTO roles (id, account_id, name, slug, description, is_system)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  'RBAC Admin',
  'rbac_admin',
  'Can manage business roles and approval matrices',
  false
);

-- Viewer
INSERT INTO roles (id, account_id, name, slug, description, is_system)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  'Viewer',
  'viewer',
  'Read-only access to proposals and budgets',
  false
);
```

### **Step 3: Create Permissions**

Run SQL to create all permissions:

```sql
-- Use CapExPermissions.get_all_permissions() to get list
-- Then insert each permission

-- Example:
INSERT INTO permissions (id, account_id, key, description)
VALUES
  (gen_random_uuid(), '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
   'capex.proposal.read', 'View CapEx proposals'),
  (gen_random_uuid(), '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
   'capex.proposal.create', 'Create new CapEx proposals'),
  -- ... etc
```

### **Step 4: Link Permissions to Roles**

```sql
-- Example: Link Admin role to all permissions
INSERT INTO role_permissions (id, role_id, permission_id)
SELECT
  gen_random_uuid(),
  (SELECT id FROM roles WHERE slug = 'admin' AND account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'),
  p.id
FROM permissions p
WHERE p.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1';

-- Example: Link Approver role to specific permissions
INSERT INTO role_permissions (id, role_id, permission_id)
SELECT
  gen_random_uuid(),
  (SELECT id FROM roles WHERE slug = 'approver'),
  p.id
FROM permissions p
WHERE p.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'
  AND p.key IN (
    'capex.proposal.read',
    'capex.approval.read',
    'capex.approval.approve',
    'capex.project.read',
    'capex.budget.read'
  );
```

### **Step 5: Assign Platform Roles to Users**

```sql
-- Example: Assign Approver role to GM user
INSERT INTO user_roles (id, user_id, role_id, account_id, assigned_by, assigned_at)
VALUES (
  gen_random_uuid(),
  '<gm_user_id>',
  (SELECT id FROM roles WHERE slug = 'approver'),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  '3dc91773-2b4b-448c-b286-980864dd3aa5',  -- Roja Rani
  now()
);
```

### **Step 6: Assign Business Roles to Users**

```sql
-- Example: Map GM user to GM business role
INSERT INTO role_maps (id, account_id, user_id, business_role_id, is_primary)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  '<gm_user_id>',
  (SELECT id FROM business_roles WHERE code = 'GM'),
  true
);

-- Example: Map CEO Office HOD to HOD business role with department
INSERT INTO role_maps (id, account_id, user_id, business_role_id, department_id, is_primary)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  '<ceo_hod_user_id>',
  (SELECT id FROM business_roles WHERE code = 'HOD'),
  (SELECT id FROM departments WHERE code = 'CEO_OFFICE'),
  true
);
```

---

## ✅ Verification

### **Check 1: All Permissions Defined**
```sql
SELECT key FROM permissions
WHERE account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'
ORDER BY key;
```
Should include all permissions from `CapExPermissions.get_all_permissions()`

### **Check 2: Roles Have Permissions**
```sql
SELECT
  r.slug as role,
  COUNT(rp.permission_id) as permission_count
FROM roles r
LEFT JOIN role_permissions rp ON r.id = rp.role_id
WHERE r.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'
GROUP BY r.id, r.slug;
```

### **Check 3: Users Have Platform Roles**
```sql
SELECT
  u.email,
  r.slug as platform_role
FROM users u
JOIN user_roles ur ON u.id = ur.user_id
JOIN roles r ON ur.role_id = r.id
WHERE u.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1';
```

### **Check 4: Users Have Business Roles**
```sql
SELECT
  u.email,
  br.code as business_role,
  d.name as department
FROM users u
JOIN role_maps rm ON u.id = rm.user_id
JOIN business_roles br ON rm.business_role_id = br.id
LEFT JOIN departments d ON rm.department_id = d.id
WHERE u.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1';
```

---

## 🚀 Next Steps

**Immediate**:
1. ✅ Review updated permissions file
2. ✅ Approve permission structure
3. ✅ Replace `capex_permissions.py` with updated version

**After Approval**:
1. Create SQL migration script for permissions
2. Create SQL script for platform roles
3. Create SQL script for role-permission mappings
4. Test permission checks in approval workflow
5. Test business role resolution

**For Testing**:
1. Create test users (GM, VP, CEO, HODs, SPG, Initiator)
2. Assign platform roles
3. Assign business roles with department mappings
4. Run test scenarios from testing guide

---

## 📚 References

- Updated Permissions: `core_platform/configuration/capex_permissions_updated.py`
- Approval Matrix Router: `api_gateway/routers/finance/capex/approval_matrix.py`
- Business Role Router: `api_gateway/routers/core/business_role.py`
- Testing Guide: `docs/testing/CROSS_UTILIZATION_TESTING_GUIDE.md`
