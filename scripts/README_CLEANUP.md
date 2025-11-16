# Database Cleanup Scripts

This directory contains scripts to clean up CapEx data while preserving core organizational data.

## Scripts

### 1. `backup_database.sh`
Creates a timestamped backup of the PostgreSQL database.

### 2. `cleanup_capex_data.py`
Removes all CapEx-related data while preserving users, roles, and organizational structure.

## What Gets Deleted

The cleanup script will **PERMANENTLY DELETE**:
- ✘ All CapEx proposals and related data
- ✘ All workflow runs and step runs
- ✘ All approval matrices and thresholds
- ✘ All budget allocations and movements
- ✘ All cross-utilization requests and allocations
- ✘ All workflow definitions
- ✘ All workflow tracking events
- ✘ All approval requests

## What Gets Preserved

The cleanup script will **PRESERVE**:
- ✅ Users and authentication data
- ✅ Roles and business roles
- ✅ Departments and organizational structure
- ✅ Workspaces and accounts
- ✅ Permissions and role mappings

## Usage Instructions

### Step 1: Backup Your Database (HIGHLY RECOMMENDED)

```bash
# Navigate to scripts directory
cd /Users/sudha/GMR/CapEX/windsurf/synteraiq-engine/scripts

# Run backup script
./backup_database.sh
```

This creates a backup file in `./backups/synteraiq_engine_YYYYMMDD_HHMMSS.sql`

### Step 2: Run Cleanup Script

```bash
# Make sure you're in the project root
cd /Users/sudha/GMR/CapEX/windsurf/synteraiq-engine

# Run cleanup script
python3 scripts/cleanup_capex_data.py
```

**IMPORTANT**: The script will ask for confirmation. You must type exactly:
```
DELETE ALL CAPEX DATA
```

### Step 3: Verify Results

The script will automatically:
1. Delete all CapEx data in the correct order (respecting foreign key constraints)
2. Show a summary of deleted rows per table
3. Verify that preserved data (users, roles, departments) is still intact

## Example Output

```
==========================================
🧹 STARTING CAPEX DATA CLEANUP
==========================================

📊 Step 1: Deleting workflow tracking events...
✅ Deleted 150 rows from workflow_tracking_events

📊 Step 2: Deleting step runs...
✅ Deleted 450 rows from step_runs

...

==========================================
📊 CLEANUP SUMMARY
==========================================
  approval_matrices                        :     12 rows
  approval_requests                        :     45 rows
  budget_movements                         :      8 rows
  capex_proposals                          :     32 rows
  step_runs                                :    450 rows
  workflow_runs                            :     75 rows
  ...
----------------------------------------
  TOTAL ROWS DELETED                       :    850
==========================================

🔍 VERIFYING PRESERVED DATA
==========================================
✅ Users                 :     15 rows (preserved)
✅ Roles                 :      8 rows (preserved)
✅ Business Roles        :     12 rows (preserved)
✅ Departments           :     10 rows (preserved)
✅ Workspaces           :      3 rows (preserved)
✅ Accounts             :      1 rows (preserved)
==========================================

✅ CLEANUP COMPLETED SUCCESSFULLY
```

## Restoring from Backup

If you need to restore your database from a backup:

```bash
# Stop the application first
# Then restore from backup file

PGPASSWORD='postgres' psql -h localhost -U postgres -d synteraiq_engine < ./backups/synteraiq_engine_YYYYMMDD_HHMMSS.sql
```

## Safety Features

The cleanup script has several safety features:

1. **Confirmation Required**: You must type the exact confirmation phrase
2. **Transaction-based**: All deletions happen in a single transaction (all-or-nothing)
3. **Foreign Key Awareness**: Deletes in the correct order to avoid constraint violations
4. **Error Handling**: If any deletion fails, all changes are rolled back
5. **Verification**: Automatically verifies preserved data after cleanup

## Troubleshooting

### Error: "Foreign key constraint violation"
This means the deletion order is incorrect. The script should handle this, but if you see this error, please report it.

### Error: "Table does not exist"
Some tables might not exist in your database. The script will log a warning but continue.

### Error: "Permission denied"
Make sure your database user has DELETE permissions on all tables.

## After Cleanup

After running the cleanup, you can:
1. Create fresh test data
2. Import new CapEx proposals
3. Set up new approval matrices
4. Start testing the new workflow system

Your user accounts, roles, and organizational structure will all be intact!

## Questions?

If you encounter any issues or need help, check the script logs or ask for assistance.
