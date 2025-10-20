#!/usr/bin/env python3
"""
Fix Alembic migration issue by updating the database version to the correct head.
"""
import sys
import os
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import create_engine, text

# Get database URL
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/synteraiq_engine")

print(f"Connecting to database...")
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # Check current version
    result = conn.execute(text("SELECT version_num FROM alembic_version"))
    current_version = result.scalar()
    print(f"Current version in database: {current_version}")
    
    # The correct head is 8758229a1875 (from alembic heads output)
    correct_head = "8758229a1875"
    
    if current_version != correct_head:
        print(f"\nUpdating alembic_version to: {correct_head}")
        conn.execute(text("UPDATE alembic_version SET version_num = :version"),{"version": correct_head})
        conn.commit()
        print("✅ Database version updated successfully!")
    else:
        print("✅ Database is already at the correct version")

print("\nYou can now run: alembic revision --autogenerate -m 'Add notifications table'")

