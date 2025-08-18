"""
API Gateway Main Application

Entry point for the SynteraIQ API Gateway.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import time
import json

from api_gateway.routers.core.account import router as account_router
from api_gateway.routers.core.auth import router as auth_router
from api_gateway.routers.core.workspace import router as workspace_router
from api_gateway.routers.core.user import router as user_router
from api_gateway.routers.core.role import router as role_router

# Finance routers - organized by module
from api_gateway.routers.finance.capex.proposal import router as capex_proposal_router
from api_gateway.routers.finance.capex.aop import router as capex_aop_router
from api_gateway.routers.finance.capex.autofill import router as capex_autofill_router
from api_gateway.routers.finance.capex.approval import router as capex_approval_router

# Workflow routers
from api_gateway.routers.workflow.flow import router as flow_router
# TODO: Fix workflow entity imports
# from api_gateway.routers.workflow.definition import router as workflow_definition_router
# from api_gateway.routers.workflow.execution import router as workflow_execution_router

# Other routers
from api_gateway.routers.health import router as health_router
from api_gateway.routers.analytics import router as analytics_router
from api_gateway.routers.chat import router as chat_router
from core_platform.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    """Handle application startup and shutdown."""
    logger.info("Starting SynteraIQ API Gateway...")
    
    # Run database migrations on startup
    await run_migrations()
    
    yield
    logger.info("Shutting down SynteraIQ API Gateway...")


async def run_migrations():
    """Run database migrations on application startup."""
    import subprocess
    import os
    import sys
    from pathlib import Path
    
    try:
        logger.info("Running database migrations...")
        
        # Set database URL from environment or config
        env = os.environ.copy()
        if not env.get("DATABASE_URL"):
            env["DATABASE_URL"] = str(settings.DATABASE_URL)
        
        # Find alembic executable - prefer venv, fallback to system
        project_root = Path(__file__).parent.parent
        venv_alembic = project_root / "venv" / "bin" / "alembic"
        
        if venv_alembic.exists():
            alembic_cmd = str(venv_alembic)
            logger.info(f"Using alembic from venv: {alembic_cmd}")
        else:
            alembic_cmd = "alembic"
            logger.info("Using system alembic")
        
        # Run alembic upgrade
        result = subprocess.run(
            [alembic_cmd, "upgrade", "head"],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(project_root)
        )
        
        if result.returncode == 0:
            logger.info("Database migrations completed successfully")
            if result.stdout:
                logger.info(f"Migration output: {result.stdout}")
        else:
            logger.error(f"Migration failed: {result.stderr}")
            raise RuntimeError(f"Database migration failed: {result.stderr}")
            
    except Exception as e:
        logger.error(f"Failed to run migrations: {e}")
        # Don't crash the app - let it start without migrations for debugging
        logger.warning("Continuing startup without migrations - check database manually")


# Create FastAPI app
app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="SynteraIQ Enterprise Platform API",
    lifespan=lifespan,
)

# Configure CORS - Allow frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001", "*"],  # Allow all origins for development
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600,
)


# ============================================================================
# Request Logging Middleware
# ============================================================================

@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Log all incoming requests and responses for debugging.
    """
    start_time = time.time()
    
    # Log request details
    logger.info(f"{'='*60}")
    logger.info(f"📥 Incoming Request:")
    logger.info(f"  Method: {request.method}")
    logger.info(f"  URL: {request.url}")
    logger.info(f"  Path: {request.url.path}")
    logger.info(f"  Query Params: {dict(request.query_params)}")
    logger.info(f"  Headers: {dict(request.headers)}")
    logger.info(f"  Client: {request.client.host if request.client else 'Unknown'}")
    
    # Log request body for POST/PUT/PATCH
    if request.method in ["POST", "PUT", "PATCH"]:
        # Note: Reading body in middleware can cause issues
        # The body can only be read once, so we'll skip body logging for now
        # to avoid interfering with the actual request processing
        logger.info(f"  Body: <{request.headers.get('content-length', 'unknown')} bytes>")
    
    # Process request
    try:
        response = await call_next(request)
    except Exception as e:
        # Log the exception
        logger.error(f"❌ Exception during request processing: {e}", exc_info=True)
        raise
    
    # Calculate processing time
    process_time = time.time() - start_time
    
    # Log response details
    logger.info(f"📤 Response:")
    logger.info(f"  Status: {response.status_code}")
    logger.info(f"  Processing Time: {process_time:.3f}s")
    
    # Add processing time header
    response.headers["X-Process-Time"] = str(process_time)
    
    # Log successful completion or errors
    if response.status_code >= 400:
        logger.warning(f"⚠️  Request failed with status {response.status_code}")
    else:
        logger.info(f"✅ Request completed successfully")
    
    logger.info(f"{'='*60}")
    
    return response


