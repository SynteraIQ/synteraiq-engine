"""
Example of how to mount versioned API routers

This shows how to support multiple API versions simultaneously.
"""

from fastapi import FastAPI

# Import versioned routers
from api_gateway.routers.v1.core.role import router as role_router_v1
from api_gateway.routers.v2.core.role import router as role_router_v2
# v3, v4 etc can be added as needed

app = FastAPI()

# Mount v1 API (still supported for backward compatibility)
app.include_router(
    role_router_v1,
    prefix="/api/v1/core",
    tags=["API v1"]
)

# Mount v2 API (current version with enhancements)
app.include_router(
    role_router_v2,
    prefix="/api/v2/core",
    tags=["API v2"]
)

# Future versions can be added without breaking existing clients
# app.include_router(role_router_v3, prefix="/api/v3/core")


# Clients can choose their version:
# - Old clients: POST /api/v1/core/roles
# - New clients: POST /api/v2/core/roles
# - Both work simultaneously!