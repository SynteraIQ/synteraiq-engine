# Migration Setup Guide

## Overview

This project uses Alembic for database migrations, including MVP test data insertion.

## Understanding the Setup

### Two Approaches Used

1. **Direct SQL** (`scripts/db/create_mvp_tables.sql`)
   - Used by `task setup` for quick initial setup
   - Creates all tables directly
   - Good for development

2. **Alembic Migrations** (`alembic/versions/`)
   - Used for production deployments
   - Tracks schema changes over time
   - Includes test data migration

## Common Issues and Solutions

### Issue: "type 'accounttype' already exists"

This happens when:
- Database was created using `task setup` (direct SQL)
- Then trying to run Alembic migrations
- Alembic doesn't know the schema already exists

**Solution:**
```bash
# Tell Alembic the database is up-to-date
./venv/bin/alembic stamp head

# Verify
./venv/bin/alembic current
# Should show: 008952e6ddeb (head)
```

### Issue: "Multiple head revisions are present"

This happens when migrations branch.

**Solution:**
```bash
# Check heads
./venv/bin/alembic heads

# Merge if needed or stamp specific head
./venv/bin/alembic stamp 008952e6ddeb
```

## Setup Workflows

### Fresh Development Setup

```bash
# 1. Start services
task services:up

# 2. Option A: Quick setup with SQL (recommended for dev)
task setup:fresh
./venv/bin/alembic stamp head  # Mark as migrated

# 2. Option B: Use migrations from scratch
dropdb synteraiq_engine
createdb synteraiq_engine
./venv/bin/alembic upgrade head

# 3. Start development
task dev
```

### Existing Database

```bash
# 1. Check current state
./venv/bin/alembic current

# 2. If empty (no output), stamp it
./venv/bin/alembic stamp head

# 3. Run any new migrations
./venv/bin/alembic upgrade head
```

### Production/Staging Deployment

```bash
# Always use migrations in production
alembic upgrade head
```

## How Test Data Migration Works

The migration `008952e6ddeb_insert_mvp_test_data.py`:

1. **Checks if table exists** - Skips if no schema yet
2. **Checks if data exists** - Skips if already bootstrapped  
3. **Inserts test data** - Only when needed

This makes it safe to run multiple times (idempotent).

## Test Data Created

- **Account:** Example Corporation (example-corp)
- **Users:**
  - test@example.com / Test@123
  - admin@example.com / Admin@123
- **Workspace:** Default Workspace
- **Roles:** Account Owner, System Admin

## Migration Commands

```bash
# Check current migration
./venv/bin/alembic current

# View history
./venv/bin/alembic history

# Upgrade to latest
./venv/bin/alembic upgrade head

# Downgrade one step
./venv/bin/alembic downgrade -1

# Create new migration
./venv/bin/alembic revision -m "Description"

# Auto-generate migration from model changes
./venv/bin/alembic revision --autogenerate -m "Description"
```

## Best Practices

### Development
- Use `task setup:fresh` for quick setup
- Always run `alembic stamp head` after manual schema creation
- Test migrations before committing

### Staging/Production
- Always use migrations
- Never run SQL scripts directly
- Test rollback procedures

### CI/CD
- Include `alembic upgrade head` in deployment scripts
- Run migrations before starting application
- Keep migration files in version control

## Troubleshooting

### Reset Everything

```bash
# Stop services
task down

# Clean database
task reset

# Fresh setup
task setup:fresh
./venv/bin/alembic stamp head

# Start
task dev
```

### Check Database State

```bash
# Check if test account exists
psql -U postgres -d synteraiq_engine -c "SELECT * FROM accounts WHERE slug='example-corp';"

# Check migration history
psql -U postgres -d synteraiq_engine -c "SELECT * FROM alembic_version;"
```

### Fix Migration Issues

```bash
# If migrations are out of sync
./venv/bin/alembic stamp head --purge  # Reset
./venv/bin/alembic upgrade head         # Reapply
```

## Important Notes

1. **API Gateway auto-runs migrations** - The API automatically runs `alembic upgrade head` on startup
2. **Migrations are idempotent** - Safe to run multiple times
3. **Test data is part of migrations** - No separate bootstrap needed
4. **Use appropriate method per environment**:
   - Development: `task setup` + stamp
   - Production: Always migrations

## Environment-Specific Migration

For different environments, you can create environment-specific migrations:

```python
# In migration file
import os

def upgrade():
    env = os.getenv('ENVIRONMENT', 'development')
    
    if env == 'production':
        # Production data
        slug = 'prod-corp'
        email = 'admin@company.com'
    else:
        # Test data
        slug = 'example-corp'
        email = 'test@example.com'
```