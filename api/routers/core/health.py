"""
Health Check Router

System health and status monitoring
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime
import os
import psutil

from api.db.database import get_db

router = APIRouter(prefix="/health", tags=["Health"])

@router.get("/")
async def health_check():
    """Basic health check"""
    return {
        "status": "healthy",
        "service": "synteraiq-engine",
        "timestamp": datetime.utcnow().isoformat(),
        "version": os.getenv("APP_VERSION", "1.0.0")
    }

@router.get("/detailed")
async def detailed_health(db: Session = Depends(get_db)):
    """Detailed health check with system metrics"""
    
    # Check database
    db_status = "healthy"
    try:
        db.execute("SELECT 1")
        db_connected = True
    except Exception as e:
        db_status = "unhealthy"
        db_connected = False
    
    # System metrics
    cpu_percent = psutil.cpu_percent(interval=1)
    memory = psutil.virtual_memory()
    
    return {
        "status": "healthy" if db_connected else "degraded",
        "timestamp": datetime.utcnow().isoformat(),
        "components": {
            "database": {
                "status": db_status,
                "connected": db_connected
            },
            "api": {
                "status": "healthy",
                "version": os.getenv("APP_VERSION", "1.0.0")
            }
        },
        "metrics": {
            "cpu_usage_percent": cpu_percent,
            "memory_usage_percent": memory.percent,
            "memory_available_mb": memory.available / 1024 / 1024
        },
        "environment": os.getenv("ENVIRONMENT", "development")
    }

@router.get("/ready")
async def readiness_check(db: Session = Depends(get_db)):
    """Kubernetes readiness probe"""
    try:
        # Check database connection
        db.execute("SELECT 1")
        return {"ready": True}
    except Exception:
        return {"ready": False}, 503

@router.get("/live")
async def liveness_check():
    """Kubernetes liveness probe"""
    return {"alive": True}