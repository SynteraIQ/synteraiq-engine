#!/usr/bin/env python3
"""
Script to fix the enum using the actual database enum values
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from sqlalchemy import text

def fix_enum_final():
    """Fix the enum using the actual database enum values"""
    db = SessionLocal()
    
    try:
        # First, let's see what enum values are actually in the database
        result = db.execute(text("SELECT unnest(enum_range(NULL::approvallevel)) as enum_value"))
        enum_values = [row[0] for row in result.fetchall()]
        print(f"Database enum values: {enum_values}")
        
        # Now let's update the workflow step to use a valid enum value
        if 'LEVEL_1' in enum_values:
            update_result = db.execute(text("""
                UPDATE approval_workflow_steps 
                SET approval_level = 'LEVEL_1'::approvallevel 
                RETURNING id, approval_level
            """))
            
            updated_rows = update_result.fetchall()
            if updated_rows:
                print(f"Updated {len(updated_rows)} workflow steps:")
                for row in updated_rows:
                    print(f"  ID: {row[0]}, approval_level: {row[1]}")
            else:
                print("No workflow steps found to update")
        else:
            print("LEVEL_1 not found in enum values")
        
        db.commit()
        
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    fix_enum_final() 