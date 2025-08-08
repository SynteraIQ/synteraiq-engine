"""
API Gateway Main Application

Entry point for the SynteraIQ API Gateway.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api_gateway.routers.core import account_router
from api_gateway.routers.core.auth_router import router as auth_router
from api_gateway.routers.core.workspace_router import router as workspace_router
from api_gateway.routers.core.user_router import router as user_router
from api_gateway.routers.finance.aop import aop_project_router, aop_upload_router
from api_gateway.routers.finance.capex import capex_proposal_router, capex_workflow_router
from api_gateway.routers.workflow.flow_router import router as flow_router
from api_gateway.routers.health_router import router as health_router
from core_platform.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    """Handle application startup and shutdown."""
    logger.info("Starting SynteraIQ API Gateway...")
    yield
    logger.info("Shutting down SynteraIQ API Gateway...")


# Create FastAPI app
app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="SynteraIQ Enterprise Platform API",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(404)
async def not_found_handler(request: Request, exc):  # noqa: ARG001
    """Handle 404 errors."""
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
    aop_project_router,
    prefix=f"{settings.API_V1_STR}/finance",
)
app.include_router(
    aop_upload_router,
    prefix=f"{settings.API_V1_STR}/finance",
)
app.include_router(
    capex_proposal_router,
    prefix=f"{settings.API_V1_STR}/finance",
)
app.include_router(
    capex_workflow_router,
    prefix=f"{settings.API_V1_STR}/finance",
)
app.include_router(
    flow_router,
    prefix=f"{settings.API_V1_STR}/workflow",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "api_gateway.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
