#!/usr/bin/env python3
"""
Startup script for Synteraiq Engine API with SQLite
"""

import os
import sys
import uvicorn
from pathlib import Path

# Set environment variables for SQLite
os.environ["DATABASE_URL"] = "sqlite:///./synteraiq_engine.db"
os.environ["JWT_SECRET_KEY"] = "dev-secret-key-change-in-production"
os.environ["SESSION_SECRET_KEY"] = "dev-session-secret-key-change-in-production"
os.environ["ENVIRONMENT"] = "development"

# Add the apps/api directory to Python path
current_dir = Path(__file__).parent
api_dir = current_dir / "apps" / "api"
sys.path.insert(0, str(api_dir))

# Change to the api directory
os.chdir(api_dir)

if __name__ == "__main__":
    print("Starting Synteraiq Engine API with SQLite...")
    print(f"API URL: http://localhost:5001")
    print(f"Health Check: http://localhost:5001/health")
    print("Press Ctrl+C to stop the server")
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=5001,
        reload=True,
        reload_dirs=[str(api_dir)]
    ) 