"""
Query Builder - Build SQLAlchemy queries for search operations
"""

from typing import Any, List, Dict, Optional, Type
from uuid import UUID
from sqlalchemy import Select, select, func, and_, or_
from sqlalchemy.orm import Query
from ..utils import TextSearchHelper, SortHelper
from ..constants import SearchOperator


class QueryBuilder:
    """Build complex search queries"""
    
    def __init__(self, model_class: Type[Any]):
        """
        Initialize query builder
        
        Args:
            model_class: SQLAlchemy model class
        """
        self.model_class = model_class
        self.base_query = None
        self.conditions = []
        self.joins = []
        self.sort_expressions = []
    
    def with_base_query(self, query: Select) -> 'QueryBuilder':
        """Set base query to build upon"""
        self.base_query = query
        return self
    
    def add_tenant_filter(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> 'QueryBuilder':
        """
        Add tenant isolation filters
        
        Args:
            account_id: Account ID for isolation
            workspace_id: Optional workspace ID
        """
        # Always add account filter first
        if hasattr(self.model_class, 'account_id'):
            self.conditions.append(self.model_class.account_id == account_id)
        
        # Add workspace filter if applicable
        if workspace_id and hasattr(self.model_class, 'workspace_id'):
            self.conditions.append(self.model_class.workspace_id == workspace_id)
        
        return self
    
    def add_text_search(
        self,
        fields: List[str],
        search_term: str,
        operator: str = "ilike"
    ) -> 'QueryBuilder':
        """
        Add text search condition
        
        Args:
            fields: Fields to search in
            search_term: Search term
            operator: Search operator (like/ilike)
        """
        if search_term and fields:
            condition = TextSearchHelper.build_text_search_condition(
                self.model_class,
                fields,
                search_term,
                operator
            )
            if condition is not None:
                self.conditions.append(condition)
        
        return self
    
    def add_filter(
        self,
        field_name: str,
        operator: str,
        value: Any
    ) -> 'QueryBuilder':
        """
        Add a single filter condition
        
        Args:
            field_name: Field to filter on
            operator: Filter operator
            value: Filter value
        """
        condition = self._build_filter_condition(field_name, operator, value)
        if condition is not None:
            self.conditions.append(condition)
        
        return self
    
    def add_filters(self, filters: List[Dict[str, Any]]) -> 'QueryBuilder':
        """
        Add multiple filter conditions
        
        Args:
            filters: List of filter dictionaries
        """
        for filter_item in filters:
            self.add_filter(
                filter_item.get('field'),
                filter_item.get('operator', 'eq'),
                filter_item.get('value')
            )
        
        return self
    
    def add_sorting(
        self,
        sort_by: str,
        sort_order: str = "desc",
        entity_name: Optional[str] = None
    ) -> 'QueryBuilder':
        """
        Add sorting to query
        
        Args:
            sort_by: Field to sort by
            sort_order: Sort order (asc/desc)
            entity_name: Entity name for defaults
        """
        expression = SortHelper.build_sort_expression(
            self.model_class,
            sort_by or "created_at",
            sort_order
        )
        if expression is not None:
            self.sort_expressions.append(expression)
        
        return self
    
    def add_join(self, join_class: Type[Any], condition: Any) -> 'QueryBuilder':
        """
        Add a join to the query
        
        Args:
            join_class: Class to join with
            condition: Join condition
        """
        self.joins.append((join_class, condition))
        return self
    
    def build(self) -> Select:
        """
        Build the final query
        
        Returns:
            SQLAlchemy Select statement
        """
        # Start with base query or create new one
        if self.base_query is not None:
            query = self.base_query
        else:
            query = select(self.model_class)
        
        # Apply joins
        for join_class, condition in self.joins:
            query = query.join(join_class, condition)
        
        # Apply conditions
        # IMPORTANT: When adding conditions to a query that already has WHERE clauses,
        # we need to add them as additional AND conditions, not replace them
        if self.conditions:
            for condition in self.conditions:
                query = query.where(condition)
        
        # Apply sorting
        for sort_expr in self.sort_expressions:
            query = query.order_by(sort_expr)
        
        return query
    
    def build_count_query(self) -> Select:
        """
        Build a count query
        
        Returns:
            SQLAlchemy Select statement for counting
        """
        # Build base query
        query = self.build()
        
        # Convert to count query
        # Remove order_by for performance
        query = query.order_by(None)
        
        # Create count query
        count_query = select(func.count()).select_from(query.subquery())
        
        return count_query
    
    def _build_filter_condition(
        self,
        field_name: str,
        operator: str,
        value: Any
    ) -> Optional[Any]:
        """
        Build a filter condition
        
        Args:
            field_name: Field name
            operator: Operator string
            value: Filter value
            
        Returns:
            SQLAlchemy condition or None
        """
        if not field_name or not hasattr(self.model_class, field_name):
            return None
        
        field = getattr(self.model_class, field_name)
        
        try:
            op = SearchOperator(operator)
        except ValueError:
            op = SearchOperator.EQUALS  # Default to equals
        
        # Build condition based on operator
        if op == SearchOperator.EQUALS:
            return field == value
        elif op == SearchOperator.NOT_EQUALS:
            return field != value
        elif op == SearchOperator.GREATER_THAN:
            return field > value
        elif op == SearchOperator.LESS_THAN:
            return field < value
        elif op == SearchOperator.GREATER_THAN_OR_EQUAL:
            return field >= value
        elif op == SearchOperator.LESS_THAN_OR_EQUAL:
            return field <= value
        elif op == SearchOperator.IN:
            return field.in_(value if isinstance(value, list) else [value])
        elif op == SearchOperator.NOT_IN:
            return ~field.in_(value if isinstance(value, list) else [value])
        elif op == SearchOperator.LIKE:
            return field.like(f"%{value}%")
        elif op == SearchOperator.ILIKE:
            return field.ilike(f"%{value}%")
        elif op == SearchOperator.STARTS_WITH:
            return field.ilike(f"{value}%")
        elif op == SearchOperator.ENDS_WITH:
            return field.ilike(f"%{value}")
        elif op == SearchOperator.CONTAINS:
            return field.ilike(f"%{value}%")
        elif op == SearchOperator.BETWEEN:
            if isinstance(value, (list, tuple)) and len(value) == 2:
                return field.between(value[0], value[1])
        elif op == SearchOperator.IS_NULL:
            return field.is_(None)
        elif op == SearchOperator.IS_NOT_NULL:
            return field.isnot(None)
        
        return None