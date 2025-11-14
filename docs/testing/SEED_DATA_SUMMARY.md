# Cross-Utilization Testing - Seed Data Summary

## Overview
This document summarizes the test data setup for cross-utilization testing completed on 2025-11-13.

## ✅ What Was Done

### 1. SQL Seed Scripts Created
Location: `/docs/testing/seed_scripts/`

- **01_seed_users.sql** - Creates 15 test users with account memberships
- **02_seed_platform_roles_simple.sql** - Creates 8 platform roles
- **03_seed_business_roles_simple.sql** - Creates 7 business roles
- **04_seed_role_mappings.sql** - Maps users to platform and business roles
- **00_run_all_seeds.sql** - Master script (currently not working due to file path issues)
- **README.md** - Complete documentation

### 2. Test Users Created (16 total)
All users have password: **Test@1234**

| Email | Name | Platform Role | Business Role | Department |
|-------|------|---------------|---------------|------------|
| aditya.reddy@gmrgroup.in | Aditya Reddy | Approver | CEO | Account-wide |
| priya.sharma@gmrgroup.in | Priya Sharma | Approver | EVP | Account-wide |
| rahul.kumar@gmrgroup.in | Rahul Kumar | Approver | DCEO | Account-wide |
| meera.patel@gmrgroup.in | Meera Patel | Approver | VP | Account-wide |
| vikram.singh@gmrgroup.in | Vikram Singh | Approver | VP | Account-wide |
| suresh.nair@gmrgroup.in | Suresh Nair | Approver | GM | Account-wide |
| kavita.desai@gmrgroup.in | Kavita Desai | Approver | GM | Account-wide |
| amit.verma@gmrgroup.in | Amit Verma | HOD Approver | *(not mapped)* | *(ENGINEERING dept missing)* |
| deepa.iyer@gmrgroup.in | Deepa Iyer | HOD Approver | HOD | IT |
| anand.krishnan@gmrgroup.in | Anand Krishnan | SPG Member | SPG | Account-wide |
| neha.gupta@gmrgroup.in | Neha Gupta | SPG Member | SPG | Account-wide |
| rajesh.menon@gmrgroup.in | Rajesh Menon | Initiator | *(none)* | - |
| sneha.pillai@gmrgroup.in | Sneha Pillai | Initiator | *(none)* | - |
| admin.rbac@gmrgroup.in | RBAC Admin | RBAC Administrator | *(none)* | - |
| auditor@gmrgroup.in | Audit User | Viewer | *(none)* | - |
| srao@gmrgroup.in | Srao Gurubelli | Account Admin | *(existing)* | - |

### 3. Platform Roles Created (9 total)
- System Admin
- Account Admin (pre-existing)
- RBAC Administrator
- Approver
- HOD Approver
- SPG Member
- Initiator
- Viewer
- SPG Admin

### 4. Business Roles Created (7 total)
- CEO (Chief Executive Officer) - Executive, Account-wide
- EVP (Executive Vice President) - Executive, Account-wide
- DCEO (Deputy CEO) - Executive, Account-wide
- VP (Vice President) - Senior Management, Account-wide
- GM (General Manager) - Management, Account-wide
- HOD (Head of Department) - Management, Department-specific
- SPG (Strategic Planning Group) - Strategic, Account-wide

### 5. Database Configuration
- **Account ID**: `c3089143-9b1d-4d90-b02f-b43c69a86398`
- **Account Name**: gmrgroup
- **Account Slug**: gmrgroup
- **Database**: synteraiq_engine

## 🔧 Fixes Applied

### Password Hash Issue (FIXED ✅)
**Problem**: The bcrypt hash in the seed script was incorrect/placeholder

**Solution**: Generated correct bcrypt hash for `Test@1234` and updated all 15 test users
```sql
UPDATE users 
SET password_hash = '$2b$12$Aq3pc53UqdSc5R4YC5LG1uf9Og4Pz3UqL7Vja8eEUmLf0th84I/qi'
WHERE email IN (...);
```

