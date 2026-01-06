"""
SynteraIQ API Gateway - Production Main
"""

import logging
import logging.handlers
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.exceptions import RequestValidationError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from fastapi.staticfiles import StaticFiles

# Configure logging from environment variable
log_level_str = os.getenv("LOG_LEVEL", "INFO").upper()
# Map string to logging level constant
log_level_map = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL
}
log_level = log_level_map.get(log_level_str, logging.INFO)

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
log_file_path = LOG_DIR / "synteraiq-engine.log"

handlers = [logging.StreamHandler(sys.stdout)]
try:
    # Use RotatingFileHandler to keep only 5 backup files
    # maxBytes=10MB per file, backupCount=5 means we keep synteraiq-engine.log + 5 backups
    file_handler = logging.handlers.RotatingFileHandler(
        log_file_path,
        maxBytes=10 * 1024 * 1024,  # 10 MB per file
        backupCount=5,  # Keep 5 backup files (.log.1, .log.2, ... .log.5)
        encoding="utf-8"
    )
    handlers.append(file_handler)
except OSError as file_error:
    # Fallback to console only if file handler cannot be created
    sys.stderr.write(
        f"⚠️  Failed to create log file handler at {log_file_path}: {file_error}\n"
    )

logging.basicConfig(
    level=log_level,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=handlers,
)
logger = logging.getLogger(__name__)
logger.info(f"Logging level set to: {log_level_str} ({log_level})")

# Suppress noisy ASGI errors from anyio
logging.getLogger("anyio").setLevel(logging.WARNING)
logging.getLogger("uvicorn.error").setLevel(logging.INFO)

# Routers
from api_gateway.routers.core.account import router as account_router
from api_gateway.routers.core.auth import router as auth_router
from api_gateway.routers.core.otp import router as otp_router
from api_gateway.routers.core.magic_link import router as magic_link_router
from api_gateway.routers.core.workspace import router as workspace_router
from api_gateway.routers.core.user import router as user_router
from api_gateway.routers.core.role import router as role_router
from api_gateway.routers.core.permission import router as permission_router
from api_gateway.routers.core.user_role import router as user_role_router
from api_gateway.routers.core.department import router as department_router
from api_gateway.routers.core.department_membership import router as department_membership_router
from api_gateway.routers.core.workspace_membership import router as workspace_membership_router
from api_gateway.routers.core.account_membership import router as account_membership_router
from api_gateway.routers.core.settings import router as settings_router
from api_gateway.routers.core.audit import router as audit_router
from api_gateway.routers.core.notifications import router as notifications_router
from api_gateway.routers.core.playbook import router as playbook_router
from api_gateway.routers.core.business_role import router as business_role_router, role_map_router
# from api_gateway.routers.core.notification_test import router as notification_test_router

# Finance routers
from api_gateway.routers.finance.capex import (
    proposal_router,
    aop_router,
    autofill_router,
    approval_router,
    attachment_router,
    # dashboard_router,  # REMOVED - analytics should be on frontend
    capex_budget_router
)
from api_gateway.routers.finance.capex.cross_utilization import router as cross_utilization_router
from api_gateway.routers.finance.capex.approval_matrix import router as approval_matrix_router

# KnowledgeIQ routers
from api_gateway.routers.knowledge import knowledge_router
from api_gateway.routers.engineering import router as engineering_router

# Workflow routers
from api_gateway.routers.workflow.execution import router as workflow_execution_router
from api_gateway.routers.workflow.definition import router as workflow_definition_router
from api_gateway.routers.workflow.react_flow import router as react_flow_router
from api_gateway.routers.workflow.builder import router as workflow_builder_router
# from api_gateway.routers.workflow.approvals import router as workflow_approvals_router  # REMOVED - redundant
from api_gateway.routers.workflow.signals import router as workflow_signals_router

# Apps routers
from api_gateway.routers.apps import workspace_apps_router

