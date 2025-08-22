#!/usr/bin/env python3
"""
Test Model Registration and Table Creation
"""

import os
import sys

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from api.db.database import Base, create_tables, drop_tables, engine


def main():
    """Test model registration and table creation"""
    print("🔍 Testing model registration...")

    # Import models to register them
    try:
        from api.entities.account import (
            Account,
            AccountAdmin,
            AccountInvitation,
            AccountSignupRequest,
        )
        from api.entities.approval_workflow import ApprovalWorkflow
        from api.entities.assistant import Assistant, AssistantType
        from api.entities.capex import AOPProject, CapExApproval, CapExProposal
        from api.entities.conversation import Conversation
        from api.entities.enums import ProjectPriority, UserRole
        from api.entities.file_upload import FileUpload
        from api.entities.organization import Organization
        from api.entities.user import User, UserRole
        from api.entities.user_group import UserGroup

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
