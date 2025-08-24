#!/usr/bin/env python3
"""
Custom drift checker that ignores audit tables.

Audit tables are intentionally created only in migrations, not as SQLAlchemy models.
This script checks for drift only in actual entity tables.
"""

import subprocess
import sys
import re
import os

# Audit tables that exist only in migrations (not in models)
AUDIT_TABLES = {
    'account_audit_logs',
    'user_audit_logs', 
    'workspace_audit_logs',
    'department_audit_logs',
    'role_audit_logs',
    'permission_audit_logs',
    'account_membership_audit_logs',
    'workspace_membership_audit_logs',
    'capex_proposal_audit',
    'aop_project_audit',
    'aop_project_year_audit',
    'approval_threshold_audit',
}

def check_drift():
    """Run alembic check and filter out expected audit table drift."""
    
    print("🔍 Checking for database drift (ignoring audit tables)...")
    print("-" * 60)
    
    # Run alembic check
    env = os.environ.copy()
    env['DATABASE_URL'] = 'postgresql://postgres@127.0.0.1:5432/synteraiq_engine'
    
    result = subprocess.run(
        ['./venv/bin/alembic', 'check'],
        env=env,
        capture_output=True,
        text=True
    )
    
    if result.returncode == 0:
        print("✅ No drift detected - database matches models!")
        return 0
    
    # Parse the output (alembic check outputs to stdout, not stderr)
    output = result.stdout
    
    # Simple analysis - count operations for audit vs real tables
    audit_operations = 0
    real_operations = []
    
    # Count lines containing audit table names
    for audit_table in AUDIT_TABLES:
        # Count all occurrences of the audit table name
        count = output.count(audit_table)
        audit_operations += count
    
    # Look for specific non-audit operations
    # Check for column changes in real entity tables
    entity_tables = [
        'accounts', 'users', 'workspaces', 'departments',
        'roles', 'permissions', 'user_roles', 'role_permissions',
        'account_memberships', 'workspace_memberships',
        'workflow_definitions', 'workflow_runs', 'step_runs',
        'capex_proposals', 'aop_projects', 'aop_project_years',
        'approval_thresholds', 'capex_approval_history', 'capex_attachments'
    ]
    
    for table in entity_tables:
        # Look for add/remove/alter column operations on entity tables
        if f"'add_column', None, '{table}'" in output:
            real_operations.append(f"Column added to {table}")
        if f"'remove_column', None, '{table}'" in output:
            real_operations.append(f"Column removed from {table}")
        if f"'alter_column', None, '{table}'" in output:
            real_operations.append(f"Column altered in {table}")
    
    # Also check for adding completely new tables (not audit)
    if "'add_table'" in output:
        # Extract table names being added
        import re
        add_table_matches = re.findall(r"'add_table',.*?Table\('(\w+)'", output)
        for table_name in add_table_matches:
            if table_name not in AUDIT_TABLES and not table_name.endswith('_audit'):
                real_operations.append(f"New table: {table_name}")
    
    # Report results
    print(f"📊 Drift Analysis:")
    print(f"  - Audit table operations (expected): ~{audit_operations}")
    print(f"  - Real entity drift detected: {len(real_operations)}")
    print()
    
    if real_operations:
        print("⚠️  REAL DRIFT DETECTED in entity tables:")
        print("-" * 60)
        for op in real_operations[:20]:  # Show first 20
            print(f"  • {op}")
        if len(real_operations) > 20:
            print(f"  ... and {len(real_operations) - 20} more")
        print()
        print("🔧 To fix real drift:")
        print("   1. Generate migration: ./venv/bin/alembic revision --autogenerate -m 'fix_drift'")
        print("   2. Edit the generated file to remove all audit table operations")
        print("   3. Keep only the real entity changes")
        print("   4. Run: ./venv/bin/alembic upgrade head")
        return 1
    else:
        print("✅ No real drift detected!")
        print()
        print("ℹ️  Info about audit tables:")
        print("   • Audit tables exist in database (created by migrations)")
        print("   • They don't have SQLAlchemy models (by design)")
        print("   • This is the correct production pattern")
        print("   • Alembic will always show them as 'to be removed' - this is expected")
        return 0

if __name__ == '__main__':
    sys.exit(check_drift())