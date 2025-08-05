"""
Platform Data Layer

Repository pattern implementation for all domain entities.
"""

from .core_repository.account_repository import AccountRepository

__all__ = ["AccountRepository"]