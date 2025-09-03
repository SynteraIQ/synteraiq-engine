"""
Result Transformer - Transform search results for API responses
"""

from typing import List, Dict, Any, Optional, Callable, Type
from datetime import datetime, date
from uuid import UUID
from decimal import Decimal


class ResultTransformer:
    """Transform search results into response format"""
    
    @staticmethod
    def transform_entity_to_dict(
        entity: Any,
        fields: Optional[List[str]] = None,
        exclude_fields: Optional[List[str]] = None,
        custom_transformers: Optional[Dict[str, Callable]] = None
    ) -> Dict[str, Any]:
        """
        Transform SQLAlchemy entity to dictionary
        
        Args:
            entity: SQLAlchemy entity instance
            fields: Fields to include (None = all)
            exclude_fields: Fields to exclude
            custom_transformers: Custom field transformers
            
        Returns:
            Dictionary representation
        """
        result = {}
        
        # Get all columns from entity
        if hasattr(entity, '__table__'):
            columns = entity.__table__.columns.keys()
        else:
            columns = []
        
        # Add computed properties if they exist
        if hasattr(entity, '__class__'):
            for attr_name in dir(entity.__class__):
                attr = getattr(entity.__class__, attr_name)
                if isinstance(attr, property):
                    columns.append(attr_name)
        
        # Filter fields
        if fields:
            columns = [c for c in columns if c in fields]
        
        if exclude_fields:
            columns = [c for c in columns if c not in exclude_fields]
        
        # Transform each field
        for col_name in columns:
            if hasattr(entity, col_name):
                value = getattr(entity, col_name)
                
                # Apply custom transformer if available
                if custom_transformers and col_name in custom_transformers:
                    result[col_name] = custom_transformers[col_name](value)
                else:
                    result[col_name] = ResultTransformer.serialize_value(value)
        
        return result
    
    @staticmethod
    def serialize_value(value: Any) -> Any:
        """
        Serialize a value for JSON response
        
        Args:
            value: Value to serialize
            
        Returns:
            Serialized value
        """
        if value is None:
            return None
        elif isinstance(value, (datetime, date)):
            return value.isoformat()
        elif isinstance(value, UUID):
            return str(value)
        elif isinstance(value, Decimal):
            return float(value)
        elif isinstance(value, bytes):
            return value.decode('utf-8', errors='ignore')
        elif hasattr(value, 'model_dump'):
            # Pydantic model
            return value.model_dump()
        elif hasattr(value, '__dict__'):
            # Custom object - be careful with this
            return {k: ResultTransformer.serialize_value(v) 
                   for k, v in value.__dict__.items() 
                   if not k.startswith('_')}
        elif isinstance(value, list):
            return [ResultTransformer.serialize_value(item) for item in value]
        elif isinstance(value, dict):
            return {k: ResultTransformer.serialize_value(v) for k, v in value.items()}
        else:
            return value
    
    @staticmethod
    def transform_list(
        entities: List[Any],
        transformer_func: Optional[Callable] = None,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """
        Transform a list of entities
        
        Args:
            entities: List of entities
            transformer_func: Custom transformer function
            **kwargs: Additional arguments for transformer
            
        Returns:
            List of dictionaries
        """
        if transformer_func:
            return [transformer_func(entity, **kwargs) for entity in entities]
        else:
            return [ResultTransformer.transform_entity_to_dict(entity, **kwargs) 
                   for entity in entities]
    
    @staticmethod
    def add_computed_fields(
        result: Dict[str, Any],
        entity: Any,
        computed_fields: Dict[str, Callable]
    ) -> Dict[str, Any]:
        """
        Add computed fields to result
        
        Args:
            result: Existing result dictionary
            entity: Source entity
            computed_fields: Map of field names to compute functions
            
        Returns:
            Result with computed fields added
        """
        for field_name, compute_func in computed_fields.items():
            try:
                result[field_name] = compute_func(entity)
            except Exception:
                result[field_name] = None
        
        return result
    
    @staticmethod
    def format_search_response(
        items: List[Dict[str, Any]],
        pagination_metadata: Dict[str, Any],
        search_metadata: Optional[Dict[str, Any]] = None,
        additional_metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Format complete search response
        
        Args:
            items: List of result items
            pagination_metadata: Pagination information
            search_metadata: Search-specific metadata
            additional_metadata: Any additional metadata
            
        Returns:
            Formatted response dictionary
        """
        response = {
            "items": items,
            "pagination": pagination_metadata
        }
        
        # Add metadata sections
        metadata = {}
        
        if search_metadata:
            metadata["search"] = search_metadata
        
        if additional_metadata:
            metadata.update(additional_metadata)
        
        if metadata:
            response["metadata"] = metadata
        
        return response
    
    @staticmethod
    def apply_field_mapping(
        data: Dict[str, Any],
        field_mapping: Dict[str, str]
    ) -> Dict[str, Any]:
        """
        Apply field name mapping to transform keys
        
        Args:
            data: Original data dictionary
            field_mapping: Map of original_name -> new_name
            
        Returns:
            Data with renamed fields
        """
        result = {}
        for original_key, value in data.items():
            new_key = field_mapping.get(original_key, original_key)
            result[new_key] = value
        
        return result
    
    @staticmethod
    def nest_related_data(
        result: Dict[str, Any],
        related_data: Dict[str, Any],
        nest_under: str
    ) -> Dict[str, Any]:
        """
        Nest related data under a specific key
        
        Args:
            result: Main result dictionary
            related_data: Related data to nest
            nest_under: Key to nest under
            
        Returns:
            Result with nested data
        """
        result[nest_under] = related_data
        return result
    
    @staticmethod
    def flatten_nested_data(
        data: Dict[str, Any],
        separator: str = "_"
    ) -> Dict[str, Any]:
        """
        Flatten nested dictionary structure
        
        Args:
            data: Nested dictionary
            separator: Separator for flattened keys
            
        Returns:
            Flattened dictionary
        """
        result = {}
        
        def flatten(obj, prefix=""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    new_key = f"{prefix}{separator}{key}" if prefix else key
                    flatten(value, new_key)
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    new_key = f"{prefix}{separator}{i}" if prefix else str(i)
                    flatten(item, new_key)
            else:
                result[prefix] = obj
        
        flatten(data)
        return result