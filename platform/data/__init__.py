"""
Data Engine - Generic Data Management Framework

Provides CRUD operations, repositories, and data access patterns.
"""

from .framework import (
    BaseRepository,
    CRUDRepository,
    bulk_create,
    bulk_delete,
    bulk_update,
    get_repository,
    transaction,
)

__all__ = [
    "BaseRepository",
    "CRUDRepository",
    "get_repository",
    "transaction",
    "bulk_create",
    "bulk_update",
    "bulk_delete",
]
