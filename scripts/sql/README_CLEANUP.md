# AOP Data Cleanup Scripts

Comprehensive SQL scripts for cleaning up AOP (Annual Operating Plan) data, including projects, budgets, proposals, and related entities.

## 📁 Files

1. **`cleanup_aop_data.sql`** - Full cleanup script with multiple options
2. **`dev_cleanup_aop.sql`** - Quick dev cleanup (hard delete all)
3. **`../cleanup_aop.sh`** - Interactive shell script wrapper

## 🚀 Quick Start

### Option 1: Interactive Shell Script (Recommended)

```bash
# From project root
./scripts/cleanup_aop.sh
```

**Features:**
- Interactive menu
- Shows current statistics
- Multiple cleanup options
- Safety confirmations
- Database backup support

### Option 2: Direct SQL Execution

```bash
# Soft delete (recommended)
psql -h localhost -U postgres -d synteraiq_engine -f scripts/sql/cleanup_aop_data.sql

# Hard delete (dev only)
psql -h localhost -U postgres -d synteraiq_engine -f scripts/sql/dev_cleanup_aop.sql
```

## 📊 Cleanup Options

### 1. Soft Delete (Recommended for Production)

**What it does:**
- Sets `deleted_at` timestamp on all records
- Preserves data for audit trail
- Can be recovered if needed
- Filtered out by application logic

**Usage:**
```sql
-- Run OPTION 1 from cleanup_aop_data.sql
-- OR
./scripts/cleanup_aop.sh
# Select option 2
```

**Tables affected:**
- `aop_projects` - Set `deleted_at`
- `budget_allocations` - Set `deleted_at`
- `budget_reservations` - Set `deleted_at`, status='released'
- `capex_proposals` - Set `deleted_at`

**Recovery:**
```sql
-- Run RECOVERY section from cleanup_aop_data.sql
-- OR
./scripts/cleanup_aop.sh
# Select option 6
```

### 2. Hard Delete (Development Only)

⚠️ **WARNING: Permanent deletion! Cannot be recovered!**

**What it does:**
- Completely removes all records from database
- Deletes in correct order respecting FK constraints
- Clears audit trail

**Usage:**
```sql
-- Run OPTION 2 from cleanup_aop_data.sql (uncomment first)
-- OR
./scripts/cleanup_aop.sh
# Select option 3 or 8
# Type 'DELETE ALL' to confirm
```

**Deletion order:**
1. `capex_budget_movements` - Audit trail
2. `budget_reservations` - Budget reservations
3. `cross_utilization_allocations` - Cross-util
4. `budget_allocations` - Budget allocations
5. `capex_proposals` - Proposals
6. `aop_upload_history` - Upload history
7. `aop_project_years` - Year allocations
8. `aop_projects` - Projects

### 3. Selective Cleanup (By Fiscal Year)

**Usage:**
```bash
./scripts/cleanup_aop.sh
# Select option 4
# Enter fiscal year (e.g., 2025)
```

**SQL:**
```sql
-- Clean up FY2025 only
UPDATE capex_proposals SET deleted_at = NOW()
WHERE aop_project_id IN (SELECT id FROM aop_projects WHERE fiscal_year = 2025);

UPDATE budget_allocations SET deleted_at = NOW()
WHERE aop_project_id IN (SELECT id FROM aop_projects WHERE fiscal_year = 2025);

UPDATE aop_projects SET deleted_at = NOW()
WHERE fiscal_year = 2025;

DELETE FROM aop_project_years WHERE fiscal_year = 2025;
```

### 4. Selective Cleanup (By Department)

**SQL:**
```sql
-- Replace with actual department_id
UPDATE capex_proposals SET deleted_at = NOW()
WHERE aop_project_id IN (
    SELECT id FROM aop_projects WHERE department_id = 'YOUR-DEPT-UUID'
);

UPDATE budget_allocations SET deleted_at = NOW()
WHERE aop_project_id IN (
    SELECT id FROM aop_projects WHERE department_id = 'YOUR-DEPT-UUID'
);

UPDATE aop_projects SET deleted_at = NOW()
WHERE department_id = 'YOUR-DEPT-UUID';
```

## 📈 Verification Queries

### Check Current State

```sql
-- Active (non-deleted) records
SELECT
    (SELECT COUNT(*) FROM aop_projects WHERE deleted_at IS NULL) as active_projects,
    (SELECT COUNT(*) FROM aop_project_years) as total_years,
    (SELECT COUNT(*) FROM budget_allocations WHERE aop_project_id IS NOT NULL AND deleted_at IS NULL) as active_allocations,
    (SELECT COUNT(*) FROM capex_proposals WHERE aop_project_id IS NOT NULL AND deleted_at IS NULL) as active_proposals;
```

### Check Soft-Deleted Records

```sql
SELECT
    (SELECT COUNT(*) FROM aop_projects WHERE deleted_at IS NOT NULL) as deleted_projects,
    (SELECT COUNT(*) FROM budget_allocations WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL) as deleted_allocations,
    (SELECT COUNT(*) FROM capex_proposals WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL) as deleted_proposals;
```

### Budget Summary by Year

