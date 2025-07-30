#!/usr/bin/env python3
"""
Test Model Registration and Table Creation
"""

import sys
import os

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import Base, engine, create_tables, drop_tables

def main():
    """Test model registration and table creation"""
    print("🔍 Testing model registration...")
    
    # Import models to register them
    try:
        from apps.api.models.account import Account, AccountSignupRequest, AccountAdmin, AccountInvitation
        from apps.api.models.organization import Organization
        from apps.api.models.user import User, UserRole
        from apps.api.models.capex import AOPProject, CapExProposal, CapExApproval
        from apps.api.models.assistant import Assistant, AssistantType
        from apps.api.models.approval_workflow import ApprovalWorkflow
        from apps.api.models.user_group import UserGroup
        from apps.api.models.conversation import Conversation
        from apps.api.models.file_upload import FileUpload
        from apps.api.models.enums import UserRole, ProjectPriority
        
        print("✅ All models imported successfully")
    except Exception as e:
        print(f"❌ Error importing models: {str(e)}")
        return False
    
    print(f"📋 Registered tables: {list(Base.metadata.tables.keys())}")
    
    if not Base.metadata.tables:
        print("❌ No tables registered!")
        return False
    
    print("\n🗑️  Dropping existing tables...")
    try:
        drop_tables()
        print("✅ Tables dropped successfully")
    except Exception as e:
        print(f"⚠️  Warning: Could not drop tables: {str(e)}")
    
    print("\n🏗️  Creating new tables...")
    try:
        create_tables()
        print("✅ Tables created successfully")
    except Exception as e:
        print(f"❌ Error creating tables: {str(e)}")
        return False
    
    print("\n🎉 Database schema updated successfully!")
    return True

if __name__ == "__main__":
    main() 