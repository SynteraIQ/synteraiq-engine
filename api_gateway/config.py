"""
API Gateway Configuration

Configuration module for API Gateway settings including Gemini API integration.
Validates environment variables and raises clear errors if required values are missing.
"""

import os
from typing import Optional
from pydantic import Field, validator
from pydantic_settings import BaseSettings


class GeminiConfig(BaseSettings):
    """
    Gemini API configuration.

    Validates and loads Gemini-related environment variables.
    Raises clear errors if required values are missing.
    """

    # Optional: Gemini API Key (required only if using Gemini features)
    gemini_api_key: Optional[str] = Field(
        default=None,
        env="GEMINI_API_KEY",
        description="Google Gemini API key for authentication"
    )

    # Optional: Model name (default: gemini-2.5-flash)
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        env="GEMINI_MODEL",
        description="Gemini model to use (e.g., gemini-2.5-flash, gemini-1.5-pro)"
    )

    # Optional: File Search Store Name for knowledge base grounding
    file_search_store_name: Optional[str] = Field(
        default=None,
        env="FILE_SEARCH_STORE_NAME",
        description="File Search Store name for Gemini knowledge base grounding"
    )

    @validator("gemini_api_key")
    def validate_api_key(cls, v):
        """Validate API key format if provided."""
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError(
                    "GEMINI_API_KEY is set but empty. "
                    "Either provide a valid API key or leave it unset to use fallback LLM."
                )
        return v

    @validator("gemini_model")
    def validate_model(cls, v):
        """Validate model name format."""
        if not v or not v.strip():
            raise ValueError("GEMINI_MODEL cannot be empty")
        return v.strip()

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # Ignore extra fields from .env file


# Global config instance
# Validates environment variables and raises clear errors if values are invalid
# If GEMINI_API_KEY is not set, the service will gracefully fall back to LLM gateway
try:
    gemini_config = GeminiConfig()
except Exception as e:
    # Re-raise with clearer error message for validation failures
    raise ValueError(
        f"Failed to load Gemini configuration: {str(e)}\n"
        f"Environment variables:\n"
        f"  - GEMINI_API_KEY (optional, but required for Gemini features)\n"
        f"  - GEMINI_MODEL (optional, default: gemini-2.5-flash)\n"
        f"  - FILE_SEARCH_STORE_NAME (optional, for knowledge base grounding)\n"
        f"\nNote: If GEMINI_API_KEY is not set, the service will use LLM gateway fallback."
    ) from e

