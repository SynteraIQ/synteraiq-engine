"""
Entity Utilities

Provides utilities for safely working with SQLAlchemy entities.
"""

from typing import Dict, Any, Set, Type, Optional, List
from datetime import datetime
from decimal import Decimal
from uuid import UUID
from sqlalchemy import inspect
from sqlalchemy.orm import RelationshipProperty, ColumnProperty
from sqlalchemy.ext.hybrid import hybrid_property
import logging

logger = logging.getLogger(__name__)


class EntityUpdateHelper:
    """
    Helper class for safely updating SQLAlchemy entities.
    
    This class solves the common problem of updating entities with data
    that may contain non-column fields, relationships, or hybrid properties.
    """
    
    # Fields that should always be excluded from updates
    ALWAYS_EXCLUDE = {
        'id',  # Primary key should never be updated
        'created_at',  # Creation timestamp is immutable
        'created_by',  # Creator is immutable
    }
    
    # Fields that are handled specially
    AUDIT_FIELDS = {
        'updated_at',
        'updated_by',
        'deleted_at',
        'deleted_by'
    }
    
    @classmethod
    def get_column_names(cls, entity_class: Type[Any]) -> Set[str]:
        """
        Get all actual column names from an entity class.
        
        Args:
            entity_class: SQLAlchemy entity class
            
        Returns:
            Set of column names
        """
        mapper = inspect(entity_class)
        columns = set()
        
        for prop in mapper.iterate_properties:
            if isinstance(prop, ColumnProperty):
                # This is an actual database column
                columns.add(prop.key)
                
        return columns
    
    @classmethod
    def get_relationships(cls, entity_class: Type[Any]) -> Set[str]:
        """
        Get all relationship names from an entity class.
        
        Args:
            entity_class: SQLAlchemy entity class
            
        Returns:
            Set of relationship names
        """
        mapper = inspect(entity_class)
        relationships = set()
        
        for prop in mapper.iterate_properties:
            if isinstance(prop, RelationshipProperty):
                relationships.add(prop.key)
                
        return relationships
    
    @classmethod
    def get_hybrid_properties(cls, entity_class: Type[Any]) -> Set[str]:
        """
        Get all hybrid property names from an entity class.
        
        Args:
            entity_class: SQLAlchemy entity class
            
        Returns:
            Set of hybrid property names
        """
        hybrids = set()
        
        for attr_name in dir(entity_class):
            attr = getattr(entity_class, attr_name)
            if isinstance(attr, hybrid_property):
                hybrids.add(attr_name)
                
        return hybrids
    
    @classmethod
    def clean_update_data(
        cls,
        entity_class: Type[Any],
        update_data: Dict[str, Any],
        exclude_fields: Optional[Set[str]] = None,
        include_audit: bool = True
    ) -> Dict[str, Any]:
        """
        Clean update data to only include valid column fields.
        
        Args:
            entity_class: SQLAlchemy entity class
            update_data: Raw update data dictionary
            exclude_fields: Additional fields to exclude
            include_audit: Whether to include audit fields
            
        Returns:
            Cleaned dictionary with only valid column updates
        """
        # Get valid columns
        valid_columns = cls.get_column_names(entity_class)
        
        # Get relationships and hybrids to exclude
        relationships = cls.get_relationships(entity_class)
        hybrids = cls.get_hybrid_properties(entity_class)
        
        # Build exclusion set
        exclude = cls.ALWAYS_EXCLUDE.copy()
        exclude.update(relationships)
        exclude.update(hybrids)
        
        if not include_audit:
            exclude.update(cls.AUDIT_FIELDS)
            
        if exclude_fields:
            exclude.update(exclude_fields)
        
        # Clean the data
        cleaned_data = {}
        
        for key, value in update_data.items():
            # Skip excluded fields
            if key in exclude:
                logger.debug(f"Skipping excluded field: {key}")
                continue
                
            # Skip internal fields (starting with _)
            if key.startswith('_'):
                logger.debug(f"Skipping internal field: {key}")
                continue
                
            # Skip if not a valid column
            if key not in valid_columns:
                logger.debug(f"Skipping non-column field: {key}")
                continue
                
            # Include the field
            cleaned_data[key] = value
            
        logger.info(f"Cleaned update data: {len(update_data)} fields -> {len(cleaned_data)} fields")
        return cleaned_data
    
    @classmethod
    def prepare_update_data(
        cls,
        entity_class: Type[Any],
        update_data: Dict[str, Any],
        user_id: Optional[UUID] = None,
        exclude_fields: Optional[Set[str]] = None
    ) -> Dict[str, Any]:
        """
        Prepare update data with proper cleaning and audit fields.
        
        Args:
            entity_class: SQLAlchemy entity class
            update_data: Raw update data dictionary
            user_id: User performing the update
            exclude_fields: Additional fields to exclude
            
        Returns:
            Prepared dictionary ready for update
        """
        # Clean the data first
        cleaned_data = cls.clean_update_data(
            entity_class,
            update_data,
            exclude_fields,
            include_audit=False  # We'll add audit fields manually
        )
        
        # Add audit fields if user_id provided
        if user_id:
            cleaned_data['updated_by'] = user_id
            cleaned_data['updated_at'] = datetime.utcnow()
            
        return cleaned_data
    
    @classmethod
    def extract_special_fields(
        cls,
        update_data: Dict[str, Any],
        special_fields: Set[str]
    ) -> Dict[str, Any]:
        """
        Extract special fields that need separate handling.
        
        Args:
            update_data: Raw update data dictionary
            special_fields: Set of field names to extract
            
        Returns:
            Dictionary containing only the special fields
        """
        special_data = {}
        
        for field in special_fields:
            if field in update_data:
                special_data[field] = update_data[field]
                
        return special_data
    
    @classmethod
    def validate_data_types(
        cls,
        entity_class: Type[Any],
        data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validate and convert data types for entity columns.
        
        Args:
            entity_class: SQLAlchemy entity class
            data: Data dictionary to validate
            
        Returns:
            Validated data with proper types
        """
        mapper = inspect(entity_class)
        validated_data = {}
        
        for key, value in data.items():
            if value is None:
                validated_data[key] = None
                continue
                
            # Get column type
            try:
                prop = mapper.get_property(key)
                if isinstance(prop, ColumnProperty):
                    column = prop.columns[0]
                    column_type = column.type
                    
                    # Handle common type conversions
                    if hasattr(column_type, 'python_type'):
                        python_type = column_type.python_type
                        
                        if python_type == Decimal and not isinstance(value, Decimal):
                            validated_data[key] = Decimal(str(value))
                        elif python_type == datetime and isinstance(value, str):
                            validated_data[key] = datetime.fromisoformat(value)
                        elif python_type == UUID and isinstance(value, str):
                            validated_data[key] = UUID(value)
                        else:
                            validated_data[key] = value
                    else:
                        validated_data[key] = value
                else:
                    validated_data[key] = value
                    
            except Exception as e:
                logger.warning(f"Could not validate type for field {key}: {e}")
                validated_data[key] = value
                
        return validated_data


class BulkUpdateHelper:
    """
    Helper for bulk update operations.
    """
    
    @classmethod
    def prepare_bulk_update_data(
        cls,
        entity_class: Type[Any],
        updates: List[Dict[str, Any]],
        user_id: Optional[UUID] = None
    ) -> List[Dict[str, Any]]:
        """
        Prepare multiple update dictionaries for bulk operations.
        
        Args:
            entity_class: SQLAlchemy entity class
            updates: List of update dictionaries
            user_id: User performing the updates
            
        Returns:
            List of cleaned update dictionaries
        """
        prepared_updates = []
        
        for update_data in updates:
            prepared = EntityUpdateHelper.prepare_update_data(
                entity_class,
                update_data,
                user_id
            )
            prepared_updates.append(prepared)
            
        return prepared_updates