```sql
SELECT
    ba.fiscal_year,
    COUNT(*) as allocation_count,
    SUM(ba.total_budget)::numeric(15,2) as total_budget,
    SUM(ba.allocated_amount)::numeric(15,2) as total_allocated,
    SUM(ba.reserved)::numeric(15,2) as total_reserved,
    SUM(ba.spent_amount)::numeric(15,2) as total_spent
FROM budget_allocations ba
WHERE ba.aop_project_id IS NOT NULL
  AND ba.deleted_at IS NULL
GROUP BY ba.fiscal_year
ORDER BY ba.fiscal_year DESC;
```

## 💾 Backup Before Cleanup

### Create Backup

```bash
# Using shell script
./scripts/cleanup_aop.sh
# Select option 7

# OR manually
pg_dump -h localhost -U postgres \
    -t aop_projects \
    -t aop_project_years \
    -t budget_allocations \
    -t budget_reservations \
    -t capex_proposals \
    -t aop_upload_history \
    synteraiq_engine > backup_aop_$(date +%Y%m%d_%H%M%S).sql
```

### Restore from Backup

```bash
psql -h localhost -U postgres -d synteraiq_engine < backup_aop_20251120_123456.sql
```

## 🔄 Data Recovery

### Recover Soft-Deleted Data

```sql
BEGIN;

-- Recover projects
UPDATE aop_projects
SET deleted_at = NULL, deleted_by = NULL
WHERE deleted_at IS NOT NULL;

-- Recover budget allocations
UPDATE budget_allocations
SET deleted_at = NULL, deleted_by = NULL
WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL;

-- Recover proposals
UPDATE capex_proposals
SET deleted_at = NULL, deleted_by = NULL
WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL;

-- Recover reservations
UPDATE budget_reservations
SET deleted_at = NULL, status = 'active'
WHERE budget_allocation_id IN (
    SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
) AND deleted_at IS NOT NULL;

COMMIT;
```

## 🔗 Foreign Key Relationships

```
aop_projects (parent)
  ├── aop_project_years (CASCADE DELETE via FK)
  ├── budget_allocations (aop_project_id)
  │     ├── budget_reservations (budget_allocation_id)
  │     └── capex_budget_movements (budget_allocation_id)
  ├── capex_proposals (aop_project_id)
  └── cross_utilization_allocations (source/target_aop_project_id)
```

**Deletion Order:** Children → Parent
1. Delete movements (audit trail)
2. Delete reservations
3. Delete allocations
4. Delete proposals
5. Delete cross-util
6. Delete years
7. Delete projects

## ⚠️ Safety Checklist

Before running cleanup in production:

- [ ] **Backup database** (see backup section)
- [ ] **Verify environment** (not production if hard delete)
- [ ] **Check dependencies** (proposals, budgets referencing AOP)
- [ ] **Use soft delete first** (can be recovered)
- [ ] **Test on dev/staging** before production
- [ ] **Get approval** for production cleanup
- [ ] **Document reason** for cleanup (audit trail)
- [ ] **Verify after cleanup** (run verification queries)

## 🎯 Common Scenarios

### Scenario 1: Fresh Testing Environment

```bash
# Quick reset for development
./scripts/cleanup_aop.sh
# Select option 8 (dev quick cleanup)
# Type 'DELETE ALL'
```

### Scenario 2: Remove Old Fiscal Year Data

```bash
# Keep recent data, remove old
./scripts/cleanup_aop.sh
# Select option 4 (cleanup by fiscal year)
# Enter: 2023
```

### Scenario 3: Soft Delete with Recovery Option

```bash
# Soft delete (can undo)
./scripts/cleanup_aop.sh
# Select option 2 (soft delete)

# Later, if needed to recover:
./scripts/cleanup_aop.sh
# Select option 6 (recover)
```

### Scenario 4: Production Cleanup

```bash
# 1. Create backup first
./scripts/cleanup_aop.sh
# Select option 7

# 2. Soft delete (preserves audit trail)
./scripts/cleanup_aop.sh
# Select option 2

# 3. Verify results
./scripts/cleanup_aop.sh
# Select option 1 (show stats)
```

## 📝 Notes

1. **Soft Delete** is implemented via `deleted_at` timestamp
2. **Hard Delete** permanently removes records
3. **View filtering**: `aop_project_years_with_budget` view automatically filters deleted projects
4. **Cascade deletes**: Some FK constraints have CASCADE, others require manual deletion
5. **Audit trail**: `capex_budget_movements` tracks all budget changes
6. **Budget reservations**: Status field tracks lifecycle (active/released/converted)

## 🐛 Troubleshooting

### FK Constraint Violations

If you get FK constraint errors:
```
ERROR: update or delete on table "X" violates foreign key constraint "Y"
```

**Solution:** Delete in correct order (see deletion order above)

### Permission Denied

```bash
# Grant necessary permissions
GRANT DELETE ON ALL TABLES IN SCHEMA public TO your_user;
```

### Rollback on Error

All scripts use transactions (`BEGIN/COMMIT`), so errors automatically rollback changes.

## 📞 Support

For issues or questions:
- Check table relationships diagram
- Review deletion order
- Run verification queries first
- Test on dev/staging before production
- Create backups before destructive operations

## 📚 Related Documentation

- `/docs/aop/BUDGET_FIELDS_FIX.md` - Budget field architecture
- `/docs/architecture/BUDGET_TRACKING_REFACTORING.md` - Budget tracking system
- `/docs/capex/budget/BUDGET_ARCHITECTURE.md` - Overall budget architecture
