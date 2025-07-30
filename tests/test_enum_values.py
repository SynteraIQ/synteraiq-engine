#!/usr/bin/env python3
"""
Test script to check enum values in the database
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from apps.api.models.user_group import ApprovalLevel
from sqlalchemy import text

def test_enum_values():
    """Test what enum values are available"""
    db = SessionLocal()
    
    try:
        # Test the enum values
        print("Testing ApprovalLevel enum values:")
        for level in ApprovalLevel:
            print(f"  {level.name} = {level.value}")
        
        # Try to query the database to see what values exist
        result = db.execute(text("SELECT unnest(enum_range(NULL::approvallevel)) as enum_value"))
        print("\nDatabase enum values:")
        for row in result:
            print(f"  {row[0]}")
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    test_enum_values() 