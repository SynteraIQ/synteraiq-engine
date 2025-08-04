"""
CRUD Repository - Generic CRUD operations implementation
"""

from typing import TypeVar, Optional, List, Dict, Any, Union
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from .base_repository import BaseRepository

T = TypeVar('T')


class CRUDRepository(BaseRepository[T]):
    """
    Generic CRUD repository implementation
    Provides standard Create, Read, Update, Delete operations
    """
    
    def create(self, db: Session, obj_in: Union[Dict[str, Any], T]) -> T:
        """Create a new record"""
        if isinstance(obj_in, dict):
            db_obj = self.model(**obj_in)
        else:
            db_obj = obj_in
        
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj
    
    def get(self, db: Session, id: Any) -> Optional[T]:
        """Get a record by ID"""
        return db.query(self.model).filter(self.model.id == id).first()
    
    def get_by(self, db: Session, **kwargs) -> Optional[T]:
        """Get a record by arbitrary fields"""
        return db.query(self.model).filter_by(**kwargs).first()
    
    def get_multi(
        self,
        db: Session,
        *,
        skip: int = 0,
        limit: int = 100,
        filters: Dict[str, Any] = None,
        order_by: str = None
    ) -> List[T]:
        """Get multiple records with filtering and pagination"""
        query = db.query(self.model)
        
        # Apply filters
        if filters:
            for key, value in filters.items():
                if hasattr(self.model, key):
                    if isinstance(value, list):
                        # IN clause for lists
                        query = query.filter(getattr(self.model, key).in_(value))
                    elif isinstance(value, dict):
                        # Complex filters (e.g., {"gte": 10, "lte": 20})
                        query = self._apply_complex_filter(query, key, value)
                    else:
                        # Exact match
                        query = query.filter(getattr(self.model, key) == value)
        
        # Apply ordering
        if order_by:
            if order_by.startswith('-'):
                # Descending order
                field = order_by[1:]
                query = query.order_by(getattr(self.model, field).desc())
            else:
                # Ascending order
                query = query.order_by(getattr(self.model, order_by))
        
        # Apply pagination
        return query.offset(skip).limit(limit).all()
    
    def update(
        self,
        db: Session,
        *,
        db_obj: T,
        obj_in: Union[Dict[str, Any], T]
    ) -> T:
        """Update a record"""
        if isinstance(obj_in, dict):
            update_data = obj_in
        else:
            update_data = obj_in.dict(exclude_unset=True)
        
        for field, value in update_data.items():
            if hasattr(db_obj, field):
                setattr(db_obj, field, value)
        
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj
    
    def delete(self, db: Session, *, id: Any) -> Optional[T]:
        """Delete a record"""
        obj = self.get(db, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj
    
    def count(self, db: Session, *, filters: Dict[str, Any] = None) -> int:
        """Count records"""
        query = db.query(self.model)
        
        if filters:
            for key, value in filters.items():
                if hasattr(self.model, key):
                    query = query.filter(getattr(self.model, key) == value)
        
        return query.count()
    
    def exists(self, db: Session, *, id: Any) -> bool:
        """Check if record exists"""
        return db.query(
            db.query(self.model).filter(self.model.id == id).exists()
        ).scalar()
    
    def _apply_complex_filter(self, query, field: str, conditions: Dict[str, Any]):
        """Apply complex filters like gte, lte, contains, etc."""
        field_attr = getattr(self.model, field)
        
        for op, value in conditions.items():
            if op == 'gte':
                query = query.filter(field_attr >= value)
            elif op == 'gt':
                query = query.filter(field_attr > value)
            elif op == 'lte':
                query = query.filter(field_attr <= value)
            elif op == 'lt':
                query = query.filter(field_attr < value)
            elif op == 'ne':
                query = query.filter(field_attr != value)
            elif op == 'contains':
                query = query.filter(field_attr.contains(value))
            elif op == 'icontains':
                query = query.filter(field_attr.ilike(f'%{value}%'))
            elif op == 'startswith':
                query = query.filter(field_attr.startswith(value))
            elif op == 'endswith':
                query = query.filter(field_attr.endswith(value))
        
        return query