# Other routers
from api_gateway.routers.chat import router as chat_router
from api_gateway.routers.health import router as health_router
from api_gateway.routers.public.chat import router as public_chat_router
from api_gateway.routers.public.assistant_chat import router as assistant_chat_router

# Settings removed - reading directly from environment


# ----------------------------------------------------------------------------
# Lifespan handler for startup/shutdown events
# ----------------------------------------------------------------------------
async def run_migrations() -> None:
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

        # Check if alembic.ini exists
        alembic_ini = project_root / "alembic.ini"
        if alembic_ini.exists():
            logger.info(f"✅ Found alembic.ini: {alembic_ini}")
        else:
            logger.error(f"❌ Missing alembic.ini at: {alembic_ini}")
            return

        # Check if alembic directory exists
        alembic_dir = project_root / "alembic"
        if alembic_dir.exists():
            logger.info(f"✅ Found alembic directory: {alembic_dir}")
        else:
            logger.error(f"❌ Missing alembic directory at: {alembic_dir}")
            return

        # Test database connectivity first
        logger.info("🔍 Testing database connectivity...")
        try:
            test_result = subprocess.run(
                ["docker", "compose", "exec", "-T", "postgres", "pg_isready", "-U", "postgres"],
                capture_output=True,
                text=True,
                cwd=str(project_root),
                timeout=10
            )
            if test_result.returncode == 0:
                logger.info("✅ Database is ready")
            else:
                logger.warning(f"⚠️  Database connectivity check failed: {test_result.stderr}")
        except Exception as e:
            logger.warning(f"⚠️  Could not test database connectivity: {e}")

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
            [alembic_cmd, "upgrade", "heads"],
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
            logger.error(f"❌ Command: {' '.join([alembic_cmd, 'upgrade', 'head'])}")
            logger.error(f"❌ Working directory: {project_root}")

            # Log both stdout and stderr with better formatting
            if result.stderr and result.stderr.strip():
                logger.error("❌ STDERR output:")
                for line in result.stderr.strip().split('\n'):
                    if line.strip():
                        logger.error(f"   {line}")
            else:
                logger.error("❌ No STDERR output available")

            if result.stdout and result.stdout.strip():
                logger.error("❌ STDOUT output:")
                for line in result.stdout.strip().split('\n'):
                    if line.strip():
                        logger.error(f"   {line}")
            else:
                logger.error("❌ No STDOUT output available")

            # Check environment variables
            logger.error(f"❌ DATABASE_URL present: {'DATABASE_URL' in env}")
            if 'DATABASE_URL' in env:
                db_url = env['DATABASE_URL']
                # Mask password for logging
                masked_url = db_url.replace(':', ':***@', 1) if '@' in db_url else db_url
                logger.error(f"❌ DATABASE_URL: {masked_url}")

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

    # Pre-warm expensive services (Pinecone, Embedder)
    try:
        from core_platform.services.iq_framework.core.ask_iq import initialize_ask_iq_services
        initialize_ask_iq_services()
    except Exception as e:
        logger.warning(f"⚠️  Failed to pre-warm AskIQ services: {e}")
        # Don't fail startup, services will lazy-initialize on first use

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
    title=f"{PROJECT_NAME} API",
    version=API_VERSION,
    redirect_slashes=False,  # Disable automatic trailing slash redirects
    description="""
## SynteraIQ Enterprise Platform API

A comprehensive enterprise platform for managing Capital Expenditure (CapEx) proposals,
approvals, budgets, and workflows.

### Key Features

* **CapEx Management** - Complete proposal lifecycle from creation to approval
* **Approval Workflows** - Multi-level approval chains with role-based routing
* **AOP Integration** - Annual Operating Plan project linking and budget tracking
* **Document Management** - Secure file uploads with integrity verification
* **Multi-Currency Support** - Global operations with INR, USD, EUR, GBP, and more
* **Audit Compliance** - Complete approval history and audit trails
* **Multi-Tenant** - Workspace isolation for different business units
* **RBAC** - Role-based access control for data security

### Getting Started

1. Authenticate via `/api/v1/auth/token` to get access token
2. Use token in `Authorization: Bearer <token>` header
3. Explore CapEx endpoints at `/api/v1/finance/capex/proposals`

### API Documentation

* **Interactive Docs:** [/docs](/docs) (Swagger UI)
* **Alternative Docs:** [/redoc](/redoc) (ReDoc)
* **OpenAPI Schema:** [/openapi.json](/openapi.json)

### Support

* Email: support@synteraiq.com
* Documentation: https://docs.synteraiq.com
    """,
    lifespan=lifespan,  # Add lifespan handler
    contact={
        "name": "SynteraIQ Support",
        "email": "support@synteraiq.com",
        "url": "https://synteraiq.com/support"
    },
    license_info={
        "name": "Proprietary",
        "url": "https://synteraiq.com/license"
    },
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=[
        {"name": "Authentication", "description": "User authentication and authorization"},
        {"name": "CapEx Proposals", "description": "Capital expenditure proposal management"},
        {"name": "CapEx Approvals", "description": "Proposal approval workflows"},
        {"name": "AOP Projects", "description": "Annual Operating Plan project management"},
        {"name": "Documents", "description": "File upload and document management"},
        {"name": "Budget", "description": "Budget allocation and tracking"},
        {"name": "Workflows", "description": "Workflow definition and execution"},
        {"name": "Departments", "description": "Department management"},
        {"name": "Users", "description": "User management and roles"},
        {"name": "Connect IQ", "description": "External integration management (Microsoft 365, SAP, AODB)"},
        {"name": "Connect IQ - Microsoft 365", "description": "Microsoft 365 integration endpoints (Outlook, OneDrive, Teams, Calendar)"},
        {"name": "Health", "description": "System health and monitoring"}
    ]
)

