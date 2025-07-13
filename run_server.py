#!/usr/bin/env python3
"""
Startup script for Synteraiq Engine API
"""

import os
import sys
import uvicorn
from pathlib import Path

# Add the apps/api directory to Python path
current_dir = Path(__file__).parent
api_dir = current_dir / "apps" / "api"
sys.path.insert(0, str(api_dir))

# Change to the api directory
os.chdir(api_dir)

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=5001,
        reload=True,
        reload_dirs=[str(api_dir)]
    ) 