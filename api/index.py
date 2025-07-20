#!/usr/bin/env python3
"""
Vercel-compatible FastAPI entry point for Synteraiq Engine
"""

import os
import sys
from pathlib import Path

# Add the apps/api directory to Python path
current_dir = Path(__file__).parent.parent
api_dir = current_dir / "apps" / "api"
sys.path.insert(0, str(api_dir))

# Import FastAPI app and health router
from apps.api.main import app
from api.health import router as health_router

# Add health check routes
app.include_router(health_router, tags=["health"])

# For Vercel serverless deployment
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port) 