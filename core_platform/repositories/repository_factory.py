"""
Repository factory for managing repository instances.

Provides centralized repository creation and management.
"""

from typing import TypeVar, Type, Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.base_repository import BaseRepository
from core_platform.repositories.cached_repository import CachedRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class RepositoryFactory:
    """
    Factory for creating and managing repository instances.
    
    Ensures singleton repositories per session and provides
    easy access to all repositories.
    
    Usage:
        factory = RepositoryFactory(session)
        user_repo = factory.get_repository(User)
        account_repo = factory.get_repository(Account, cached=True)
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize repository factory.
        
        Args:
            session: Database session for all repositories
        """
        self.session = session
        self._repositories: Dict[str, BaseRepository] = {}
    
    def get_repository(
        self,
        model: Type[T],
        cached: bool = False,
        cache_ttl: int = 300,
        cache_size: int = 1000
    ) -> BaseRepository[T]:
        """
        Get or create repository for model.
        
        Args:
            model: Entity model class
            cached: Use cached repository (default False)
            cache_ttl: Cache TTL in seconds if cached
            cache_size: Max cache size if cached
            
        Returns:
            Repository instance (singleton per model/cached combination)
        """
        # Create unique key for this repository type
        key = f"{model.__name__}:cached={cached}"
        
        # Return existing repository if available
        if key in self._repositories:
            return self._repositories[key]
        
        # Create new repository
        if cached:
            repo = CachedRepository(model, self.session, cache_ttl, cache_size)
            logger.debug(f"Created cached repository for {model.__name__} (ttl={cache_ttl}s)")
        else:
            repo = BaseRepository(model, self.session)
            logger.debug(f"Created repository for {model.__name__}")
        
        # Store and return
        self._repositories[key] = repo
        return repo
    
    def clear_all_caches(self) -> None:
        """Clear caches for all cached repositories."""
        for key, repo in self._repositories.items():
            if isinstance(repo, CachedRepository):
                repo.clear_cache()
                logger.debug(f"Cleared cache for {key}")
    
    def get_cache_stats(self) -> Dict[str, Dict]:
        """Get cache statistics for all cached repositories."""
        stats = {}
        for key, repo in self._repositories.items():
            if isinstance(repo, CachedRepository):
                stats[key] = repo.get_cache_stats()
        return stats


class UnitOfWork:
    """
    Unit of Work pattern implementation using RepositoryFactory.
    
    Coordinates multiple repositories with a single transaction.
    
    Usage:
        async with UnitOfWork(session) as uow:
            user = await uow.users.create(email="test@example.com")
            account = await uow.accounts.get_by_id(account_id)
            await uow.commit()
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize Unit of Work.
        
        Args:
            session: Database session for transaction
        """
        self.session = session
        self.factory = RepositoryFactory(session)
        self._repos = {}
    
    async def __aenter__(self):
        """Enter transaction context."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit transaction context, rollback on error."""
        if exc_type:
            await self.rollback()
        return False
    
    async def commit(self) -> None:
        """Commit the transaction."""
        await self.session.commit()
        logger.debug("UnitOfWork committed transaction")
    
    async def rollback(self) -> None:
        """Rollback the transaction."""
        await self.session.rollback()
        logger.debug("UnitOfWork rolled back transaction")
    
    async def flush(self) -> None:
        """Flush pending changes without committing."""
        await self.session.flush()
    
    def __getattr__(self, name: str) -> BaseRepository:
        """
        Dynamic repository access.
        
        Allows accessing repositories as attributes:
        - uow.users -> UserRepository
        - uow.accounts -> AccountRepository
        
        Requires corresponding model classes to exist.
        """
        if name not in self._repos:
            # Try to import the model dynamically
            model_name = name.rstrip('s').capitalize()  # users -> User
            
            # This is a simplified version - in production, you'd have
            # a proper mapping of repository names to model classes
            try:
                from core_platform.entities.core import User, Account, Workspace
                from core_platform.entities.finance import CapExProposal
                
                model_map = {
                    'users': User,
                    'user': User,
                    'accounts': Account,
                    'account': Account,
                    'workspaces': Workspace,
                    'workspace': Workspace,
                    'capex_proposals': CapExProposal,
                    'capex_proposal': CapExProposal,
                }
                
                if name in model_map:
                    self._repos[name] = self.factory.get_repository(model_map[name])
                else:
                    raise AttributeError(f"No repository for '{name}'")
                    
            except ImportError as e:
                raise AttributeError(f"Cannot create repository for '{name}': {e}")
        
        return self._repos[name]