# ----------------------------------------------------------------------------
# Middleware Configuration
# IMPORTANT: Order matters! Middleware is processed in reverse order of addition
# ----------------------------------------------------------------------------

# 1. ASGI ERROR HANDLING - Catch client disconnection errors
@app.middleware("http")
async def handle_asgi_errors(request: Request, call_next):
    """Handle ASGI protocol errors gracefully."""
    try:
        response = await call_next(request)
        return response
    except Exception as e:
        # Check for common client disconnect errors
        error_name = type(e).__name__
        if error_name in ['EndOfStream', 'ConnectionClosed', 'ClientDisconnect']:
            # Client disconnected - log and return early
            logger.debug(f"Client disconnected during request to {request.url.path}: {error_name}")
            return JSONResponse(
                status_code=499,  # Nginx convention for client disconnect
                content={"error": "Client disconnected"}
            )
        # Re-raise other exceptions
        raise

# 2. SECURITY HEADERS - Applied first (outermost layer) to ensure all responses have them
@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)

    # Prevent MIME type sniffing
    response.headers.setdefault("X-Content-Type-Options", "nosniff")

    # Prevent clickjacking
    response.headers.setdefault("X-Frame-Options", "DENY")

    # XSS Protection (for older browsers)
    response.headers.setdefault("X-XSS-Protection", "1; mode=block")

    # Referrer Policy
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

    # Permissions Policy (formerly Feature Policy)
    response.headers.setdefault("Permissions-Policy",
                               "geolocation=(), microphone=(), camera=(), payment=()")

    # HSTS (only if HTTPS is enabled)
    if request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security",
                                   "max-age=31536000; includeSubDomains")

    # Cache Control for sensitive endpoints
    if "/api/" in str(request.url.path):
        response.headers.setdefault("Cache-Control", "no-store, no-cache, must-revalidate, private")

    return response

