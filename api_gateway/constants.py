"""
API Gateway Constants - Production Configuration

Central location for all API limits, timeouts, and configuration values.
"""

from typing import Any, List

# File Upload Limits
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
MAX_FILES_PER_REQUEST = 5
ALLOWED_FILE_EXTENSIONS = {'.pdf', '.xlsx', '.xls', '.docx', '.doc', '.png', '.jpg', '.jpeg', '.csv'}
ALLOWED_MIME_TYPES = {
    'application/pdf',
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'image/png',
    'image/jpeg',
    'text/csv'
}

# Pagination Limits
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MIN_PAGE_SIZE = 1

# Rate Limiting (requests per period)
RATE_LIMIT_DEFAULT = "1000 per hour"
RATE_LIMIT_AUTH = "10 per minute"  # Login/signup endpoints
RATE_LIMIT_CREATE = "30 per minute"  # Resource creation
RATE_LIMIT_UPLOAD = "5 per minute"  # File uploads
RATE_LIMIT_EXPORT = "10 per hour"  # Data exports

# Timeouts (seconds)
DEFAULT_REQUEST_TIMEOUT = 30
FILE_UPLOAD_TIMEOUT = 120
EXPORT_TIMEOUT = 300
BACKGROUND_TASK_TIMEOUT = 600
LARGE_FILE_PROCESSING_TIMEOUT = 1800  # 30 minutes for large file processing

# Cache TTL (seconds)
CACHE_TTL_SHORT = 60  # 1 minute - for frequently changing data
CACHE_TTL_MEDIUM = 3600  # 1 hour - for semi-static data
CACHE_TTL_LONG = 86400  # 24 hours - for static data

# Security
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION = 900  # 15 minutes
PASSWORD_MIN_LENGTH = 8
SESSION_TIMEOUT = 3600  # 1 hour
REFRESH_TOKEN_EXPIRY = 604800  # 7 days

# Text Input Limits
MAX_NAME_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 1000
MAX_NOTES_LENGTH = 5000
MAX_URL_LENGTH = 2048

# Business Rules
MAX_PROPOSAL_AMOUNT = 1000000000  # 1 billion
MIN_PROPOSAL_AMOUNT = 0
MAX_APPROVAL_LEVELS = 10
DEFAULT_WORKFLOW_TIMEOUT_DAYS = 30

# API Versioning
CURRENT_API_VERSION: str = "v1"
SUPPORTED_API_VERSIONS: List[str] = ["v1"]
DEPRECATED_API_VERSIONS: List[str] = []