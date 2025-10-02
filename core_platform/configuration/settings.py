# core_platform/config/settings.py

from pydantic import BaseSettings
from typing import Any, List

class Settings(BaseSettings):
    PROJECT_NAME: str = "SynteraIQ API Gateway"
    API_V1_STR: str = "/api/v1"

    # Database
    DATABASE_URL: str

    # Security / Middleware
    CORS_ALLOW_ORIGINS: List[str] = ["http://localhost:3000"]  # update for frontend(s)
    TRUSTED_HOSTS: List[str] = ["*"]  # tighten in production
    ENABLE_HTTPS_REDIRECT: bool = False

    class Config:
        env_file = ".env"   # optional: load defaults from .env

settings = Settings()
