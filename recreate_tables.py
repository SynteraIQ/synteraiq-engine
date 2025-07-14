#!/usr/bin/env python3
"""
Script to drop and recreate database tables with only working models
"""
import sys
import os

# Add the apps/api directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'apps', 'api'))

from db.database import engine, drop_tables, create_tables
from apps.api.models import account, organization, user, assistant, capex, user_group, file_upload, example, enums

def main():
    print("Dropping all existing tables...")
    drop_tables()
    
    print("Creating tables for working models...")
    create_tables()
    
    print("Database tables recreated successfully!")
    print("Working models:")
    print("- account")
    print("- organization") 
    print("- user")
    print("- assistant")
    print("- capex")
    print("- user_group")
    print("- file_upload")
    print("- example")
    print("- enums")
    print("\nNote: workflow, approval_workflow, and conversation models are temporarily disabled due to circular import issues.")

if __name__ == "__main__":
    main() 