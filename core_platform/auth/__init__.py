"""
Auth Module - Authentication and Authorization for SynteraIQ Platform

Provides password hashing, token management, and authentication services.
"""

# Make password utilities available at module level
from .password import hash_password, verify_password

__all__ = [
    "hash_password",
    "verify_password",
]