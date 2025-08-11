#!/usr/bin/env python3
"""
Validate that database migrations match entity definitions.
Run this as part of CI/CD to catch mismatches early.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy import create_engine, inspect, MetaData
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable
import difflib
from typing import Dict, List, Set
import logging

# Import all entities to register them
from core_platform.entities.core.base import Base
from core_platform.entities.core import *
from core_platform.entities.finance.capex import *
from core_platform.entities.core.workflow import *

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def get_entity_columns(entity_class) -> Dict[str, str]:
    """Extract column definitions from an entity class."""
    columns = {}
    for name, column in entity_class.__table__.columns.items():
        col_type = str(column.type)
        nullable = "NULL" if column.nullable else "NOT NULL"
        default = f"DEFAULT {column.default.arg}" if column.default else ""
        columns[name] = f"{col_type} {nullable} {default}".strip()
    return columns


def get_database_columns(engine, table_name) -> Dict[str, str]:
    """Extract column definitions from the actual database."""
    inspector = inspect(engine)
    columns = {}
    
    if not inspector.has_table(table_name):
        return columns
    
    for col in inspector.get_columns(table_name):
        col_type = str(col['type'])
        nullable = "NULL" if col['nullable'] else "NOT NULL"
        default = f"DEFAULT {col['default']}" if col.get('default') else ""
        columns[col['name']] = f"{col_type} {nullable} {default}".strip()
    
    return columns


def validate_table(entity_class, engine) -> List[str]:
    """Validate that a table matches its entity definition."""
    errors = []
    table_name = entity_class.__tablename__
    
    entity_cols = get_entity_columns(entity_class)
    db_cols = get_database_columns(engine, table_name)
    
    if not db_cols:
        errors.append(f"❌ Table '{table_name}' does not exist in database")
        return errors
    
    # Check for missing columns in database
    missing_in_db = set(entity_cols.keys()) - set(db_cols.keys())
    if missing_in_db:
        errors.append(f"❌ Table '{table_name}' missing columns in DB: {missing_in_db}")
    
    # Check for extra columns in database
    extra_in_db = set(db_cols.keys()) - set(entity_cols.keys())
    if extra_in_db:
        errors.append(f"❌ Table '{table_name}' has extra columns in DB: {extra_in_db}")
    
    # Check column type mismatches
    common_cols = set(entity_cols.keys()) & set(db_cols.keys())
    for col in common_cols:
        entity_def = entity_cols[col]
        db_def = db_cols[col]
        
        # Normalize type names for comparison
        entity_type = entity_def.split()[0].upper()
        db_type = db_def.split()[0].upper()
        
        # Common equivalences
        equivalences = {
            ('VARCHAR', 'CHARACTER VARYING'),
            ('BOOLEAN', 'BOOL'),
            ('DECIMAL', 'NUMERIC'),
            ('TEXT', 'TEXT'),
            ('UUID', 'UUID'),
            ('TIMESTAMP WITH TIME ZONE', 'TIMESTAMP WITH TIME ZONE'),
            ('JSONB', 'JSONB'),
        }
        
        types_match = False
        for e1, e2 in equivalences:
            if (entity_type.startswith(e1) and db_type.startswith(e2)) or \
               (entity_type.startswith(e2) and db_type.startswith(e1)):
                types_match = True
                break
        
        if not types_match and entity_type != db_type:
            if not (entity_type.startswith(db_type) or db_type.startswith(entity_type)):
                errors.append(f"❌ Table '{table_name}' column '{col}' type mismatch: Entity={entity_type} DB={db_type}")
    
    return errors


def validate_all_entities():
    """Validate all registered entities against the database."""
    # Use in-memory SQLite for testing the entity definitions
    test_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(test_engine)
    
    # Connect to the actual database
    db_url = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/synteraiq_engine")
    db_engine = create_engine(db_url)
    
    all_errors = []
    entity_classes = Base.__subclasses__()
    
    print(f"\n🔍 Validating {len(entity_classes)} entities against database schema...\n")
    
    for entity_class in entity_classes:
        if hasattr(entity_class, '__tablename__'):
            errors = validate_table(entity_class, db_engine)
            if errors:
                all_errors.extend(errors)
            else:
                print(f"✅ {entity_class.__tablename__}: OK")
    
    if all_errors:
        print("\n❌ VALIDATION FAILED:")
        for error in all_errors:
            print(f"  {error}")
        return False
    else:
        print("\n✅ All entities match database schema!")
        return True


def generate_migration_from_entities():
    """Generate SQL migrations from entity definitions."""
    print("\n📝 Generating CREATE TABLE statements from entities:\n")
    
    # Create in-memory engine to get DDL
    engine = create_engine("postgresql://user:pass@localhost/db", strategy='mock', executor=lambda sql, *_: None)
    
    for table in Base.metadata.sorted_tables:
        print(f"-- Table: {table.name}")
        print(CreateTable(table).compile(engine))
        print()


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Validate migrations against entities")
    parser.add_argument("--generate", action="store_true", help="Generate SQL from entities")
    parser.add_argument("--validate", action="store_true", help="Validate against database")
    parser.add_argument("--strict", action="store_true", help="Exit with error on validation failure")
    
    args = parser.parse_args()
    
    if args.generate:
        generate_migration_from_entities()
    
    if args.validate or (not args.generate):
        success = validate_all_entities()
        if not success and args.strict:
            sys.exit(1)