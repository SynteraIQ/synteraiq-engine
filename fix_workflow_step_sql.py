#!/usr/bin/env python3
"""
Script to fix the workflow step enum value using direct SQL
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from sqlalchemy import text

def fix_workflow_step_sql():
    """Fix the workflow step enum value using direct SQL"""
    db = SessionLocal()
    
    try:
        # Use direct SQL to update the enum value
        result = db.execute(text("""
            UPDATE approval_workflow_steps 
            SET approval_level = 'LEVEL_1'::approvallevel 
            WHERE approval_level = 'MANAGER'
            RETURNING id, approval_level
        """))
        
        updated_rows = result.fetchall()
        if updated_rows:
            print(f"Updated {len(updated_rows)} workflow steps:")
            for row in updated_rows:
                print(f"  ID: {row[0]}, approval_level: {row[1]}")
        else:
            print("No workflow steps found with MANAGER approval level")
        
        db.commit()
        
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    fix_workflow_step_sql() 