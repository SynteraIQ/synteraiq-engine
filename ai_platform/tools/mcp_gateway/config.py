"""Configuration for the SynteraIQ MCP Gateway."""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import BaseSettings, Field, AnyUrl


class Settings(BaseSettings):
    """Environment-driven settings (12-factor)."""

    mcp_gateway_api_key: str = Field(..., env="MCP_GATEWAY_API_KEY")
    database_url: str = Field(..., env="DATABASE_URL")
    allowed_tools: Optional[str] = Field(None, env="MCP_ALLOWED_TOOLS", description="Comma-separated list of tool names to expose; empty means all")
    mcp_gateway_host: str = Field("0.0.0.0", env="MCP_GATEWAY_HOST")
    mcp_gateway_port: int = Field(8000, env="MCP_GATEWAY_PORT")
    external_timeout_seconds: int = Field(15, env="MCP_EXTERNAL_TIMEOUT_SECONDS")
    external_base_url: Optional[AnyUrl] = Field(None, env="MCP_EXTERNAL_BASE_URL")

    class Config:
        env_file = ".env"
        env_prefix = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
