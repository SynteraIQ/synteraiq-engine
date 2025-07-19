#!/usr/bin/env python3
"""
Fix FileUploads Table - Drop and Recreate with uploaded_by column
"""

import sys
import os

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import engine, Base
from sqlalchemy import text

def main():
    """Drop and recreate the file_uploads table specifically"""
    print("🔧 Fixing file_uploads table...")
    
    # Import the FileUpload model to register it
    from apps.api.models.file_upload import FileUpload
    
    # Drop the file_uploads table specifically
    print("🗑️  Dropping file_uploads table...")
    try:
        with engine.connect() as conn:
            conn.execute(text("DROP TABLE IF EXISTS file_uploads CASCADE"))
            conn.commit()
        print("✅ file_uploads table dropped successfully")
    except Exception as e:
        print(f"⚠️  Warning: Could not drop file_uploads table: {str(e)}")
    
    # Create the file_uploads table with the new schema
    print("🏗️  Creating file_uploads table with uploaded_by column...")
    try:
        Base.metadata.create_all(bind=engine, tables=[FileUpload.__table__])
        print("✅ file_uploads table created successfully")
    except Exception as e:
        print(f"❌ Error creating file_uploads table: {str(e)}")
        return False
    
    print("\n🎉 FileUploads table fixed successfully!")
    print("📋 New schema includes:")
    print("   - uploaded_by field with foreign key to users.id")
    print("   - Proper indexes")
    print("   - User relationship")
    
    return True

if __name__ == "__main__":
    main() 