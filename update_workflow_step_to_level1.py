#!/usr/bin/env python3
"""
Script to update the workflow step to use LEVEL_1
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from sqlalchemy import text

def update_workflow_step_to_level1():
    """Update the workflow step to use LEVEL_1"""
    db = SessionLocal()
    
    try:
        # First, let's add LEVEL_1 to the database enum if it doesn't exist
        try:
            db.execute(text("ALTER TYPE approvallevel ADD VALUE IF NOT EXISTS 'LEVEL_1'"))
            db.commit()  # Commit the enum change first
            print("Added LEVEL_1 to approvallevel enum")
        except Exception as e:
            print(f"Could not add LEVEL_1 to enum: {e}")
        
        # Now update the workflow step
        result = db.execute(text("""
            UPDATE approval_workflow_steps 
            SET approval_level = 'LEVEL_1'::approvallevel 
            RETURNING id, approval_level
        """))
        
        updated_rows = result.fetchall()
        if updated_rows:
            print(f"Updated {len(updated_rows)} workflow steps:")
            for row in updated_rows:
                print(f"  ID: {row[0]}, approval_level: {row[1]}")
        else:
            print("No workflow steps found to update")
        
        db.commit()
        
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    update_workflow_step_to_level1() 