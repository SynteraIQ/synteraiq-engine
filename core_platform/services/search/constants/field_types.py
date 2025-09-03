"""
Field Types - Defines field types for search operations
"""

from enum import Enum
from typing import Dict, List, Any


class FieldType(str, Enum):
    """Enumeration of field types for search operations"""
    
    STRING = "string"
    TEXT = "text"
    INTEGER = "integer"
    FLOAT = "float"
    DECIMAL = "decimal"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    UUID = "uuid"
    JSON = "json"
    ENUM = "enum"
    ARRAY = "array"
    
    @classmethod
    def get_text_types(cls) -> List[str]:
        """Get text-based field types"""
        return [cls.STRING.value, cls.TEXT.value]
    
    @classmethod
    def get_numeric_types(cls) -> List[str]:
        """Get numeric field types"""
        return [cls.INTEGER.value, cls.FLOAT.value, cls.DECIMAL.value]
    
    @classmethod
    def get_temporal_types(cls) -> List[str]:
        """Get date/time field types"""
        return [cls.DATE.value, cls.DATETIME.value]
    
    def get_allowed_operators(self) -> List[str]:
        """Get allowed operators for this field type"""
        from .operators import SearchOperator
        
        if self in [self.STRING, self.TEXT]:
            return SearchOperator.get_text_operators()
        elif self in [self.INTEGER, self.FLOAT, self.DECIMAL]:
            return SearchOperator.get_numeric_operators()
        elif self in [self.DATE, self.DATETIME]:
            return SearchOperator.get_date_operators()
        elif self == self.BOOLEAN:
            return SearchOperator.get_boolean_operators()
        else:
            # Default to equality operators
            return [
                SearchOperator.EQUALS.value,
                SearchOperator.NOT_EQUALS.value,
                SearchOperator.IS_NULL.value,
                SearchOperator.IS_NOT_NULL.value,
            ]
    
    def validate_value(self, value: Any) -> bool:
        """Validate if a value is appropriate for this field type"""
        if value is None:
            return True
        
        try:
            if self in [self.STRING, self.TEXT]:
                return isinstance(value, str)
            elif self == self.INTEGER:
                return isinstance(value, int) or (isinstance(value, str) and value.isdigit())
            elif self in [self.FLOAT, self.DECIMAL]:
                return isinstance(value, (int, float)) or (isinstance(value, str) and self._is_numeric(value))
            elif self == self.BOOLEAN:
                return isinstance(value, bool) or value in ["true", "false", "True", "False", 0, 1]
            elif self == self.UUID:
                import uuid
                if isinstance(value, str):
                    uuid.UUID(value)
                return True
            else:
                return True  # Accept for now, specific validation can be added
        except:
            return False
    
    @staticmethod
    def _is_numeric(value: str) -> bool:
        """Check if string value is numeric"""
        try:
            float(value)
            return True
        except ValueError:
            return False


# Field type mappings for common SQLAlchemy types
SQLALCHEMY_TYPE_MAP: Dict[str, FieldType] = {
    "String": FieldType.STRING,
    "Text": FieldType.TEXT,
    "Integer": FieldType.INTEGER,
    "BigInteger": FieldType.INTEGER,
    "SmallInteger": FieldType.INTEGER,
    "Float": FieldType.FLOAT,
    "Numeric": FieldType.DECIMAL,
    "Decimal": FieldType.DECIMAL,
    "Boolean": FieldType.BOOLEAN,
    "Date": FieldType.DATE,
    "DateTime": FieldType.DATETIME,
    "UUID": FieldType.UUID,
    "JSON": FieldType.JSON,
    "JSONB": FieldType.JSON,
    "Enum": FieldType.ENUM,
    "ARRAY": FieldType.ARRAY,
}