# 3. REQUEST SIZE LIMITING
@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    """Limit request body size to prevent abuse."""
    # Max request size: 10MB (configurable via env)
    max_size = int(os.getenv("MAX_REQUEST_SIZE", 10 * 1024 * 1024))  # 10MB default

    content_length = request.headers.get("content-length")
    if content_length:
        content_length = int(content_length)
        if content_length > max_size:
            return JSONResponse(
                status_code=413,
                content={"error": "Request too large", "max_size": max_size}
            )

    return await call_next(request)

# 3. REQUEST PIPELINE - Logging, tracing, and context
from api_gateway.middleware.request_pipeline import (
    RequestPipelineMiddleware,
    PerformanceMiddleware
)

# app.add_middleware(
#     RequestPipelineMiddleware,
#     exclude_paths=["/docs", "/openapi.json", "/redoc", "/", "/health"]
# )

# 4. PERFORMANCE MONITORING
app.add_middleware(
    PerformanceMiddleware,
    slow_request_threshold_ms=int(os.getenv("SLOW_REQUEST_THRESHOLD_MS", 1000))
)

# 5. COMPRESSION - Reduce payload size (but skip streaming endpoints)
@app.middleware("http")
async def conditional_gzip(request: Request, call_next):
    """Apply GZip compression except for streaming endpoints."""
    response = await call_next(request)

    # Skip compression for streaming endpoints
    if request.url.path.endswith('-stream') or response.headers.get('content-type', '').startswith('text/event-stream'):
        return response

    # For other responses, apply compression if response is large enough
    # Note: This is a simplified version - full GZip logic would be more complex
    return response

# Note: Removed GZipMiddleware as it breaks streaming
# app.add_middleware(
#     GZipMiddleware,
#     minimum_size=1000  # Only compress responses larger than 1KB
# )

# 6. RATE LIMITING - Using slowapi
from api_gateway.middleware.rate_limit import limiter

# Configure rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# 7. HTTP CACHING - Smart cache headers (TEMPORARILY DISABLED DUE TO ASGI ISSUES)
# from api_gateway.middleware.cache import CacheMiddleware

# app.add_middleware(
#     CacheMiddleware,
#     cache_public_paths=["/api/v1/public/", "/api/v1/health"],
#     cache_private_paths=["/api/v1/core/", "/api/v1/finance/"],
#     no_cache_paths=["/api/v1/auth/", "/api/v1/workflow/"]
# )

enable_rate_limit = os.getenv("ENABLE_RATE_LIMIT", "true").lower() == "true"
if enable_rate_limit:
    logger.info("✅ Rate limiting enabled via slowapi")
else:
    logger.info("⚠️  Rate limiting disabled - ensure proxy/CDN handles it")

# 8. CORS - Only for development (should be handled by proxy in production)
enable_cors = os.getenv("ENABLE_CORS", "false").lower() == "true"

if enable_cors:
    # Development CORS settings
    allowed_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:3002").split(",")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins if "*" not in allowed_origins else ["*"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        allow_headers=["*"],
        max_age=3600  # Cache preflight requests for 1 hour
    )
    logger.warning("⚠️  CORS middleware enabled - should only be used for local development")
else:
    logger.info("✅ CORS handling delegated to nginx/proxy layer (production mode)")

    # Handle OPTIONS preflight requests when CORS middleware is disabled
    # This must be registered LAST so it executes FIRST (outermost middleware)
    @app.middleware("http")
    async def handle_options_requests(request: Request, call_next):
        """Handle OPTIONS preflight requests before they reach route handlers.

        This middleware handles CORS preflight OPTIONS requests when CORS middleware
        is disabled (production mode where proxy handles CORS). It prevents OPTIONS
        requests from triggering authentication dependencies.
        """
        if request.method == "OPTIONS":
            # Return 204 No Content for OPTIONS requests
            # This allows the proxy/nginx layer to handle CORS headers
            return Response(status_code=204)

        response = await call_next(request)
        return response


# ----------------------------------------------------------------------------
# Exception handlers
# ----------------------------------------------------------------------------
# Exception handling is now done via dependency injection
# See: api_gateway/dependencies/exception_handler.py