### Forgot Password Route Issue (FIXED ✅)
**Problem**: "Forgot password?" link was pointing to `/auth/forgot-password` which doesn't exist, causing redirect back to signin

**Solution**: Updated the link in signin page to point to the correct route
```tsx
// Changed from:
href="/auth/forgot-password"

// To:
href="/auth/reset"
```

**File**: `/apps/admin/app/auth/signin/page.tsx:390`

## ⚠️ Known Issues / Manual Tasks Required

### 1. Engineering Department Missing
**Issue**: Amit Verma (HOD - Engineering) couldn't be mapped to HOD business role because the ENGINEERING department doesn't exist in the database.

**Available Departments**:
- S_&_V (S & V)
- FMS
- NON-AERO (Non-Aero)
- IT
- CEO_OFFICE (CEO Office)
- SPG

**Manual Action Required**:
1. Create ENGINEERING department, OR
2. Map Amit Verma to an existing department (e.g., NON-AERO or CEO_OFFICE)

```sql
-- Option 1: Create Engineering Department
INSERT INTO departments (id, account_id, code, name, is_active, currency, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    'c3089143-9b1d-4d90-b02f-b43c69a86398',
    'ENGINEERING',
    'Engineering',
    true,
    'INR',
    NOW(),
    NOW()
);

-- Option 2: Then map Amit to HOD role with Engineering department
INSERT INTO role_maps (id, account_id, user_id, business_role_id, department_id, is_primary, created_at, updated_at)
SELECT
    gen_random_uuid(),
    'c3089143-9b1d-4d90-b02f-b43c69a86398'::uuid,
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
  AND br.code = 'HOD'
  AND d.code = 'ENGINEERING';
```

### 2. Platform Role Permissions
**Issue**: Only System Admin role has the `system.admin` permission assigned. Other roles don't have specific permissions because they don't exist in the database yet.

**Manual Action Required**:
1. Create necessary permissions in the `permissions` table
2. Assign permissions to roles using the `role_permissions` table

**Example permissions needed**:
- `capex.approval.approve` (for Approver, HOD Approver, SPG Member)
- `capex.proposal.create`, `capex.proposal.update`, `capex.proposal.delete`, `capex.proposal.submit` (for Initiator)
- `user.create`, `user.update`, `user.delete`, `role.create`, etc. (for RBAC Administrator)
- `audit.read`, `audit.export` (for Viewer)

## 📝 Testing Checklist

### User Authentication
- [ ] Test login with any user using password `Test@1234`
- [ ] Test "Forgot password?" link now goes to `/auth/reset`
- [ ] Test password reset flow using `/auth/reset` page

### Role Verification
- [ ] Verify platform role assignments (16 users mapped)
- [ ] Verify business role assignments (10 users mapped)
- [ ] Check Amit Verma's HOD mapping after creating ENGINEERING department

### Cross-Utilization Flow
Once Amit is mapped to a department:
- [ ] Test HOD approvals with Deepa Iyer (IT)
- [ ] Test HOD approvals with Amit Verma (Engineering - after mapping)
- [ ] Test SPG member approvals
- [ ] Test CEO/EVP/DCEO/VP/GM approvals
- [ ] Follow CROSS_UTILIZATION_TESTING_GUIDE.md scenarios

## 📚 Related Documentation
- [Cross-Utilization Testing Guide](./CROSS_UTILIZATION_TESTING_GUIDE.md)
- [Seed Scripts README](./seed_scripts/README.md)

## 🎯 Next Steps
1. ✅ Login works with Test@1234
2. ✅ Forgot password link fixed
3. ⏳ Create ENGINEERING department or map Amit to existing department
4. ⏳ Create and assign permissions to platform roles
5. ⏳ Begin cross-utilization testing scenarios

## Support
For issues:
1. Check user passwords are set correctly: `Test@1234`
2. Verify account_id: `c3089143-9b1d-4d90-b02f-b43c69a86398`
3. Review seed script logs for errors
4. Check CROSS_UTILIZATION_TESTING_GUIDE.md for test scenarios
