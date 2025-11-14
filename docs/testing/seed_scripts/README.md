# Cross-Utilization Testing - SQL Seed Scripts

This directory contains SQL seed scripts to set up test data for cross-utilization testing.

## Overview

These scripts create:
- **16 test users** with proper credentials
- **8 platform roles** with appropriate permissions
- **7 business roles** for organizational hierarchy
- **Complete role mappings** for both platform and business roles

## Files

| File | Description |
|------|-------------|
| `00_run_all_seeds.sql` | Master script that runs all seed scripts in order |
| `01_seed_users.sql` | Creates 16 test users and account memberships |
| `02_seed_platform_roles.sql` | Creates 8 platform roles with permissions |
| `03_seed_business_roles.sql` | Creates 7 business roles (CEO, EVP, DCEO, VP, GM, HOD, SPG) |
| `04_seed_role_mappings.sql` | Maps users to platform roles and business roles |

## Prerequisites

Before running these scripts:

1. **Database Connection**: You need access to the PostgreSQL database
2. **Account ID**: The scripts use GMR Group account ID `85a6e5c9-26f8-4f92-971e-db0cbb9b77a1`
3. **Permissions**: Ensure permissions exist in the `permissions` table
4. **Departments**: For HOD mappings, ensure departments exist (ENGINEERING, IT)

## Quick Start

### Option 1: Run Master Script (Recommended)

```bash
# Set your database credentials
export PGHOST=localhost
export PGPORT=5432
export PGDATABASE=synteraiq
export PGUSER=postgres
export PGPASSWORD=your_password

# Run master script
psql -f docs/testing/seed_scripts/00_run_all_seeds.sql
```

### Option 2: Run Individual Scripts

```bash
# Run scripts in order
psql -f docs/testing/seed_scripts/01_seed_users.sql
psql -f docs/testing/seed_scripts/02_seed_platform_roles.sql
psql -f docs/testing/seed_scripts/03_seed_business_roles.sql
psql -f docs/testing/seed_scripts/04_seed_role_mappings.sql
```

### Option 3: Using Docker/Container

```bash
# If using Docker
docker exec -i synteraiq-db psql -U postgres -d synteraiq < docs/testing/seed_scripts/00_run_all_seeds.sql
```

## Test Users Created

All users have password: **Test@1234**

| Email | Name | Role Type | Notes |
|-------|------|-----------|-------|
| roja.rani@gmrgroup.in | Roja Rani | System Admin | Existing user |
| aditya.reddy@gmrgroup.in | Aditya Reddy | CEO | Account-wide |
| priya.sharma@gmrgroup.in | Priya Sharma | EVP | Account-wide |
| rahul.kumar@gmrgroup.in | Rahul Kumar | DCEO | Account-wide |
| meera.patel@gmrgroup.in | Meera Patel | VP - Finance | Account-wide |
| vikram.singh@gmrgroup.in | Vikram Singh | VP - Operations | Account-wide |
| suresh.nair@gmrgroup.in | Suresh Nair | GM - Engineering | Account-wide |
| kavita.desai@gmrgroup.in | Kavita Desai | GM - IT | Account-wide |
| amit.verma@gmrgroup.in | Amit Verma | HOD - Engineering | Department-specific |
| deepa.iyer@gmrgroup.in | Deepa Iyer | HOD - IT | Department-specific |
| anand.krishnan@gmrgroup.in | Anand Krishnan | SPG Member | Account-wide |
| neha.gupta@gmrgroup.in | Neha Gupta | SPG Member | Account-wide |
| rajesh.menon@gmrgroup.in | Rajesh Menon | Initiator/Employee | - |
| sneha.pillai@gmrgroup.in | Sneha Pillai | Initiator/Employee | - |
| admin.rbac@gmrgroup.in | RBAC Admin | RBAC Administrator | - |
| auditor@gmrgroup.in | Audit User | Viewer/Auditor | - |

## Platform Roles Created

1. **System Admin** - Full system access (system.admin)
2. **RBAC Administrator** - Manage roles, users, and permissions
3. **Approver** - Approve/reject proposals
4. **HOD Approver** - HOD-level approvals
5. **SPG Member** - Strategic Planning Group approvals
6. **Initiator** - Create and submit proposals
7. **Viewer** - Read-only audit access
8. **SPG Admin** - SPG with admin permissions

## Business Roles Created

1. **CEO** - Chief Executive Officer (account-wide)
2. **EVP** - Executive Vice President (account-wide)
3. **DCEO** - Deputy CEO (account-wide)
4. **VP** - Vice President (account-wide)
5. **GM** - General Manager (account-wide)
6. **HOD** - Head of Department (department-specific)
7. **SPG** - Strategic Planning Group Member (account-wide)

## Role Mappings

### Platform Roles → Users

