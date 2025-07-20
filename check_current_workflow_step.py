#!/usr/bin/env python3
"""
Script to check what the current workflow step has
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from sqlalchemy import text

def check_current_workflow_step():
    """Check what the current workflow step has"""
    db = SessionLocal()
    
    try:
        # Check what workflow steps exist
        result = db.execute(text("""
            SELECT id, workflow_id, step_number, name, approval_level, approver_group_id
            FROM approval_workflow_steps
        """))
        
        rows = result.fetchall()
        if rows:
            print(f"Found {len(rows)} workflow steps:")
            for row in rows:
                print(f"  ID: {row[0]}")
                print(f"    Workflow ID: {row[1]}")
                print(f"    Step Number: {row[2]}")
                print(f"    Name: {row[3]}")
                print(f"    Approval Level: {row[4]}")
                print(f"    Approver Group: {row[5]}")
                print()
        else:
            print("No workflow steps found")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    check_current_workflow_step() 