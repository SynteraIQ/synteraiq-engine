"""
Data Engine - Generic Data Management Framework

Provides CRUD operations, repositories, and data access patterns.
"""

from .core import (
    BaseRepository,
    CRUDRepository,
    get_repository,
    transaction,
    bulk_create,
    bulk_update,
    bulk_delete
)

__all__ = [
    'BaseRepository',
    'CRUDRepository',
    'get_repository',
    'transaction',
    'bulk_create',
    'bulk_update',
    'bulk_delete'
]