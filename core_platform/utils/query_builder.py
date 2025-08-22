"""
Query builder utilities for complex database queries.

Provides fluent interface for building queries.
"""

from typing import TypeVar, Type, Optional, List, Dict, Any, Union
from datetime import datetime, date
from uuid import UUID

from sqlalchemy import select, and_, or_, not_, func, text
from sqlalchemy.sql import Select
from sqlalchemy.orm import Query

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar('T')


class QueryBuilder:
    """
    Fluent query builder for complex queries.
    
    Usage:
        query = (QueryBuilder(User)
            .filter(status='ACTIVE')
            .filter_like('email', '@example.com')
            .filter_between('created_at', start_date, end_date)
            .order_by('created_at', 'desc')
            .paginate(page=1, size=20)
            .build())
    """
    
    def __init__(self, model: Type[T]):
        self.model = model
        self.query = select(model)
        self.conditions = []
        self.joins = []
        self.order_by_clauses = []
        self.group_by_clauses = []
        self.having_clauses = []
        self._limit = None
        self._offset = None
        self._distinct = False
    
    def filter(self, **kwargs) -> 'QueryBuilder':
        """
        Add equality filters.
        
        Args:
            **kwargs: Field=value filters
            
        Returns:
            Self for chaining
        """
        for field, value in kwargs.items():
            if hasattr(self.model, field):
                if value is None:
                    self.conditions.append(getattr(self.model, field).is_(None))
                elif isinstance(value, list):
                    self.conditions.append(getattr(self.model, field).in_(value))
                else:
                    self.conditions.append(getattr(self.model, field) == value)
            else:
                logger.warning(f"Field {field} not found on {self.model.__name__}")
        
        return self
    
    def filter_not(self, **kwargs) -> 'QueryBuilder':
        """
        Add NOT equality filters.
        
        Args:
            **kwargs: Field=value filters to negate
            
        Returns:
            Self for chaining
        """
        for field, value in kwargs.items():
            if hasattr(self.model, field):
                if value is None:
                    self.conditions.append(getattr(self.model, field).isnot(None))
                elif isinstance(value, list):
                    self.conditions.append(~getattr(self.model, field).in_(value))
                else:
                    self.conditions.append(getattr(self.model, field) != value)
        
        return self
    
    def filter_like(self, field: str, pattern: str, case_sensitive: bool = True) -> 'QueryBuilder':
        """
        Add LIKE filter.
        
        Args:
            field: Field name
            pattern: Pattern to match (% wildcards supported)
            case_sensitive: Case sensitive match
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, field):
            if case_sensitive:
                self.conditions.append(getattr(self.model, field).like(pattern))
            else:
                self.conditions.append(getattr(self.model, field).ilike(pattern))
        
        return self
    
    def filter_contains(self, field: str, value: str, case_sensitive: bool = False) -> 'QueryBuilder':
        """
        Add contains filter.
        
        Args:
            field: Field name
            value: Value to search for
            case_sensitive: Case sensitive search
            
        Returns:
            Self for chaining
        """
        pattern = f"%{value}%"
        return self.filter_like(field, pattern, case_sensitive)
    
    def filter_starts_with(self, field: str, value: str) -> 'QueryBuilder':
        """
        Add starts with filter.
        
        Args:
            field: Field name
            value: Prefix to match
            
        Returns:
            Self for chaining
        """
        return self.filter_like(field, f"{value}%")
    
    def filter_ends_with(self, field: str, value: str) -> 'QueryBuilder':
        """
        Add ends with filter.
        
        Args:
            field: Field name
            value: Suffix to match
            
        Returns:
            Self for chaining
        """
        return self.filter_like(field, f"%{value}")
    
    def filter_gt(self, field: str, value: Any) -> 'QueryBuilder':
        """
        Add greater than filter.
        
        Args:
            field: Field name
            value: Value to compare
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, field):
            self.conditions.append(getattr(self.model, field) > value)
        return self
    
    def filter_gte(self, field: str, value: Any) -> 'QueryBuilder':
        """
        Add greater than or equal filter.
        
        Args:
            field: Field name
            value: Value to compare
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, field):
            self.conditions.append(getattr(self.model, field) >= value)
        return self
    
    def filter_lt(self, field: str, value: Any) -> 'QueryBuilder':
        """
        Add less than filter.
        
        Args:
            field: Field name
            value: Value to compare
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, field):
            self.conditions.append(getattr(self.model, field) < value)
        return self
    
    def filter_lte(self, field: str, value: Any) -> 'QueryBuilder':
        """
        Add less than or equal filter.
        
        Args:
            field: Field name
            value: Value to compare
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, field):
            self.conditions.append(getattr(self.model, field) <= value)
        return self
    
    def filter_between(self, field: str, start: Any, end: Any) -> 'QueryBuilder':
        """
        Add between filter.
        
        Args:
            field: Field name
            start: Start value (inclusive)
            end: End value (inclusive)
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, field):
            self.conditions.append(
                and_(
                    getattr(self.model, field) >= start,
                    getattr(self.model, field) <= end
                )
            )
        return self
    
    def filter_or(self, *conditions) -> 'QueryBuilder':
        """
        Add OR conditions.
        
        Args:
            *conditions: Conditions to OR together
            
        Returns:
            Self for chaining
        """
        if conditions:
            self.conditions.append(or_(*conditions))
        return self
    
    def filter_and(self, *conditions) -> 'QueryBuilder':
        """
        Add AND conditions.
        
        Args:
            *conditions: Conditions to AND together
            
        Returns:
            Self for chaining
        """
        if conditions:
            self.conditions.append(and_(*conditions))
        return self
    
    def filter_soft_delete(self, include_deleted: bool = False) -> 'QueryBuilder':
        """
        Handle soft delete filtering.
        
        Args:
            include_deleted: Include deleted records
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, 'deleted_at') and not include_deleted:
            self.conditions.append(self.model.deleted_at.is_(None))
        return self
    
    def filter_active(self) -> 'QueryBuilder':
        """
        Filter for active records.
        
        Returns:
            Self for chaining
        """
        if hasattr(self.model, 'status'):
            self.conditions.append(self.model.status == 'ACTIVE')
        if hasattr(self.model, 'is_active'):
            self.conditions.append(self.model.is_active == True)
        return self.filter_soft_delete()
    
    def filter_by_date(
        self,
        field: str,
        date_value: Optional[Union[datetime, date]] = None,
        operator: str = "="
    ) -> 'QueryBuilder':
        """
        Filter by date.
        
        Args:
            field: Date field name
            date_value: Date to compare (None for today)
            operator: Comparison operator (=, >, <, >=, <=)
            
        Returns:
            Self for chaining
        """
        if date_value is None:
            date_value = datetime.utcnow().date()
        
        if hasattr(self.model, field):
            field_attr = getattr(self.model, field)
            
            if operator == "=":
                # For equality, check date range
                if isinstance(date_value, date):
                    start = datetime.combine(date_value, datetime.min.time())
                    end = datetime.combine(date_value, datetime.max.time())
                    self.conditions.append(and_(field_attr >= start, field_attr <= end))
                else:
                    self.conditions.append(field_attr == date_value)
            elif operator == ">":
                self.conditions.append(field_attr > date_value)
            elif operator == "<":
                self.conditions.append(field_attr < date_value)
            elif operator == ">=":
                self.conditions.append(field_attr >= date_value)
            elif operator == "<=":
                self.conditions.append(field_attr <= date_value)
        
        return self
    
    def order_by(self, field: str, direction: str = 'asc') -> 'QueryBuilder':
        """
        Add order by clause.
        
        Args:
            field: Field to order by
            direction: 'asc' or 'desc'
            
        Returns:
            Self for chaining
        """
        if hasattr(self.model, field):
            from sqlalchemy import desc, asc
            order_func = desc if direction.lower() == 'desc' else asc
            self.order_by_clauses.append(order_func(getattr(self.model, field)))
        return self
    
    def group_by(self, *fields) -> 'QueryBuilder':
        """
        Add group by clause.
        
        Args:
            *fields: Fields to group by
            
        Returns:
            Self for chaining
        """
        for field in fields:
            if hasattr(self.model, field):
                self.group_by_clauses.append(getattr(self.model, field))
        return self
    
    def having(self, condition) -> 'QueryBuilder':
        """
        Add having clause.
        
        Args:
            condition: Having condition
            
        Returns:
            Self for chaining
        """
        self.having_clauses.append(condition)
        return self
    
    def distinct(self, on_field: Optional[str] = None) -> 'QueryBuilder':
        """
        Add distinct clause.
        
        Args:
            on_field: Optional field for DISTINCT ON
            
        Returns:
            Self for chaining
        """
        self._distinct = True
        if on_field and hasattr(self.model, on_field):
            self.query = self.query.distinct(getattr(self.model, on_field))
        else:
            self.query = self.query.distinct()
        return self
    
    def limit(self, limit: int) -> 'QueryBuilder':
        """
        Set limit.
        
        Args:
            limit: Maximum results
            
        Returns:
            Self for chaining
        """
        self._limit = limit
        return self
    
    def offset(self, offset: int) -> 'QueryBuilder':
        """
        Set offset.
        
        Args:
            offset: Results to skip
            
        Returns:
            Self for chaining
        """
        self._offset = offset
        return self
    
    def paginate(self, page: int = 1, size: int = 20) -> 'QueryBuilder':
        """
        Add pagination.
        
        Args:
            page: Page number (1-based)
            size: Page size
            
        Returns:
            Self for chaining
        """
        self._limit = size
        self._offset = (page - 1) * size
        return self
    
    def build(self) -> Select:
        """
        Build the final query.
        
        Returns:
            SQLAlchemy query
        """
        # Apply conditions
        if self.conditions:
            self.query = self.query.where(and_(*self.conditions))
        
        # Apply order by
        if self.order_by_clauses:
            self.query = self.query.order_by(*self.order_by_clauses)
        
        # Apply group by
        if self.group_by_clauses:
            self.query = self.query.group_by(*self.group_by_clauses)
        
        # Apply having
        if self.having_clauses:
            self.query = self.query.having(and_(*self.having_clauses))
        
        # Apply limit/offset
        if self._offset is not None:
            self.query = self.query.offset(self._offset)
        if self._limit is not None:
            self.query = self.query.limit(self._limit)
        
        logger.debug(f"Built query for {self.model.__name__}")
        return self.query


class AggregateBuilder:
    """
    Builder for aggregate queries.
    
    Usage:
        result = await (AggregateBuilder(Order, session)
            .count('id', 'total_orders')
            .sum('amount', 'total_revenue')
            .avg('amount', 'avg_order_value')
            .filter(status='COMPLETED')
            .group_by('customer_id')
            .execute())
    """
    
    def __init__(self, model: Type[T], session):
        self.model = model
        self.session = session
        self.aggregates = []
        self.conditions = []
        self.group_by_fields = []
    
    def count(self, field: str = 'id', alias: str = 'count') -> 'AggregateBuilder':
        """Add COUNT aggregate."""
        if hasattr(self.model, field):
            self.aggregates.append(
                func.count(getattr(self.model, field)).label(alias)
            )
        return self
    
    def sum(self, field: str, alias: str = 'sum') -> 'AggregateBuilder':
        """Add SUM aggregate."""
        if hasattr(self.model, field):
            self.aggregates.append(
                func.sum(getattr(self.model, field)).label(alias)
            )
        return self
    
    def avg(self, field: str, alias: str = 'avg') -> 'AggregateBuilder':
        """Add AVG aggregate."""
        if hasattr(self.model, field):
            self.aggregates.append(
                func.avg(getattr(self.model, field)).label(alias)
            )
        return self
    
    def min(self, field: str, alias: str = 'min') -> 'AggregateBuilder':
        """Add MIN aggregate."""
        if hasattr(self.model, field):
            self.aggregates.append(
                func.min(getattr(self.model, field)).label(alias)
            )
        return self
    
    def max(self, field: str, alias: str = 'max') -> 'AggregateBuilder':
        """Add MAX aggregate."""
        if hasattr(self.model, field):
            self.aggregates.append(
                func.max(getattr(self.model, field)).label(alias)
            )
        return self
    
    def filter(self, **kwargs) -> 'AggregateBuilder':
        """Add filters."""
        for field, value in kwargs.items():
            if hasattr(self.model, field):
                self.conditions.append(getattr(self.model, field) == value)
        return self
    
    def group_by(self, *fields) -> 'AggregateBuilder':
        """Add group by."""
        for field in fields:
            if hasattr(self.model, field):
                field_attr = getattr(self.model, field)
                self.group_by_fields.append(field_attr)
                # Also select the field
                self.aggregates.insert(0, field_attr)
        return self
    
    async def execute(self) -> List[Dict[str, Any]]:
        """Execute aggregate query."""
        if not self.aggregates:
            return []
        
        query = select(*self.aggregates)
        
        if self.conditions:
            query = query.where(and_(*self.conditions))
        
        if self.group_by_fields:
            query = query.group_by(*self.group_by_fields)
        
        result = await self.session.execute(query)
        return [dict(row) for row in result]