- **System Admin**: roja.rani@gmrgroup.in
- **RBAC Administrator**: admin.rbac@gmrgroup.in
- **Approver**: CEO, EVP, DCEO, VPs, GMs
- **HOD Approver**: HODs (amit.verma, deepa.iyer)
- **SPG Member**: SPG members (anand.krishnan, neha.gupta)
- **Initiator**: Employees (rajesh.menon, sneha.pillai)
- **Viewer**: auditor@gmrgroup.in

### Business Roles → Users

- **CEO**: aditya.reddy@gmrgroup.in
- **EVP**: priya.sharma@gmrgroup.in
- **DCEO**: rahul.kumar@gmrgroup.in
- **VP**: meera.patel@gmrgroup.in, vikram.singh@gmrgroup.in
- **GM**: suresh.nair@gmrgroup.in, kavita.desai@gmrgroup.in
- **HOD**: amit.verma@gmrgroup.in (Engineering), deepa.iyer@gmrgroup.in (IT)
- **SPG**: anand.krishnan@gmrgroup.in, neha.gupta@gmrgroup.in

## Verification

Each script includes verification queries. After running the scripts, check:

```sql
-- Verify users
SELECT email, first_name, last_name, status, email_verified
FROM users
WHERE email LIKE '%@gmrgroup.in'
ORDER BY email;

-- Verify platform roles
SELECT r.name, COUNT(rp.permission_id) AS permission_count
FROM roles r
LEFT JOIN role_permissions rp ON rp.role_id = r.id
WHERE r.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'
GROUP BY r.id, r.name
ORDER BY r.name;

-- Verify business roles
SELECT code, name, scope
FROM business_roles
WHERE account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'
  AND deleted_at IS NULL
ORDER BY code;

-- Verify user → platform role mappings
SELECT u.email, r.name AS platform_role
FROM users u
JOIN user_roles ur ON ur.user_id = u.id
JOIN roles r ON r.id = ur.role_id
WHERE u.email LIKE '%@gmrgroup.in'
  AND ur.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'
ORDER BY u.email, r.name;

-- Verify user → business role mappings
SELECT u.email, br.code AS business_role, d.code AS department
FROM users u
JOIN role_maps rm ON rm.user_id = u.id
JOIN business_roles br ON br.id = rm.business_role_id
LEFT JOIN departments d ON d.id = rm.department_id
WHERE u.email LIKE '%@gmrgroup.in'
  AND rm.account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'
ORDER BY br.code, u.email;
```

## Customization

### Changing Account ID

Update the `\set account_id` line in each script:

```sql
\set account_id 'your-account-id-here'
```

### Changing Department Codes

In `04_seed_role_mappings.sql`, update department codes for HOD mappings:

```sql
-- For Engineering HOD
AND d.code = 'ENGINEERING'  -- Change to your department code

-- For IT HOD
AND d.code = 'IT'  -- Change to your department code
```

### Changing Password

The scripts use a bcrypt hash for password `Test@1234`. To use a different password:

1. Generate a new bcrypt hash
2. Update the `\set password_hash` line in `01_seed_users.sql`

## Troubleshooting

### Issue: Permissions Not Found

**Error**: `INSERT INTO role_permissions` fails because permissions don't exist

**Solution**: Ensure permissions are created first. Check:

```sql
SELECT key FROM permissions WHERE account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1';
```

### Issue: Departments Not Found

**Error**: HOD role mappings fail because departments don't exist

**Solution**: Create departments first or update department codes in the script:

```sql
-- Check existing departments
SELECT code, name FROM departments
WHERE account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1';
```

### Issue: Duplicate Key Violations

**Error**: Unique constraint violations

**Solution**: Scripts use `ON CONFLICT DO NOTHING` to handle duplicates. If you need to re-run:

```sql
-- Clean up (use with caution!)
DELETE FROM role_maps WHERE account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1';
DELETE FROM user_roles WHERE account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1';
-- Then re-run the scripts
```

## Next Steps

After seeding the data:

1. ✅ Verify all users can log in with password `Test@1234`
2. ✅ Check that platform roles have correct permissions
3. ✅ Verify business role mappings are correct
4. 📖 Follow the **CROSS_UTILIZATION_TESTING_GUIDE.md** for testing workflows
5. 🧪 Begin testing cross-utilization scenarios

## Related Documentation

- [Cross-Utilization Testing Guide](../CROSS_UTILIZATION_TESTING_GUIDE.md)
- [Temporal Integration Tests](../TEMPORAL_INTEGRATION_TESTS.md)
- [Draft Proposal Verification](../DRAFT_PROPOSAL_VERIFICATION.md)

## Support

For issues or questions:
1. Check the verification queries in each script
2. Review the troubleshooting section above
3. Consult the main testing guide
4. Check application logs for detailed errors
