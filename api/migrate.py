#!/usr/bin/env python3
"""
Database migration script for Vercel deployment
"""

import os
import sys
from pathlib import Path

# Add the apps/api directory to Python path
current_dir = Path(__file__).parent.parent
api_dir = current_dir / "apps" / "api"
sys.path.insert(0, str(api_dir))

from apps.api.db.database import engine
from apps.api.models import Base
from apps.api.db.init_db import init_db


def migrate():
    """Run database migrations"""
    try:
        print("🔄 Starting database migration...")
        
        # Create all tables
        Base.metadata.create_all(bind=engine)
        print("✅ Database tables created successfully")
        
        # Initialize with default data
        init_db()
        print("✅ Database initialized successfully")
        
        return {"status": "success", "message": "Database migrated successfully"}
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        return {"status": "error", "message": str(e)}


if __name__ == "__main__":
    result = migrate()
    print(f"Migration result: {result}") 