# Note: Body reading in middleware is complex in FastAPI
# We'll rely on endpoint-level logging for body content


# Exception handlers
@app.exception_handler(404)
async def not_found_handler(request: Request, exc):  # noqa: ARG001
    """Handle 404 errors."""
    # If it's an HTTPException with a detail, preserve it
    from fastapi import HTTPException
    if isinstance(exc, HTTPException) and exc.detail:
        return JSONResponse(
            status_code=404,
            content={"detail": exc.detail},
        )
    return JSONResponse(
        status_code=404,
        content={"detail": "Resource not found"},
    )


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc):  # noqa: ARG001
    """Handle 500 errors."""
    logger.error(f"Internal error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# Handle OPTIONS requests for CORS preflight
@app.options("/{path:path}")
async def options_handler(path: str):
    """Handle OPTIONS requests for CORS preflight."""
    return JSONResponse(
        content={"message": "OK"},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS, PATCH",
            "Access-Control-Allow-Headers": "*",
        }
    )


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Welcome to SynteraIQ API",
        "version": "1.0.0",
        "docs": "/docs",
        "redoc": "/redoc",
    }


# Health check
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "api-gateway"}


# Debug endpoint - List all routes
@app.get("/debug/routes")
async def list_routes():
    """
    List all registered routes for debugging.
    Helps identify routing issues and 405 errors.
    """
    routes = []
    for route in app.routes:
        if hasattr(route, "methods") and hasattr(route, "path"):
            routes.append({
                "path": route.path,
                "methods": list(route.methods),
                "name": route.name if hasattr(route, "name") else None,
                "endpoint": str(route.endpoint) if hasattr(route, "endpoint") else None
            })
    
    # Sort by path for easier reading
    routes.sort(key=lambda x: x["path"])
    
    logger.info(f"Total routes registered: {len(routes)}")
    return {
        "total_routes": len(routes),
        "routes": routes
    }


# Include routers
app.include_router(
    health_router,
    prefix=f"{settings.API_V1_STR}",
)
app.include_router(
    auth_router,
    prefix=f"{settings.API_V1_STR}",
)
app.include_router(
    account_router,
    prefix=f"{settings.API_V1_STR}/core",
)
app.include_router(
    workspace_router,
    prefix=f"{settings.API_V1_STR}/core",
)
app.include_router(
    user_router,
    prefix=f"{settings.API_V1_STR}/core",
)
app.include_router(
    role_router,
    prefix=f"{settings.API_V1_STR}/core",
)
# Finance - CapEx routers (includes AOP as part of CapEx)
app.include_router(
    capex_proposal_router,
    prefix=f"{settings.API_V1_STR}/finance/capex",
    tags=["CapEx Proposals"]
)
app.include_router(
    capex_aop_router,
    prefix=f"{settings.API_V1_STR}/finance/capex",
    tags=["CapEx AOP"]
)
app.include_router(
    capex_autofill_router,
    prefix=f"{settings.API_V1_STR}/finance/capex",
    tags=["CapEx Autofill"]
)
app.include_router(
    capex_approval_router,
    prefix=f"{settings.API_V1_STR}/finance/capex",
    tags=["CapEx Approvals"]
)

# Workflow routers
app.include_router(
    flow_router,
    prefix=f"{settings.API_V1_STR}/workflow",
    tags=["Workflows"]
)
# TODO: Fix workflow entity imports
# app.include_router(
#     workflow_definition_router,
#     prefix=f"{settings.API_V1_STR}/workflow",
# )
# app.include_router(
#     workflow_execution_router,
#     prefix=f"{settings.API_V1_STR}/workflow",
# )
app.include_router(
    analytics_router,
    prefix=f"{settings.API_V1_STR}",
)

# Chat router
app.include_router(
    chat_router,
    prefix=f"{settings.API_V1_STR}",
    tags=["Chat"]
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "api_gateway.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
