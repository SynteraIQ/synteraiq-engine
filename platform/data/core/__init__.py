"""
Data Engine Core - Core data management components
"""

from .base_repository import BaseRepository
from .bulk_operations import bulk_create, bulk_delete, bulk_update
from .crud_repository import CRUDRepository
from .query_builder import QueryBuilder
from .unit_of_work import UnitOfWork, transaction

# Repository registry
_repositories = {}


def register_repository(model_class, repository_class):
    """Register a repository for a model"""
    _repositories[model_class] = repository_class


def get_repository(model_class):
    """Get repository instance for a model"""
    repo_class = _repositories.get(model_class, CRUDRepository)
    return repo_class(model_class)


__all__ = [
    "BaseRepository",
    "CRUDRepository",
    "UnitOfWork",
    "QueryBuilder",
    "transaction",
    "bulk_create",
    "bulk_update",
    "bulk_delete",
    "register_repository",
    "get_repository",
]
