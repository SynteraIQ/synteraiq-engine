# Seed Data Management System

Environment-specific database seeding for SynteraIQ Engine.

## Overview

This system provides a modular, environment-aware approach to seeding the database with appropriate data for different deployment environments:

- **Development**: Comprehensive test data with multiple accounts, users, and scenarios
- **Staging**: Production-like test data for realistic testing
- **Production**: Minimal essential system data only (roles, permissions, platform admin)

## Usage

### Using Task Commands (Recommended)

```bash
# Quick test user for immediate testing
task db:test-user
# Creates: test@example.com / Test@123

# Seed development database (comprehensive data)
task db:seed:dev

# Seed staging database
task db:seed:staging

# Seed production database (requires PLATFORM_ADMIN_PASSWORD env var)
PLATFORM_ADMIN_PASSWORD="secure-password" task db:seed:production

# Check if database needs seeding
task db:seed:check

# Show database statistics
task db:seed:stats

# Clear and reseed (DANGEROUS!)
task db:seed:clear ENV=development
```

### Using CLI Directly

```bash
# Seed development database
python scripts/seed_data/seed_database.py --env development

# Seed staging database
python scripts/seed_data/seed_database.py --env staging

# Seed production (requires env var and --force flag)
PLATFORM_ADMIN_PASSWORD="secure-password" python scripts/seed_data/seed_database.py --env production --force

# Check if database needs seeding
python scripts/seed_data/seed_database.py --check

# Get database statistics
python scripts/seed_data/seed_database.py --stats

# Clear and reseed
python scripts/seed_data/seed_database.py --env development --clear

# Verbose mode for debugging
python scripts/seed_data/seed_database.py --env development --verbose
```

## Environment Data

### Development Environment

Comprehensive test data including:

**Quick Test Credentials:**
- **Email**: `test@example.com`
- **Password**: `Test@123`
- **Role**: Account Owner on Acme Corp
- **Purpose**: Quick login testing without full seed

**Accounts:**
- Acme Corporation (Enterprise)
- Tech Startup Inc (Business)
- Small Business LLC (Business)
- Global Enterprise PLC (Enterprise)
- John Doe Consulting (Individual)

**Users:**
- Super admin (`admin@synteraiq.com` / `Admin@123456`)
- Test user (`test@example.com` / `Test@123`)
- Account owners
- Department managers
- Regular users
- Test users for various scenarios

**Workspaces:**
- Departments (Engineering, Marketing, Finance)
- Projects (Project Alpha)
- Teams (Product Team)
- Regional (EMEA, APAC)

**Roles:**
- All system roles with comprehensive permissions
- Various role assignments for testing RBAC

### Staging Environment

Production-like test data including:

**Accounts:**
- Demo Enterprise Corp
- Test Business Inc

**Users:**
- Staging admin
- Realistic business users (CEO, CFO, managers)

**Workspaces:**
- Department-based workspaces
- Project workspaces with budgets

### Production Environment

Minimal essential data only:

**System Data:**
- Core system roles and permissions
- Platform super admin user

**No Test Data:**
- No default accounts
- No test users
- No demo workspaces

## Architecture

### Structure

```
scripts/seed_data/
├── base/
│   ├── __init__.py
│   └── base_seeder.py          # Abstract base class
├── environments/
│   ├── __init__.py
│   ├── development.py          # Development seed data
│   ├── staging.py              # Staging seed data
│   └── production.py           # Production seed data
├── seed_database.py            # Main CLI tool
└── README.md
```

### Base Seeder

The `BaseSeeder` class provides:
- Common seeding logic
- Entity creation methods
- Reference resolution
- Transaction management
- Idempotency (won't create duplicates)

### Environment Seeders

Each environment seeder implements:
- `get_system_roles()`: Roles and permissions
- `get_accounts()`: Account data
- `get_users()`: User data
- `get_workspaces()`: Workspace data
- `get_user_role_assignments()`: Role assignments

## Security Considerations

### Production Seeding

- Requires explicit `--force` flag
- Admin password must be provided via environment variable
- No test data is created
- Only essential system data

### Password Security

- Development/Staging: Uses predictable passwords for testing
- Production: Requires secure password via environment variable
- All passwords are properly hashed using the auth system

### Data Safety

- Seeding checks for existing data
- Won't create duplicates
- Clear operation requires explicit confirmation
- Production operations require additional flags

## Testing

```bash
# Test development seeding
task db:reset
task db:seed:dev
task db:seed:stats

# Test idempotency (should not create duplicates)
task db:seed:dev
task db:seed:stats

# Test clear and reseed
task db:seed:clear ENV=development
task db:seed:stats
```

## Troubleshooting

### Database Connection Issues

```bash
# Check if services are running
task services:status

# Start services if needed
task services:up

# Check database connection
task db:shell
```

### Permission Issues

```bash
# Make script executable
chmod +x scripts/seed_data/seed_database.py

# Check virtual environment
source venv/bin/activate
which python
```

### Import Errors

```bash
# Ensure you're in project root
pwd  # Should show synteraiq-engine directory

# Check Python path
python -c "import sys; print(sys.path)"
```

## Adding New Seed Data

1. Edit the appropriate environment file:
   - `environments/development.py` for dev data
   - `environments/staging.py` for staging data
   - `environments/production.py` for production (rarely needed)

2. Add new entities to the relevant methods:
   - `get_accounts()` for new accounts
   - `get_users()` for new users
   - `get_workspaces()` for new workspaces
   - `get_user_role_assignments()` for role assignments

3. Test the changes:
   ```bash
   task db:seed:check
   task db:seed ENV=development
   ```

## Best Practices

1. **Development**: Include diverse test scenarios
2. **Staging**: Use realistic business data
3. **Production**: Only essential system data
4. **Passwords**: Use secure passwords in staging/production
5. **References**: Use reference keys (slugs, usernames) for relationships
6. **Idempotency**: Always check for existing data before creating