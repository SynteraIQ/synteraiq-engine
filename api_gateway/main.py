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

# Settings removed - reading directly from environment


# ----------------------------------------------------------------------------
# Lifespan handler for startup/shutdown events
# ----------------------------------------------------------------------------
async def run_migrations():
    """Run database migrations on application startup."""
    try:
        logger.info("=" * 60)
        logger.info("🚀 STARTING DATABASE MIGRATION CHECK")
        logger.info("=" * 60)

        # Set database URL from environment
        env = os.environ.copy()
        if not env.get("DATABASE_URL"):
            db_url = "postgresql://postgres:postgres@localhost:5432/synteraiq_engine"
            env["DATABASE_URL"] = db_url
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
# Read project name from environment or use default
PROJECT_NAME = os.getenv("PROJECT_NAME", "SynteraIQ")
API_VERSION = os.getenv("API_VERSION", "1.0.0")

app = FastAPI(
    title=PROJECT_NAME,
    version=API_VERSION,
    description="SynteraIQ Enterprise Platform API",
    lifespan=lifespan  # Add lifespan handler
)

# ----------------------------------------------------------------------------
# Middleware (production)
# ----------------------------------------------------------------------------
# CORS: Only add if enabled (disable when nginx handles CORS)
# Skip config.py - read directly from environment
enable_cors = os.getenv("ENABLE_CORS_MIDDLEWARE", "false").lower() == "true"

if enable_cors:
    logger.info("CORS middleware enabled in application")
    # Read CORS origins directly from environment
    cors_origins_str = os.getenv("CORS_ALLOW_ORIGINS", '["http://localhost:3000"]')
    try:
        import json
        allow_origins = json.loads(cors_origins_str)
        logger.info(f"CORS origins loaded: {allow_origins}")
    except:
        allow_origins = ["*"]
        logger.warning(f"Failed to parse CORS_ALLOW_ORIGINS, using wildcard: {cors_origins_str}")
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With", "Accept", "Accept-Language", "Content-Language"],
        expose_headers=["X-Request-ID", "X-Response-Time"],
        max_age=600,
    )
    logger.info(f"CORS middleware configured with origins: {allow_origins}")
else:
    logger.info("CORS middleware disabled - expecting nginx/proxy to handle CORS")

# Trusted hosts - read directly from environment
trusted_hosts_str = os.getenv("TRUSTED_HOSTS", '["*"]')
try:
    import json
    trusted_hosts = json.loads(trusted_hosts_str)
    # Convert wildcard patterns for TrustedHostMiddleware
    # FastAPI's TrustedHostMiddleware uses fnmatch which supports * wildcards
    logger.info(f"Trusted hosts loaded: {trusted_hosts}")
except:
    trusted_hosts = ["*"]
    logger.warning(f"Failed to parse TRUSTED_HOSTS, using wildcard: {trusted_hosts_str}")

# Only add TrustedHostMiddleware if not using wildcard (for security)
# Wildcard ["*"] means accept all hosts (less secure but avoids issues)
if trusted_hosts != ["*"]:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)
    logger.info(f"TrustedHostMiddleware enabled with hosts: {trusted_hosts}")
else:
    logger.warning("TrustedHostMiddleware disabled - accepting all hosts (less secure)")

# HTTPS redirect - read directly from environment
enable_https = os.getenv("ENABLE_HTTPS_REDIRECT", "false").lower() == "true"
if enable_https:
    app.add_middleware(HTTPSRedirectMiddleware)
    logger.info("HTTPS redirect middleware enabled")
else:
    logger.info("HTTPS redirect middleware disabled")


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
# API prefix from environment or default
API_V1_STR = os.getenv("API_V1_STR", "/api/v1")

app.include_router(health_router,     prefix=API_V1_STR)
app.include_router(auth_router,       prefix=API_V1_STR)
app.include_router(account_router,    prefix=f"{API_V1_STR}/core")
app.include_router(workspace_router,  prefix=f"{API_V1_STR}/core")
app.include_router(user_router,       prefix=f"{API_V1_STR}/core")
app.include_router(role_router,       prefix=f"{API_V1_STR}/core")
# Finance routers
app.include_router(capex_router,      prefix=f"{API_V1_STR}/finance", tags=["CapEx"])

# Workflow routers
app.include_router(workflow_execution_router,  prefix=API_V1_STR, tags=["Workflow Execution"])
app.include_router(workflow_definition_router, prefix=API_V1_STR, tags=["Workflow Definition"])
app.include_router(workflow_approval_router,   prefix=API_V1_STR, tags=["Workflow Approval"])

# Other routers
app.include_router(analytics_router,  prefix=API_V1_STR, tags=["Analytics"])
app.include_router(chat_router,       prefix=API_V1_STR, tags=["Chat"])


# ----------------------------------------------------------------------------
# Entrypoint (local run; in prod use uvicorn/gunicorn to load `app`)
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api_gateway.main:app", host="0.0.0.0", port=8000)
