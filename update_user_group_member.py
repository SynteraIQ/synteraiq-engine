#!/usr/bin/env python3
"""
Script to update the user group member approval level to LEVEL_1
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from sqlalchemy import text

def update_user_group_member():
    """Update the user group member approval level to LEVEL_1"""
    db = SessionLocal()
    
    try:
        # Update the user group member
        result = db.execute(text("""
            UPDATE user_group_members 
            SET approval_level = 'LEVEL_1'::approvallevel 
            WHERE approval_level = 'MANAGER'
            RETURNING id, user_id, group_id, approval_level
        """))
        
        updated_rows = result.fetchall()
        if updated_rows:
            print(f"Updated {len(updated_rows)} user group members:")
            for row in updated_rows:
                print(f"  ID: {row[0]}")
                print(f"    User ID: {row[1]}")
                print(f"    Group ID: {row[2]}")
                print(f"    Approval Level: {row[3]}")
        else:
            print("No user group members found to update")
        
        db.commit()
        
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    update_user_group_member() 