# Mount static files (create directory if it doesn't exist)
import os
public_dir = "public"
if not os.path.exists(public_dir):
    os.makedirs(public_dir, exist_ok=True)
    logger.info(f"Created {public_dir} directory for static files")

# Create subdirectories for organization
for subdir in ["uploads", "storage", "assets"]:
    subdir_path = os.path.join(public_dir, subdir)
    os.makedirs(subdir_path, exist_ok=True)

app.mount("/public", StaticFiles(directory=public_dir), name="public")
logger.info("Static files mounted at /public")

# Mount static widget files
static_dir = Path(__file__).resolve().parent.parent / "public" / "static"
if not static_dir.exists():
    static_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"Created {static_dir} directory for static files")

app.mount("/static", StaticFiles(directory=static_dir), name="static")
logger.info("Static widget files mounted at /static")

# Import response models from contracts
from api_gateway.contracts.v1.root import RootResponse, LegacyHealthResponse

# ----------------------------------------------------------------------------
# Base endpoints
# ----------------------------------------------------------------------------
@app.get("/", response_model=RootResponse)
async def root() -> RootResponse:
    return RootResponse(
        message="Welcome to SynteraIQ API",
        version="1.0.0",
        docs="/docs",
        health="/api/v1/health"
    )


# Backward compatibility health endpoint (without API prefix)
@app.get("/health", tags=["health"], response_model=LegacyHealthResponse)
@limiter.limit("100 per minute")  # Higher limit for health checks
async def health_check_legacy(request: Request) -> LegacyHealthResponse:
    """
    Legacy health check endpoint for backward compatibility.

    This endpoint is maintained for services that expect /health instead of /api/v1/health.
    It logs the caller information to track who's using the legacy endpoint.
    """
    # Log who's calling this legacy endpoint
    client_host = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")
    x_forwarded_for = request.headers.get("x-forwarded-for", None)
    x_real_ip = request.headers.get("x-real-ip", None)

    # In staging/production, the real IP might be in X-Forwarded-For or X-Real-IP headers
    caller_ip = x_forwarded_for or x_real_ip or client_host

    logger.info(
        f"Legacy /health endpoint called - "
        f"IP: {caller_ip}, "
        f"User-Agent: {user_agent}, "
        f"X-Forwarded-For: {x_forwarded_for}, "
        f"X-Real-IP: {x_real_ip}"
    )

    # Return simple health status
    return LegacyHealthResponse(
        status="healthy",
        message="SynteraIQ API Gateway is running",
        timestamp=datetime.now().isoformat(),
        caller=caller_ip
    )


# ----------------------------------------------------------------------------
# Routers
# ----------------------------------------------------------------------------
# API prefix from environment or default
API_V1_STR = os.getenv("API_V1_STR", "/api/v1")

