# Staging Deployment Checklist

## Pre-Deployment Checks

### Database
- [x] All migrations created and tested locally
- [x] Seed data prepared with proper roles and permissions
- [x] Removed soft delete and versioning fields for MVP
- [x] Test users created with appropriate access levels

### Code Quality
- [x] Fixed all deleted_at references in codebase
- [ ] Run linting: `./venv/bin/black . --check`
- [ ] Run type checking: `./venv/bin/mypy .`
- [ ] Run tests: `pytest`

### Authentication & Authorization
- [x] Login working with test@example.com / Test@123
- [x] 6 user roles created (Admin, SPG Team, Initiator, GM, Dy CEO, CEO)
- [x] 13 permissions created for IQ modules
- [x] Role-permission mappings configured

### API Endpoints
- [x] Authentication endpoints working
- [ ] CapEx proposal endpoints tested
- [ ] AOP project endpoints tested
- [ ] Approval workflow endpoints tested

## Deployment Steps

1. **Commit Changes**
```bash
git add .
git commit -m "feat: MVP release with RBAC, permissions, and seed data

- Removed soft delete and versioning for MVP simplicity
- Added comprehensive permission system for IQ modules
- Created 6 business roles with proper access mappings
- Added seed data with test users and sample projects
- Fixed all entity-database alignment issues"
```

2. **Push to Staging**
```bash
git push origin main
```

3. **On Staging Server**
```bash
# Pull latest code
git pull origin main

# Install/update dependencies
./venv/bin/pip install -r requirements.txt

# Drop and recreate database (for clean slate)
PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -U $DB_USER -c "DROP DATABASE IF EXISTS synteraiq_engine;"
PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -U $DB_USER -c "CREATE DATABASE synteraiq_engine;"

# Run migrations (includes seed data)
./venv/bin/alembic upgrade head

# Start services
task dev  # or your production start command
```

## Test Users for Demo

| Email | Password | Role | Access |
|-------|----------|------|--------|
| test@example.com | Test@123 | Admin | Full system access |
| spg.team@example.com | SPG@123 | SPG Team | AOP IQ, RBAC IQ |
| john.initiator@example.com | Init@123 | Initiator | Proposal IQ, Projects IQ |
| robert.gm@example.com | GM@123 | General Manager | Proposals, Approvals |
| linda.dyceo@example.com | DyCEO@123 | Deputy CEO | Approvals, Analytics |
| michael.ceo@example.com | CEO@123 | CEO | Final approval authority |

## IQ Module Permissions

- **AOP IQ**: Annual Operating Plan management
- **Projects IQ**: Project lifecycle management
- **Analytics IQ**: Reports and dashboards
- **Proposal IQ**: CapEx proposal creation and management
- **Approval IQ**: Approval workflow execution
- **RBAC IQ**: Role and permission management

## Sample Data Available

- 1 Account: Example Corporation (slug: example-corp)
- 1 Workspace: Corporate Finance
- 4 Departments: Finance, IT, Operations, HR
- 5 AOP Projects with budget allocations
- 1 Sample CapEx Proposal (CAPEX-2025-001)
- Approval thresholds configured by role level

## Post-Deployment Verification

1. Test login with each user role
2. Verify permissions are enforced correctly
3. Check that sample data is visible
4. Test proposal creation workflow
5. Verify approval routing based on thresholds

## Rollback Plan

If issues occur:
```bash
# Revert to previous version
git checkout <previous-commit-hash>

# Restore database from backup
psql -h $DB_HOST -U $DB_USER synteraiq_engine < backup.sql

# Restart services
task dev
```

## Notes

- All deleted_at and soft delete fields have been removed
- Version tracking simplified to single integer field where needed
- Focus on MVP functionality with clean, working RBAC
- Database is clean and properly aligned with entities