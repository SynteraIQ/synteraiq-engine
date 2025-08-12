#!/usr/bin/env python3
"""
Check for drift between SQLAlchemy entities and database schema.
Uses Alembic's built-in comparison to detect differences.
"""
import sys
import os
# Go up two levels from scripts/db/ to project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from sqlalchemy import create_engine
from alembic.runtime.migration import MigrationContext
from alembic.autogenerate import compare_metadata

# Import all entities to register them with Base
from core_platform.entities.core.base import Base
from core_platform.entities.core import *
from core_platform.entities.finance.capex import *
from core_platform.entities.core.workflow import *

# Get database URL from environment or default
DATABASE_URL = os.environ.get(
    "DATABASE_URL", 
    "postgresql://postgres:postgres@localhost:5432/synteraiq_engine"
)


def check_drift():
    """Check for differences between entities and database."""
    engine = create_engine(DATABASE_URL)
    
    with engine.connect() as conn:
        # Create migration context
        ctx = MigrationContext.configure(conn)
        
        # Compare current database with entity metadata
        diffs = compare_metadata(ctx, Base.metadata)
    
    if diffs:
        print("❌ Entity-database drift detected:")
        print("-" * 50)
        
        # Count types of changes
        add_tables = []
        remove_tables = []
        add_columns = []
        remove_columns = []
        add_indexes = []
        remove_indexes = []
        other_changes = []
        
        for diff in diffs:
            diff_type = diff[0] if diff else "unknown"
            
            if diff_type == "add_table":
                add_tables.append(diff[1].name)
            elif diff_type == "remove_table":
                remove_tables.append(diff[1].name)
            elif diff_type == "add_column":
                add_columns.append(f"{diff[2]}.{diff[3].name}")
            elif diff_type == "remove_column":
                remove_columns.append(f"{diff[2]}.{diff[3].name}")
            elif diff_type == "add_index":
                add_indexes.append(diff[1].name if hasattr(diff[1], 'name') else str(diff[1]))
            elif diff_type == "remove_index":
                remove_indexes.append(diff[1].name if hasattr(diff[1], 'name') else str(diff[1]))
            else:
                other_changes.append(str(diff))
        
        # Print summary
        if add_tables:
            print(f"\n📋 Missing tables in database ({len(add_tables)}):")
            for table in add_tables[:5]:  # Show first 5
                print(f"  + {table}")
            if len(add_tables) > 5:
                print(f"  ... and {len(add_tables) - 5} more")
        
        if remove_tables:
            print(f"\n🗑️  Extra tables in database ({len(remove_tables)}):")
            for table in remove_tables[:5]:
                print(f"  - {table}")
            if len(remove_tables) > 5:
                print(f"  ... and {len(remove_tables) - 5} more")
        
        if add_columns:
            print(f"\n📝 Missing columns in database ({len(add_columns)}):")
            for col in add_columns[:10]:  # Show first 10
                print(f"  + {col}")
            if len(add_columns) > 10:
                print(f"  ... and {len(add_columns) - 10} more")
        
        if remove_columns:
            print(f"\n🔍 Extra columns in database ({len(remove_columns)}):")
            for col in remove_columns[:10]:
                print(f"  - {col}")
            if len(remove_columns) > 10:
                print(f"  ... and {len(remove_columns) - 10} more")
        
        if add_indexes:
            print(f"\n🔗 Missing indexes ({len(add_indexes)}):")
            print(f"  {len(add_indexes)} indexes need to be added")
        
        if remove_indexes:
            print(f"\n🔓 Extra indexes ({len(remove_indexes)}):")
            print(f"  {len(remove_indexes)} indexes should be removed")
        
        if other_changes:
            print(f"\n⚙️  Other changes ({len(other_changes)}):")
            print(f"  {len(other_changes)} other differences (type changes, constraints, etc.)")
        
        print("\n" + "-" * 50)
        print("\n💡 Fix options:")
        print("  1. Generate migration: alembic revision --autogenerate -m 'fix drift'")
        print("  2. Update entities to match database")
        print("  3. Run with fresh database: task fresh")
        
        return False
    else:
        print("✅ Entities and database are in sync!")
        return True


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Check for drift between entities and database"
    )
    parser.add_argument(
        "--strict", 
        action="store_true",
        help="Exit with error code if drift detected"
    )
    parser.add_argument(
        "--quiet",
        action="store_true", 
        help="Only output if drift detected"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show all differences (not just summary)"
    )
    
    args = parser.parse_args()
    
    try:
        success = check_drift()
        
        if not success and args.strict:
            sys.exit(1)
            
    except Exception as e:
        print(f"❌ Error checking drift: {e}")
        if args.strict:
            sys.exit(1)


if __name__ == "__main__":
    main()