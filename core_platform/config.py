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

# GMR / GHIAL transactional mail (multipart form: to, cc, bcc, subject, message, attachments).
# Override with MAIL_API_URL or MAIL_API_URL_DEFAULT; MAIL_API_DISABLE=1 to use Azure/SMTP/SendGrid.
GMR_GHIAL_MAIL_API_SEND_URL = (
    "https://ghialpaxloads.ghialapps.in/MailApi/mail/sendMail"
)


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

    # Mail API — GMR GHIAL sendMail (default). Set MAIL_API_DISABLE=1 for Azure/SMTP/SendGrid only.
    MAIL_API_URL: str = (
        ""
        if os.getenv("MAIL_API_DISABLE", "").lower() in ("1", "true", "yes")
        else (
            (os.getenv("MAIL_API_URL") or "").strip()
            or (os.getenv("MAIL_API_URL_DEFAULT") or "").strip()
            or GMR_GHIAL_MAIL_API_SEND_URL
        )
    )
    MAIL_API_TIMEOUT: int = int(os.getenv("MAIL_API_TIMEOUT", "30"))
    MAIL_API_CA_BUNDLE: str = os.getenv("MAIL_API_CA_BUNDLE", "").strip()
    MAIL_API_VERIFY_SSL: bool = os.getenv("MAIL_API_VERIFY_SSL", "false").lower() not in ("0", "false", "no")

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
    CHAT_CACHE_ENABLED: bool = os.getenv("CHAT_CACHE_ENABLED", "true").lower() == "true"
    CHAT_TOOL_CACHE_ENABLED: bool = os.getenv("CHAT_TOOL_CACHE_ENABLED", "true").lower() == "true"
    CHAT_LLM_CACHE_ENABLED: bool = os.getenv("CHAT_LLM_CACHE_ENABLED", "false").lower() == "true"
    CHAT_CACHE_NAMESPACE: str = os.getenv("CHAT_CACHE_NAMESPACE", "chat")
    CHAT_CACHE_TOOL_TTL: int = int(os.getenv("CHAT_CACHE_TOOL_TTL", "300"))  # 5 minutes
    CHAT_CACHE_LLM_TTL: int = int(os.getenv("CHAT_CACHE_LLM_TTL", "0"))  # disabled by default

    # Azure SSO Configuration
    AZURE_TENANT_ID: Optional[str] = os.getenv("AZURE_TENANT_ID")
    AZURE_CLIENT_ID: Optional[str] = os.getenv("AZURE_CLIENT_ID")
    AZURE_CLIENT_SECRET: Optional[str] = os.getenv("AZURE_CLIENT_SECRET")
    AZURE_SSO_ENABLED: bool = os.getenv("AZURE_SSO_ENABLED", "false").lower() == "true"

    # LDAP Authentication (corporate directory bind)
    LDAP_AUTH_ENABLED: bool = os.getenv("LDAP_AUTH_ENABLED", "true").lower() == "true"
    LDAP_SERVER_URI: Optional[str] = os.getenv("LDAP_SERVER_URI")  # e.g. ldap://host:389 or ldaps://host:636
    LDAP_BASE_DN: Optional[str] = os.getenv("LDAP_BASE_DN")  # e.g. DC=gmrgroup,DC=int
    LDAP_BIND_DN: Optional[str] = os.getenv("LDAP_BIND_DN")  # optional service account for search
    LDAP_BIND_PASSWORD: Optional[str] = os.getenv("LDAP_BIND_PASSWORD")
    LDAP_USER_SEARCH_FILTER: Optional[str] = os.getenv(
        "LDAP_USER_SEARCH_FILTER",
        "(&(objectClass=user)(sAMAccountName={username}))"
    )  # {username} replaced by login identifier
    LDAP_USER_ATTRIBUTE_EMAIL: str = os.getenv("LDAP_USER_ATTRIBUTE_EMAIL", "mail")
    LDAP_USER_ATTRIBUTE_FIRST_NAME: Optional[str] = os.getenv("LDAP_USER_ATTRIBUTE_FIRST_NAME", "givenName")
    LDAP_USER_ATTRIBUTE_LAST_NAME: Optional[str] = os.getenv("LDAP_USER_ATTRIBUTE_LAST_NAME", "sn")
    LDAP_DIRECT_BIND_TEMPLATE: Optional[str] = os.getenv("LDAP_DIRECT_BIND_TEMPLATE")  # e.g. {username}@gmrgroup.int
    LDAP_CONNECT_TIMEOUT: int = int(os.getenv("LDAP_CONNECT_TIMEOUT", "10"))
    LDAP_RECEIVE_TIMEOUT: int = int(os.getenv("LDAP_RECEIVE_TIMEOUT", "10"))
    # LDAP via external HTTP API (e.g. GHIAL LDAP gateway)
    LDAP_USE_EXTERNAL_API: bool = os.getenv("LDAP_USE_EXTERNAL_API", "false").lower() == "true"
    LDAP_EXTERNAL_API_URL: Optional[str] = os.getenv(
        "LDAP_EXTERNAL_API_URL",
        "https://ghialpaxloads.ghialapps.in/LDAPAcessHUB/api/login"
    )
    LDAP_EXTERNAL_API_TIMEOUT: int = int(os.getenv("LDAP_EXTERNAL_API_TIMEOUT", "10"))
    # When LDAP_AUTH_ENABLED=true and LDAP fails (user not in directory or bad credentials),
    # fall back to local password check. Useful for admin/service accounts not in LDAP.
    # Default: true (safe fallback; set to false to enforce LDAP-only authentication).
    LDAP_FALLBACK_TO_LOCAL: bool = os.getenv("LDAP_FALLBACK_TO_LOCAL", "true").lower() == "true"
    # Optional: enable POST /auth/verify-credentials (read-only credential check, no token). Default off.
    LDAP_VERIFY_CREDENTIALS_ENABLED: bool = os.getenv("LDAP_VERIFY_CREDENTIALS_ENABLED", "false").lower() == "true"

    # Connect IQ Integration Platform
    CONNECT_IQ_ENABLED: bool = os.getenv("CONNECT_IQ_ENABLED", "true").lower() == "true"
    
    # Microsoft OAuth for Authentication (uses same Azure credentials as SSO)
    # For authentication, we use the same callback as Azure SSO
    MICROSOFT_CLIENT_ID: Optional[str] = os.getenv("MICROSOFT_CLIENT_ID", os.getenv("AZURE_CLIENT_ID"))
    MICROSOFT_CLIENT_SECRET: Optional[str] = os.getenv("MICROSOFT_CLIENT_SECRET", os.getenv("AZURE_CLIENT_SECRET"))
    MICROSOFT_TENANT_ID: Optional[str] = os.getenv("MICROSOFT_TENANT_ID", os.getenv("AZURE_TENANT_ID"))
    MICROSOFT_REDIRECT_URI: str = os.getenv("MICROSOFT_REDIRECT_URI", "http://localhost:8000/api/v1/auth/azure/callback")  # Same as Azure SSO for authentication
    
    # Token encryption for Connect IQ (use Fernet key)
    INTEGRATION_TOKEN_ENCRYPTION_KEY: str = os.getenv("INTEGRATION_TOKEN_ENCRYPTION_KEY", "")
    
    # Redis token cache TTL for integrations
    INTEGRATION_ACCESS_TOKEN_TTL: int = int(os.getenv("INTEGRATION_ACCESS_TOKEN_TTL", "3300"))  # 55 minutes
    
    # Azure Email Integration (via Microsoft Graph)
    AZURE_EMAIL_ENABLED: bool = os.getenv("AZURE_EMAIL_ENABLED", "false").lower() == "true"
    AZURE_EMAIL_FROM_ADDRESS: str = os.getenv("AZURE_EMAIL_FROM_ADDRESS", "no-reply@synteraiq.com")

    FRONTEND_BASE_URL: Optional[str] = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")

    # Knowledge assistant playbook: list/get/seed visibility (align with UI NEXT_PUBLIC_SHOW_KNOWLEDGE_ASSISTANT)
    SHOW_KNOWLEDGE_ASSISTANT: bool = os.getenv("SHOW_KNOWLEDGE_ASSISTANT", "").strip().lower() in (
        "true",
        "1",
        "yes",
    )

    # Notifications: in-app bell/DB notifications (on by default; set NOTIFICATION_IN_APP_ENABLED=false to disable)
    NOTIFICATION_IN_APP_ENABLED: bool = (
        os.getenv("NOTIFICATION_IN_APP_ENABLED", "true").lower() == "true"
    )
    # Teams webhook cards from NotificationDispatcher (off by default; email-only operation)
    NOTIFICATION_TEAMS_ENABLED: bool = (
        os.getenv("NOTIFICATION_TEAMS_ENABLED", "false").lower() == "true"
    )

    # AWS (optional)
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: Optional[str] = "us-east-1"
    AWS_S3_BUCKET: Optional[str] = None

    class Config:
        case_sensitive = True
        env_file = ".env"
        extra = "allow"


settings = Settings()