#!/usr/bin/env python3
"""Simple server startup script"""
import sys

import uvicorn

# Force Python to find our modules
sys.path.insert(0, ".")

# Import after path setup
from api.main import app

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=5001, log_level="info")
