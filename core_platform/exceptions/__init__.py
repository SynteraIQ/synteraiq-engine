"""
Core platform exceptions.

This module provides all business logic exceptions used throughout the platform.
"""

from .business import (
    BusinessException,
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException,
    LimitExceededException,
    UnauthorizedException,
    AuthenticationException,
    ForbiddenException,
    DatabaseException,
    TransactionException,
    RateLimitException,
    AuditException,
)

__all__ = [
    "BusinessException",
    "ValidationException",
    "ResourceNotFoundException",
    "DuplicateResourceException",
    "LimitExceededException",
    "UnauthorizedException",
    "AuthenticationException",
    "ForbiddenException",
    "DatabaseException",
    "TransactionException",
    "RateLimitException",
    "AuditException",
]