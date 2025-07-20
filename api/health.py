#!/usr/bin/env python3
"""
Health check endpoint for Vercel
"""

import os
import sys
from pathlib import Path

# Add the apps/api directory to Python path
current_dir = Path(__file__).parent.parent
api_dir = current_dir / "apps" / "api"
sys.path.insert(0, str(api_dir))

from fastapi import APIRouter
from apps.api.db.database import get_db

router = APIRouter()


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Test database connection
        db = next(get_db())
        db.execute("SELECT 1")
        
        return {
            "status": "healthy",
            "database": "connected",
            "environment": os.getenv("ENVIRONMENT", "development"),
            "version": "1.0.0"
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
            "environment": os.getenv("ENVIRONMENT", "development")
        }


@router.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "Synteraiq Engine API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    } 