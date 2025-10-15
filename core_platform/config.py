"""
Platform configuration settings.
"""

import os
import json
from typing import Any, List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()


class Settings(BaseSettings):
    """Application settings"""

    # Application
    APP_NAME: str = "SynteraIQ Platform"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = os.getenv("DEBUG", "False").lower() == "true"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")

    # API Settings
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "SynteraIQ"

    # Security
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "dev-secret-key")
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_HOURS: int = 24

    # CORS
    # Default to False - assumes nginx/proxy handles CORS in production
    # Set to True for local development without proxy
    ENABLE_CORS_MIDDLEWARE: bool = os.getenv("ENABLE_CORS_MIDDLEWARE", "false").lower() == "true"
    @property
    def BACKEND_CORS_ORIGINS(self) -> List[str]:
        """Get CORS origins from environment or use defaults."""
        origins = os.getenv("CORS_ALLOW_ORIGINS", '["http://localhost:3000", "http://localhost:8000"]')
        if isinstance(origins, str):
            try:
                return json.loads(origins)
            except:
                return ["http://localhost:3000", "http://localhost:8000"]
        return origins
    
    @property
    def CORS_ALLOW_ORIGINS(self) -> List[str]:
        """Get CORS origins from environment or use defaults."""
        origins = os.getenv("CORS_ALLOW_ORIGINS", '["http://localhost:3000", "http://localhost:8000"]')
        if isinstance(origins, str):
            try:
                return json.loads(origins)
            except:
                return ["http://localhost:3000", "http://localhost:8000"]
        return origins
    
    @property
    def TRUSTED_HOSTS(self) -> List[str]:
        """Get trusted hosts from environment or use defaults."""
        hosts = os.getenv("TRUSTED_HOSTS", '["localhost", "127.0.0.1"]')
        if isinstance(hosts, str):
            try:
                return json.loads(hosts)
            except:
                return ["localhost", "127.0.0.1"]
        return hosts

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/synteraiq_engine")
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10

    # Email Configuration
    # SendGrid (preferred for production)
    SENDGRID_API_KEY: str = os.getenv("SENDGRID_API_KEY", "")
    FROM_EMAIL: str = os.getenv("FROM_EMAIL", "no-reply@synteraiq.com")
    FROM_NAME: str = os.getenv("FROM_NAME", "SynteraIQ")
    
    # SMTP fallback (for development)
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT: int = 587
    SMTP_USER: str = os.getenv("SMTP_USER", "no-reply@example.com")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "password")

    # Frontend
    FRONTEND_URL: str = "http://localhost:3000"

    # Redis Configuration
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    REDIS_HOST: str = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT: int = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_DB: int = int(os.getenv("REDIS_DB", "0"))
    REDIS_PASSWORD: Optional[str] = os.getenv("REDIS_PASSWORD")
    REDIS_MAX_CONNECTIONS: int = int(os.getenv("REDIS_MAX_CONNECTIONS", "20"))
    REDIS_SOCKET_TIMEOUT: int = int(os.getenv("REDIS_SOCKET_TIMEOUT", "5"))
    REDIS_SOCKET_CONNECT_TIMEOUT: int = int(os.getenv("REDIS_SOCKET_CONNECT_TIMEOUT", "5"))
    
    # Cache Configuration
    CACHE_DEFAULT_TTL: int = int(os.getenv("CACHE_DEFAULT_TTL", "3600"))  # 1 hour
    CACHE_SESSION_TTL: int = int(os.getenv("CACHE_SESSION_TTL", "86400"))  # 24 hours
    CACHE_RBAC_TTL: int = int(os.getenv("CACHE_RBAC_TTL", "1800"))  # 30 minutes
    CACHE_LLM_TTL: int = int(os.getenv("CACHE_LLM_TTL", "7200"))  # 2 hours
    CACHE_ENABLED: bool = os.getenv("CACHE_ENABLED", "true").lower() == "true"

    # Azure SSO Configuration
    AZURE_TENANT_ID: Optional[str] = os.getenv("AZURE_TENANT_ID")
    AZURE_CLIENT_ID: Optional[str] = os.getenv("AZURE_CLIENT_ID")
    AZURE_CLIENT_SECRET: Optional[str] = os.getenv("AZURE_CLIENT_SECRET")
    AZURE_SSO_ENABLED: bool = os.getenv("AZURE_SSO_ENABLED", "false").lower() == "true"

    FRONTEND_BASE_URL: Optional[str] = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")

    # AWS (optional)
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: Optional[str] = "us-east-1"
    AWS_S3_BUCKET: Optional[str] = None

    # Feature Flags (loaded from environment)
    @property
    def feature_flags(self):
        """Get feature flags configuration."""
        from core_platform.configuration.feature_flags import get_feature_flags
        return get_feature_flags()

    class Config:
        case_sensitive = True
        env_file = ".env"
        extra = "allow"


settings = Settings()