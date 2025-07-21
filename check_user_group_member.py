#!/usr/bin/env python3
"""
Script to check what the user group member has for approval_level
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from sqlalchemy import text

def check_user_group_member():
    """Check what the user group member has for approval_level"""
    db = SessionLocal()
    
    try:
        # Check what user group members exist
        result = db.execute(text("""
            SELECT id, user_id, group_id, approval_level, can_approve, is_active
            FROM user_group_members
        """))
        
        rows = result.fetchall()
        if rows:
            print(f"Found {len(rows)} user group members:")
            for row in rows:
                print(f"  ID: {row[0]}")
                print(f"    User ID: {row[1]}")
                print(f"    Group ID: {row[2]}")
                print(f"    Approval Level: {row[3]}")
                print(f"    Can Approve: {row[4]}")
                print(f"    Is Active: {row[5]}")
                print()
        else:
            print("No user group members found")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    check_user_group_member() 