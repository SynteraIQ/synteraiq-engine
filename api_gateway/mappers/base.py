"""
Base Mapper for Entity to Contract/Response conversion

This module provides base classes to ensure ALL computed properties from entities
are properly mapped to API response contracts.

IMPORTANT: When creating a new mapper, always check the entity for @property methods
and ensure they are included in the response.
"""

from typing import Any, Dict, List, Optional, Type, TypeVar
from decimal import Decimal
from datetime import datetime, date
from uuid import UUID
import inspect

# Type variables for generic typing
EntityT = TypeVar('EntityT')
ResponseT = TypeVar('ResponseT')


class BaseMapper:
    """
    Base mapper class that ensures computed properties are not forgotten.
    
    Usage:
        class MyMapper(BaseMapper):
            @staticmethod
            def to_response(entity: MyEntity) -> MyResponse:
                # Call parent to get base mapping
                base_dict = BaseMapper.extract_base_fields(entity)
                
                # Add computed properties
                computed = BaseMapper.extract_computed_properties(entity)
                base_dict.update(computed)
                
                # Add any custom mappings
                base_dict['custom_field'] = entity.some_method()
                
                return MyResponse(**base_dict)
    """
    
    @staticmethod
    def extract_base_fields(entity: Any, exclude: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Extract all non-computed fields from an entity.
        
        Args:
            entity: The SQLAlchemy entity instance
            exclude: List of field names to exclude
            
        Returns:
            Dictionary of field names to values
        """
        exclude = exclude or []
        exclude.extend(['_sa_instance_state', 'metadata'])  # Always exclude SQLAlchemy internals
        
        result = {}
        
        # Get all attributes that are not methods or properties
        for key in dir(entity):
            if key.startswith('_') or key in exclude:
                continue
                
            try:
                attr = getattr(type(entity), key, None)
                
                # Skip if it's a method or property (we handle properties separately)
                if callable(attr) or isinstance(attr, property):
                    continue
                    
                # Get the actual value
                value = getattr(entity, key)
                
                # Convert types as needed
                result[key] = BaseMapper._convert_value(value)
                
            except Exception:
                # Skip attributes that can't be accessed
                continue
                
        return result
    
    @staticmethod
    def extract_computed_properties(
        entity: Any, 
        include_only: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Extract all @property computed fields from an entity.
        
        IMPORTANT: This ensures we don't miss computed properties that should
        be in the API response.
        
        Args:
            entity: The SQLAlchemy entity instance
            include_only: If provided, only include these properties
            exclude: List of property names to exclude
            
        Returns:
            Dictionary of computed property names to values
        """
        exclude = exclude or []
        result = {}
        
        # Get the entity class
        entity_class = type(entity)
        
        # Find all properties
        for name in dir(entity_class):
            if name.startswith('_'):
                continue
                
            # Check if it's a property
            attr = getattr(entity_class, name, None)
            if not isinstance(attr, property):
                continue
                
            # Apply filters
            if include_only and name not in include_only:
                continue
            if name in exclude:
                continue
                
            # Try to get the value
            try:
                value = getattr(entity, name)
                result[name] = BaseMapper._convert_value(value)
            except Exception as e:
                # Log warning but don't fail
                print(f"Warning: Could not extract property {name}: {e}")
                
        return result
    
    @staticmethod
    def _convert_value(value: Any) -> Any:
        """
        Convert SQLAlchemy/Python types to JSON-serializable types.
        
        Args:
            value: The value to convert
            
        Returns:
            JSON-serializable value
        """
        if value is None:
            return None
        elif isinstance(value, Decimal):
            return float(value)
        elif isinstance(value, (datetime, date)):
            return value.isoformat()
        elif isinstance(value, UUID):
            return str(value)
        elif isinstance(value, bytes):
            return value.decode('utf-8', errors='ignore')
        elif hasattr(value, '__dict__') and not isinstance(value, type):
            # Handle nested objects (but not classes)
            return {
                k: BaseMapper._convert_value(v) 
                for k, v in value.__dict__.items() 
                if not k.startswith('_')
            }
        elif isinstance(value, list):
            return [BaseMapper._convert_value(item) for item in value]
        elif isinstance(value, dict):
            return {k: BaseMapper._convert_value(v) for k, v in value.items()}
        else:
            return value
    
    @staticmethod
    def validate_mapping(
        entity_class: Type[Any],
        response_class: Type[Any],
        mapper_method: callable
    ) -> Dict[str, List[str]]:
        """
        Validate that all computed properties from entity are included in response.
        
        This is a development-time check to ensure mappers are complete.
        
        Args:
            entity_class: The entity class
            response_class: The response/contract class
            mapper_method: The mapper method to test
            
        Returns:
            Dictionary with validation results:
            - missing_properties: Properties in entity but not in response
            - missing_fields: Fields in entity but not in response
            - extra_in_response: Fields in response but not in entity
        """
        # Find all entity properties
        entity_properties = set()
        entity_fields = set()
        
        for name in dir(entity_class):
            if name.startswith('_'):
                continue
                
            attr = getattr(entity_class, name, None)
            if isinstance(attr, property):
                entity_properties.add(name)
            elif not callable(attr):
                entity_fields.add(name)
        
        # Get response fields
        response_fields = set()
        if hasattr(response_class, '__fields__'):  # Pydantic model
            response_fields = set(response_class.__fields__.keys())
        elif hasattr(response_class, '__dataclass_fields__'):  # Dataclass
            response_fields = set(response_class.__dataclass_fields__.keys())
        
        # Find what's missing
        all_entity_attrs = entity_properties | entity_fields
        
        return {
            'missing_properties': list(entity_properties - response_fields),
            'missing_fields': list(entity_fields - response_fields),
            'extra_in_response': list(response_fields - all_entity_attrs),
            'total_entity_properties': len(entity_properties),
            'total_entity_fields': len(entity_fields),
            'total_response_fields': len(response_fields)
        }
    
    @staticmethod
    def log_mapping_coverage(
        entity_class: Type[Any],
        response_class: Type[Any],
        mapper_name: str = "Mapper"
    ):
        """
        Log the mapping coverage for debugging.
        
        Args:
            entity_class: The entity class
            response_class: The response class
            mapper_name: Name of the mapper for logging
        """
        validation = BaseMapper.validate_mapping(
            entity_class, 
            response_class,
            None  # We're just checking structure, not testing the method
        )
        
        print(f"\n{'='*60}")
        print(f"Mapping Coverage Report: {mapper_name}")
        print(f"Entity: {entity_class.__name__} -> Response: {response_class.__name__}")
        print(f"{'='*60}")
        
        print(f"\nEntity has {validation['total_entity_properties']} properties, "
              f"{validation['total_entity_fields']} fields")
        print(f"Response has {validation['total_response_fields']} fields")
        
        if validation['missing_properties']:
            print(f"\n⚠️  Missing computed properties in response:")
            for prop in validation['missing_properties']:
                print(f"  - {prop}")
        else:
            print("\n✅ All computed properties are mapped")
        
        if validation['missing_fields']:
            print(f"\n⚠️  Missing entity fields in response:")
            for field in validation['missing_fields'][:10]:  # Limit to 10 for readability
                print(f"  - {field}")
            if len(validation['missing_fields']) > 10:
                print(f"  ... and {len(validation['missing_fields']) - 10} more")
        
        if validation['extra_in_response']:
            print(f"\nℹ️  Response fields not in entity (may be computed in mapper):")
            for field in validation['extra_in_response'][:10]:
                print(f"  - {field}")
        
        print(f"{'='*60}\n")