#!/usr/bin/env python3
"""
Database Migration Script for CapEx Proposals
Adds new fields: expected_roi, cost_details, attachments
"""

import os
import sys
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

def run_migration():
    """Run the database migration to add new fields to capex_proposals table"""
    
    # Database connection parameters
    DB_HOST = os.getenv('DB_HOST', 'localhost')
    DB_PORT = os.getenv('DB_PORT', '5432')
    DB_NAME = os.getenv('DB_NAME', 'synteraiq_engine')
    DB_USER = os.getenv('DB_USER', 'sudha')  # Changed from 'postgres' to 'sudha'
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')  # Empty password for local development
    
    try:
        # Connect to database
        print(f"Connecting to database {DB_NAME} on {DB_HOST}:{DB_PORT}...")
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        print("✅ Database connection successful")
        
        # Check if columns already exist
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'capex_proposals' 
            AND column_name IN ('expected_roi', 'cost_details', 'attachments')
        """)
        
        existing_columns = [row[0] for row in cursor.fetchall()]
        print(f"Existing columns: {existing_columns}")
        
        # Add expected_roi column if it doesn't exist
        if 'expected_roi' not in existing_columns:
            print("Adding expected_roi column...")
            cursor.execute("""
                ALTER TABLE capex_proposals 
                ADD COLUMN expected_roi NUMERIC(5, 2)
            """)
            print("✅ Added expected_roi column")
        else:
            print("✅ expected_roi column already exists")
        
        # Add cost_details column if it doesn't exist
        if 'cost_details' not in existing_columns:
            print("Adding cost_details column...")
            cursor.execute("""
                ALTER TABLE capex_proposals 
                ADD COLUMN cost_details JSON
            """)
            print("✅ Added cost_details column")
        else:
            print("✅ cost_details column already exists")
        
        # Add attachments column if it doesn't exist
        if 'attachments' not in existing_columns:
            print("Adding attachments column...")
            cursor.execute("""
                ALTER TABLE capex_proposals 
                ADD COLUMN attachments JSON
            """)
            print("✅ Added attachments column")
        else:
            print("✅ attachments column already exists")
        
        # Add comments
        print("Adding column comments...")
        cursor.execute("""
            COMMENT ON COLUMN capex_proposals.expected_roi IS 'Expected Return on Investment percentage'
        """)
        cursor.execute("""
            COMMENT ON COLUMN capex_proposals.cost_details IS 'Detailed cost breakdown in JSON format'
        """)
        cursor.execute("""
            COMMENT ON COLUMN capex_proposals.attachments IS 'File attachments metadata in JSON format'
        """)
        print("✅ Added column comments")
        
        # Verify the changes
        print("Verifying changes...")
        cursor.execute("""
            SELECT column_name, data_type, is_nullable 
            FROM information_schema.columns 
            WHERE table_name = 'capex_proposals' 
            AND column_name IN ('expected_roi', 'cost_details', 'attachments')
            ORDER BY column_name
        """)
        
        columns = cursor.fetchall()
        print("✅ Migration completed successfully!")
        print("New columns:")
        for column in columns:
            print(f"  - {column[0]}: {column[1]} (nullable: {column[2]})")
        
        cursor.close()
        conn.close()
        
    except Exception as e:
        print(f"❌ Migration failed: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    print("🚀 Starting CapEx Proposals Migration")
    print("=" * 50)
    run_migration()
    print("=" * 50)
    print("🎉 Migration completed successfully!") 