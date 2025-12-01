"""FastAPI entrypoint for SynteraIQ MCP Gateway (bootstrap skeleton)."""

from __future__ import annotations

import logging
from typing import Dict, Any

from fastapi import FastAPI, Header, HTTPException, Depends

from ai_platform.tools.mcp_gateway.config import get_settings
from ai_platform.tools.mcp_gateway.mcp_server import sse_route, refresh_tools

logger = logging.getLogger(__name__)

app = FastAPI(title="SynteraIQ MCP Gateway", version="0.1.0")
settings = get_settings()

# Basic stdout logging for visibility
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


def require_api_key(x_mcp_api_key: str = Header(...)) -> None:
    """Simple shared-secret check for MCP endpoints."""
    if x_mcp_api_key != settings.mcp_gateway_api_key:
        raise HTTPException(status_code=401, detail="Invalid MCP API key")


@app.get("/health")
def health() -> Dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


app.add_api_route("/mcp/sse", sse_route(), methods=["GET"], dependencies=[Depends(require_api_key)])


@app.post("/mcp/refresh")
def refresh(_: None = Depends(require_api_key)) -> Dict[str, str]:
    """Additive refresh of tool registrations (requires restart to remove tools)."""
    refresh_tools()
    return {"status": "refreshed"}
