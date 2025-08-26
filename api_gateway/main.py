"""
SynteraIQ API Gateway - Production Main
"""

import logging
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Routers
from api_gateway.routers.core.account import router as account_router
from api_gateway.routers.core.auth import router as auth_router
from api_gateway.routers.core.workspace import router as workspace_router
from api_gateway.routers.core.user import router as user_router
from api_gateway.routers.core.role import router as role_router
# Finance routers
from api_gateway.routers.finance.capex import capex_router

# Workflow routers  
from api_gateway.routers.workflow.execution import router as workflow_execution_router
from api_gateway.routers.workflow.definition import router as workflow_definition_router
from api_gateway.routers.workflow.approval import router as workflow_approval_router

# Other routers
from api_gateway.routers.analytics import router as analytics_router
from api_gateway.routers.chat import router as chat_router
from api_gateway.routers.health import router as health_router

from core_platform.config import settings


# ----------------------------------------------------------------------------
# Lifespan handler for startup/shutdown events
# ----------------------------------------------------------------------------
async def run_migrations():
    """Run database migrations on application startup."""
    try:
        logger.info("=" * 60)
        logger.info("🚀 STARTING DATABASE MIGRATION CHECK")
        logger.info("=" * 60)

        # Set database URL from environment or config
        env = os.environ.copy()
        if not env.get("DATABASE_URL"):
            db_url = getattr(settings, 'DATABASE_URL',
                           "postgresql://postgres:postgres@localhost:5432/synteraiq_engine")
            env["DATABASE_URL"] = str(db_url)
            logger.info(f"📊 Using database: {db_url}")

        # Find alembic executable
        project_root = Path(__file__).parent.parent
        venv_alembic = project_root / "venv" / "bin" / "alembic"

        if venv_alembic.exists():
            alembic_cmd = str(venv_alembic)
            logger.info(f"✅ Found alembic in venv: {alembic_cmd}")
        else:
            alembic_cmd = "alembic"
            logger.info("⚠️  Using system alembic")

        # Check current migration status
        logger.info("🔍 Checking current migration status...")
        result = subprocess.run(
            [alembic_cmd, "current"],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(project_root)
        )

        if result.returncode == 0:
            logger.info(f"📍 Current migration: {result.stdout.strip()}")
        else:
            logger.warning(f"⚠️  Could not check current migration: {result.stderr}")

        # Run migrations
        logger.info("🔄 Running migrations (alembic upgrade head)...")
        result = subprocess.run(
            [alembic_cmd, "upgrade", "head"],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(project_root)
        )

        if result.returncode == 0:
            logger.info("✅ Database migrations completed successfully!")
            if result.stdout and result.stdout.strip():
                for line in result.stdout.strip().split('\n'):
                    if line.strip():
                        logger.info(f"  📝 {line}")
        else:
            logger.error(f"❌ Migration failed with return code {result.returncode}")
            logger.error(f"❌ Error output: {result.stderr}")
            # Don't crash the app - let it start for debugging
            logger.warning("⚠️  Continuing without migrations for debugging...")

        logger.info("=" * 60)

    except Exception as e:
        logger.error(f"❌ Exception during migration: {e}")
        logger.exception("Full traceback:")
        # Don't crash the app - let it start for debugging
        logger.warning("⚠️  Continuing without migrations for debugging...")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle application startup and shutdown."""
    logger.info("=" * 60)
    logger.info("🚀 STARTING SYNTERAIQ API GATEWAY")
    logger.info("=" * 60)

    # Run database migrations on startup
    await run_migrations()

    logger.info("✅ API Gateway startup complete")
    logger.info("=" * 60)

    yield

    logger.info("=" * 60)
    logger.info("👋 Shutting down SynteraIQ API Gateway...")
    logger.info("=" * 60)


# ----------------------------------------------------------------------------
# FastAPI app
# ----------------------------------------------------------------------------
app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="SynteraIQ Enterprise Platform API",
    lifespan=lifespan  # Add lifespan handler
)

# ----------------------------------------------------------------------------
# Middleware (production)
# ----------------------------------------------------------------------------
# CORS: Only add if enabled (disable when nginx handles CORS)
if getattr(settings, "ENABLE_CORS_MIDDLEWARE", True):
    logger.info("CORS middleware enabled in application")
    allow_origins = getattr(settings, "CORS_ALLOW_ORIGINS", []) or []
    # Handle string values from .env file - they come as JSON strings
    if isinstance(allow_origins, str):
        import json
        try:
            allow_origins = json.loads(allow_origins)
        except:
            allow_origins = ["*"]
    if not allow_origins:
        allow_origins = ["*"]
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With", "Accept", "Accept-Language", "Content-Language"],
        expose_headers=["X-Request-ID", "X-Response-Time"],
        max_age=600,
    )
else:
    logger.info("CORS middleware disabled - expecting nginx/proxy to handle CORS")

# Trusted hosts (set settings.TRUSTED_HOSTS = ["api.synteraiq.com", "*.synteraiq.com"] in prod)
trusted_hosts = getattr(settings, "TRUSTED_HOSTS", ["*"])
# Handle string values from .env file - they come as JSON strings
if isinstance(trusted_hosts, str):
    import json
    try:
        trusted_hosts = json.loads(trusted_hosts)
    except:
        trusted_hosts = ["*"]
if not trusted_hosts:
    trusted_hosts = ["*"]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)

# HTTPS redirect - disabled for development
# Only enable in production with ENABLE_HTTPS_REDIRECT=true (not "false")
enable_https = getattr(settings, "ENABLE_HTTPS_REDIRECT", False)
# Handle string values from .env file properly
if isinstance(enable_https, str):
    enable_https = enable_https.lower() == "true"
if enable_https:
    app.add_middleware(HTTPSRedirectMiddleware)


# ----------------------------------------------------------------------------
# Request Pipeline Middleware
# ----------------------------------------------------------------------------
from api_gateway.middleware.request_pipeline import RequestPipelineMiddleware, PerformanceMiddleware

# Add request pipeline for logging and tracing
app.add_middleware(
    RequestPipelineMiddleware,
    exclude_paths=["/docs", "/openapi.json", "/redoc", "/", "/health"]
)

# Add performance monitoring
app.add_middleware(
    PerformanceMiddleware,
    slow_request_threshold_ms=1000
)

# ----------------------------------------------------------------------------
# Security headers (lightweight)
# ----------------------------------------------------------------------------
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=()")
    return response


# ----------------------------------------------------------------------------
# Exception handlers
# ----------------------------------------------------------------------------
from api_gateway.exceptions.handlers import register_exception_handlers

# Register centralized exception handlers
register_exception_handlers(app)


# ----------------------------------------------------------------------------
# Base endpoints
# ----------------------------------------------------------------------------
@app.get("/")
async def root():
    return {
        "message": "Welcome to SynteraIQ API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/v1/health"
    }


# ----------------------------------------------------------------------------
# Routers
# ----------------------------------------------------------------------------
app.include_router(health_router,     prefix=settings.API_V1_STR)
app.include_router(auth_router,       prefix=settings.API_V1_STR)
app.include_router(account_router,    prefix=f"{settings.API_V1_STR}/core")
app.include_router(workspace_router,  prefix=f"{settings.API_V1_STR}/core")
app.include_router(user_router,       prefix=f"{settings.API_V1_STR}/core")
app.include_router(role_router,       prefix=f"{settings.API_V1_STR}/core")
# Finance routers
app.include_router(capex_router,      prefix=f"{settings.API_V1_STR}/finance", tags=["CapEx"])

# Workflow routers
app.include_router(workflow_execution_router,  prefix=settings.API_V1_STR, tags=["Workflow Execution"])
app.include_router(workflow_definition_router, prefix=settings.API_V1_STR, tags=["Workflow Definition"])
app.include_router(workflow_approval_router,   prefix=settings.API_V1_STR, tags=["Workflow Approval"])

# Other routers
app.include_router(analytics_router,  prefix=settings.API_V1_STR, tags=["Analytics"])
app.include_router(chat_router,       prefix=settings.API_V1_STR, tags=["Chat"])


# ----------------------------------------------------------------------------
# Entrypoint (local run; in prod use uvicorn/gunicorn to load `app`)
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api_gateway.main:app", host="0.0.0.0", port=8000)
