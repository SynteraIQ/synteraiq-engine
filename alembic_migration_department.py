#!/usr/bin/env python3
"""
Generate Alembic migration to change dept_id to department in AOPProject.

Run this script to create the migration, then apply it.
"""

import subprocess
import sys

# Migration message
message = "Replace dept_id with department text field in AOPProject"

print(f"Creating migration: {message}")
print("-" * 50)

# Generate the migration
try:
    result = subprocess.run(
        ["./venv/bin/alembic", "revision", "--autogenerate", "-m", message],
        capture_output=True,
        text=True
    )
    
    if result.returncode == 0:
        print("✅ Migration created successfully!")
        print(result.stdout)
        
        # Now apply the migration
        print("\nApplying migration...")
        apply_result = subprocess.run(
            ["./venv/bin/alembic", "upgrade", "head"],
            capture_output=True,
            text=True
        )
        
        if apply_result.returncode == 0:
            print("✅ Migration applied successfully!")
        else:
            print(f"❌ Failed to apply migration: {apply_result.stderr}")
    else:
        print(f"❌ Failed to create migration: {result.stderr}")
        
except Exception as e:
    print(f"❌ Error: {e}")
    sys.exit(1)