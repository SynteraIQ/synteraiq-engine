#!/usr/bin/env python3
"""
Recreate Database Tables with Updated Schema
"""

import sys
import os

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import drop_tables, create_tables
from apps.api.db.init_db import init_db

def main():
    """Drop and recreate all database tables"""
    print("🗑️  Dropping existing tables...")
    try:
        drop_tables()
        print("✅ Tables dropped successfully")
    except Exception as e:
        print(f"⚠️  Warning: Could not drop tables: {str(e)}")
    
    print("\n🏗️  Creating new tables with updated schema...")
    try:
        create_tables()
        print("✅ Tables created successfully")
    except Exception as e:
        print(f"❌ Error creating tables: {str(e)}")
        return False
    
    print("\n🎉 Database schema updated successfully!")
    print("📋 New schema includes:")
    print("   - FileUpload.uploaded_by field")
    print("   - Proper foreign key constraints")
    print("   - Updated indexes")
    
    return True

if __name__ == "__main__":
    main() 