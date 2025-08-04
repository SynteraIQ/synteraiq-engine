"""
Base Repository - Abstract repository pattern
"""

from abc import ABC, abstractmethod
from typing import TypeVar, Generic, Optional, List, Dict, Any
from sqlalchemy.orm import Session

T = TypeVar('T')


class BaseRepository(ABC, Generic[T]):
    """
    Abstract base repository defining the contract for data access
    """
    
    def __init__(self, model: type[T]):
        self.model = model
    
    @abstractmethod
    def create(self, db: Session, obj_in: Dict[str, Any]) -> T:
        """Create a new record"""
        pass
    
    @abstractmethod
    def get(self, db: Session, id: Any) -> Optional[T]:
        """Get a record by ID"""
        pass
    
    @abstractmethod
    def get_multi(
        self, 
        db: Session, 
        *, 
        skip: int = 0, 
        limit: int = 100,
        filters: Dict[str, Any] = None
    ) -> List[T]:
        """Get multiple records"""
        pass
    
    @abstractmethod
    def update(
        self,
        db: Session,
        *,
        db_obj: T,
        obj_in: Dict[str, Any]
    ) -> T:
        """Update a record"""
        pass
    
    @abstractmethod
    def delete(self, db: Session, *, id: Any) -> Optional[T]:
        """Delete a record"""
        pass
    
    @abstractmethod
    def count(self, db: Session, *, filters: Dict[str, Any] = None) -> int:
        """Count records"""
        pass
    
    @abstractmethod
    def exists(self, db: Session, *, id: Any) -> bool:
        """Check if record exists"""
        pass