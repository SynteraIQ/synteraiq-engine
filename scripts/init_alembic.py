#!/usr/bin/env python3
"""
Initialize Alembic for database migrations.
"""

import os
import subprocess
import sys

def init_alembic():
    """Initialize Alembic in the project."""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(project_root)
    
    # Check if alembic is installed
    try:
        import alembic
    except ImportError:
        print("Installing alembic...")
        subprocess.run([sys.executable, "-m", "pip", "install", "alembic"])
    
    # Initialize alembic
    if not os.path.exists("alembic.ini"):
        print("Initializing Alembic...")
        subprocess.run(["alembic", "init", "alembic"])
        print("✓ Alembic initialized")
        print("\nNext steps:")
        print("1. Update alembic.ini with your database URL")
        print("2. Update alembic/env.py to import your models")
        print("3. Run: alembic revision --autogenerate -m 'Initial migration'")
        print("4. Run: alembic upgrade head")
    else:
        print("Alembic is already initialized")

if __name__ == "__main__":
    init_alembic()