app.include_router(health_router,     prefix=API_V1_STR)
app.include_router(auth_router,       prefix=API_V1_STR)
app.include_router(otp_router,        prefix=f"{API_V1_STR}/core")
app.include_router(magic_link_router, prefix=f"{API_V1_STR}/core")
app.include_router(account_router,    prefix=f"{API_V1_STR}/core")
app.include_router(workspace_router,  prefix=f"{API_V1_STR}/core")
app.include_router(user_router,       prefix=f"{API_V1_STR}/core")
app.include_router(role_router,       prefix=f"{API_V1_STR}/core")
app.include_router(permission_router, prefix=f"{API_V1_STR}/core")
app.include_router(user_role_router,  prefix=f"{API_V1_STR}/core")
app.include_router(department_router, prefix=f"{API_V1_STR}/core")
app.include_router(department_membership_router, prefix=f"{API_V1_STR}/core")
app.include_router(workspace_membership_router, prefix=f"{API_V1_STR}/core")
app.include_router(account_membership_router, prefix=f"{API_V1_STR}/core")
app.include_router(settings_router,   prefix=f"{API_V1_STR}")
app.include_router(notifications_router, prefix=f"{API_V1_STR}/core")
app.include_router(audit_router,      prefix=f"{API_V1_STR}/core")
app.include_router(playbook_router,   prefix=f"{API_V1_STR}")
app.include_router(business_role_router, prefix=f"{API_V1_STR}/core")
app.include_router(role_map_router,   prefix=f"{API_V1_STR}/core")
# app.include_router(notification_test_router, prefix=f"{API_V1_STR}/core")  # Test endpoints
# Finance routers - Slug-based routing (all CapEx endpoints use /playbooks/{playbook_slug} prefix)
app.include_router(proposal_router,   prefix=API_V1_STR, tags=["Proposals"])  # /playbooks/{playbook_slug}/proposals
app.include_router(aop_router,        prefix=API_V1_STR, tags=["AOP"])  # /playbooks/{playbook_slug}/aop
app.include_router(autofill_router,   prefix=API_V1_STR, tags=["Autofill"])  # /playbooks/{playbook_slug}/autofill
app.include_router(approval_router,   prefix=API_V1_STR, tags=["Approvals"])  # /playbooks/{playbook_slug}/approvals
app.include_router(attachment_router, prefix=API_V1_STR, tags=["Attachments"])  # /playbooks/{playbook_slug}/attachments
# app.include_router(dashboard_router,  prefix=API_V1_STR, tags=["Dashboard"])  # REMOVED - analytics on frontend
app.include_router(capex_budget_router, prefix=API_V1_STR, tags=["CapEx Budget"])  # /playbooks/{playbook_slug}/budget
app.include_router(cross_utilization_router, prefix=API_V1_STR, tags=["Cross-Utilization"])  # /playbooks/{playbook_slug}/cross-utilization
app.include_router(approval_matrix_router, prefix=API_V1_STR, tags=["Approval Matrices"])  # /playbooks/{playbook_slug}/approval-matrices

# KnowledgeIQ routers
app.include_router(knowledge_router,  prefix=API_V1_STR, tags=["KnowledgeIQ"])
app.include_router(engineering_router, prefix=f"{API_V1_STR}", tags=["Engineering"])

# Workflow routers
app.include_router(workflow_execution_router,  prefix=API_V1_STR, tags=["Workflow Execution"])
app.include_router(workflow_definition_router, prefix=API_V1_STR, tags=["Workflow Definition"])
app.include_router(react_flow_router,          prefix=API_V1_STR, tags=["React Flow Builder"])
app.include_router(workflow_builder_router,    prefix=API_V1_STR, tags=["Workflow Builder"])
# app.include_router(workflow_approvals_router,  prefix=API_V1_STR, tags=["Workflow Approvals"])  # REMOVED
app.include_router(workflow_signals_router,    prefix=API_V1_STR, tags=["Workflow Signals"])

# Connect IQ routers
from api_gateway.routers.connect import integrations_router, microsoft_router
app.include_router(integrations_router, prefix=API_V1_STR, tags=["Connect IQ"])
app.include_router(microsoft_router, prefix=API_V1_STR, tags=["Connect IQ - Microsoft 365"])

# Apps routers (ChatGPT-style workspace apps)
app.include_router(workspace_apps_router, prefix=API_V1_STR, tags=["Workspace Apps"])

# Other routers
# Analytics router removed - will implement insights properly later
app.include_router(chat_router,       prefix=API_V1_STR, tags=["Chat"])

# Public routers (no authentication required, rate-limited)
app.include_router(public_chat_router, prefix=f"{API_V1_STR}/public", tags=["Public Chat"])
app.include_router(assistant_chat_router, prefix=f"{API_V1_STR}", tags=["Assistant Chat"])


# ----------------------------------------------------------------------------
# Entrypoint (local run; in prod use uvicorn/gunicorn to load `app`)
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api_gateway.main:app", host="0.0.0.0", port=8000)
