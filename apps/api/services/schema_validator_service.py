from typing import Dict, List, Any, Tuple, Optional
from datetime import datetime
import logging
from uuid import UUID

from config.upload_schemas import (
    get_schema, get_required_fields, get_optional_fields, 
    get_field_definition, validate_schema_exists,
    UploadSchema, FieldDefinition, FieldType, ValidationRule
)

logger = logging.getLogger(__name__)


class SchemaValidatorService:
    """Service for validating upload data against schemas"""
    
    def __init__(self):
        pass
    
    def validate_upload_data(self, schema_key: str, data: Dict[str, Any]) -> Tuple[bool, List[str], Dict[str, Any]]:
        """
        Validate upload data against schema
        
        Returns:
            Tuple of (is_valid, error_messages, transformed_data)
        """
        if not validate_schema_exists(schema_key):
            return False, [f"Schema '{schema_key}' not found"], {}
        
        schema = get_schema(schema_key)
        if not schema:
            return False, [f"Schema '{schema_key}' not found"], {}
        
        errors = []
        transformed_data = {}
        
        # Validate required fields
        for field_name in schema.required_fields:
            if field_name not in data or data[field_name] is None:
                errors.append(f"Required field '{field_name}' is missing")
                continue
            
            # Validate and transform field
            field_valid, field_errors, field_value = self._validate_field(
                schema_key, field_name, data[field_name]
            )
            
            if not field_valid:
                errors.extend(field_errors)
            else:
                transformed_data[field_name] = field_value
        
        # Validate optional fields
        for field_name in schema.optional_fields:
            if field_name in data and data[field_name] is not None:
                field_valid, field_errors, field_value = self._validate_field(
                    schema_key, field_name, data[field_name]
                )
                
                if not field_valid:
                    errors.extend(field_errors)
                else:
                    transformed_data[field_name] = field_value
        
        # Check for extra fields if strict mode is enabled
        if schema.validation_config.get("strict_mode", False):
            allowed_fields = set(schema.required_fields + schema.optional_fields)
            extra_fields = set(data.keys()) - allowed_fields
            if extra_fields:
                errors.append(f"Extra fields not allowed: {', '.join(extra_fields)}")
        
        return len(errors) == 0, errors, transformed_data
    
    def _validate_field(self, schema_key: str, field_name: str, value: Any) -> Tuple[bool, List[str], Any]:
        """Validate a single field according to its definition"""
        field_def = get_field_definition(schema_key, field_name)
        if not field_def:
            return False, [f"Field definition not found for '{field_name}'"], value
        
        errors = []
        transformed_value = value
        
        # Apply field type validation
        type_valid, type_errors, type_value = self._validate_field_type(field_def, value)
        if not type_valid:
            errors.extend(type_errors)
        else:
            transformed_value = type_value
        
        # Apply validation rules
        for rule, rule_value in field_def.validation_rules.items():
            rule_valid, rule_errors = self._apply_validation_rule(rule, rule_value, transformed_value, field_def)
            if not rule_valid:
                errors.extend(rule_errors)
        
        # Apply transform function if specified
        if field_def.transform_function and transformed_value is not None:
            transform_valid, transform_errors, transform_value = self._apply_transform_function(
                field_def.transform_function, transformed_value, field_def
            )
            if not transform_valid:
                errors.extend(transform_errors)
            else:
                transformed_value = transform_value
        
        return len(errors) == 0, errors, transformed_value
    
    def _validate_field_type(self, field_def: FieldDefinition, value: Any) -> Tuple[bool, List[str], Any]:
        """Validate field type and perform basic type conversion"""
        errors = []
        
        if value is None:
            if field_def.required:
                errors.append(f"Field '{field_def.name}' is required")
            return len(errors) == 0, errors, field_def.default_value
        
        try:
            if field_def.type == FieldType.STRING:
                if not isinstance(value, str):
                    value = str(value)
            
            elif field_def.type == FieldType.INTEGER:
                if not isinstance(value, int):
                    value = int(float(value))
            
            elif field_def.type == FieldType.FLOAT:
                if not isinstance(value, float):
                    value = float(value)
            
            elif field_def.type == FieldType.BOOLEAN:
                if isinstance(value, str):
                    value = value.lower() in ['true', 'yes', '1', 'y']
                elif isinstance(value, (int, float)):
                    value = bool(value)
                elif not isinstance(value, bool):
                    errors.append(f"Field '{field_def.name}' must be a boolean")
            
            elif field_def.type == FieldType.DATE:
                if isinstance(value, str):
                    # Date parsing will be handled by transform function
                    pass
                elif not isinstance(value, datetime):
                    errors.append(f"Field '{field_def.name}' must be a valid date")
            
            elif field_def.type == FieldType.ENUM:
                if isinstance(value, str):
                    value = value.lower()
                if value not in field_def.enum_values:
                    errors.append(f"Field '{field_def.name}' must be one of: {', '.join(field_def.enum_values)}")
            
            elif field_def.type == FieldType.CURRENCY:
                if isinstance(value, str):
                    # Currency parsing will be handled by transform function
                    pass
                elif not isinstance(value, (int, float)):
                    errors.append(f"Field '{field_def.name}' must be a valid number")
            
        except (ValueError, TypeError) as e:
            errors.append(f"Field '{field_def.name}' type conversion failed: {str(e)}")
        
        return len(errors) == 0, errors, value
    
    def _apply_validation_rule(self, rule: str, rule_value: Any, value: Any, field_def: FieldDefinition) -> Tuple[bool, List[str]]:
        """Apply a specific validation rule"""
        errors = []
        
        if value is None:
            return True, errors
        
        if rule == ValidationRule.MIN_LENGTH:
            if isinstance(value, str) and len(value) < rule_value:
                errors.append(f"Field '{field_def.name}' must be at least {rule_value} characters long")
        
        elif rule == ValidationRule.MAX_LENGTH:
            if isinstance(value, str) and len(value) > rule_value:
                errors.append(f"Field '{field_def.name}' must be at most {rule_value} characters long")
        
        elif rule == ValidationRule.MIN_VALUE:
            if isinstance(value, (int, float)) and value < rule_value:
                errors.append(f"Field '{field_def.name}' must be at least {rule_value}")
        
        elif rule == ValidationRule.MAX_VALUE:
            if isinstance(value, (int, float)) and value > rule_value:
                errors.append(f"Field '{field_def.name}' must be at most {rule_value}")
        
        elif rule == ValidationRule.PATTERN:
            import re
            if isinstance(value, str) and not re.match(rule_value, value):
                errors.append(f"Field '{field_def.name}' does not match required pattern")
        
        return len(errors) == 0, errors
    
    def _apply_transform_function(self, function_name: str, value: Any, field_def: FieldDefinition) -> Tuple[bool, List[str], Any]:
        """Apply a transform function to the field value"""
        errors = []
        transformed_value = value
        
        try:
            if function_name == "parse_priority_level":
                transformed_value = self._parse_priority_level(value)
            
            elif function_name == "parse_boolean":
                transformed_value = self._parse_boolean(value)
            
            elif function_name == "parse_numeric":
                transformed_value = self._parse_numeric(value)
            
            elif function_name == "parse_project_category":
                transformed_value = self._parse_project_category(value)
            
            elif function_name == "parse_date":
                transformed_value = self._parse_date(value)
            
            else:
                errors.append(f"Unknown transform function: {function_name}")
        
        except Exception as e:
            errors.append(f"Transform function '{function_name}' failed: {str(e)}")
        
        return len(errors) == 0, errors, transformed_value
    
    # Transform functions (moved from CapEx service)
    def _parse_priority_level(self, value) -> int:
        """Parse priority level from various formats"""
        if value is None:
            return 1
        
        if isinstance(value, (int, float)):
            return int(value)
        
        if isinstance(value, str):
            value = value.lower().strip()
            if value in ['high', '1', 'critical']:
                return 1
            elif value in ['medium', '2', 'normal']:
                return 2
            elif value in ['low', '3', 'minor']:
                return 3
        
        return 1
    
    def _parse_boolean(self, value) -> Optional[bool]:
        """Parse boolean from various formats"""
        if value is None:
            return None
        
        if isinstance(value, bool):
            return value
        
        if isinstance(value, str):
            value = value.lower().strip()
            if value in ['yes', 'true', '1', 'y']:
                return True
            elif value in ['no', 'false', '0', 'n']:
                return False
        
        return None
    
    def _parse_numeric(self, value) -> Optional[float]:
        """Parse numeric value from various formats"""
        if value is None or value == '':
            return None
        
        try:
            if isinstance(value, (int, float)):
                return float(value)
            
            if isinstance(value, str):
                # Remove common currency symbols and commas
                cleaned = value.replace('$', '').replace(',', '').replace('₹', '').strip()
                return float(cleaned)
        except (ValueError, TypeError):
            return None
        
        return None
    
    def _parse_project_category(self, value) -> str:
        """Parse project category from string"""
        if value is None:
            return "other"
        
        if isinstance(value, str):
            value = value.lower().strip()
            # Map common variations
            category_mapping = {
                'equipment': 'equipment',
                'software': 'software',
                'infrastructure': 'infrastructure',
                'building': 'building',
                'vehicle': 'vehicle',
                'technology': 'technology',
                'tech': 'technology',
                'hardware': 'equipment',
                'system': 'software',
                'construction': 'building',
                'facility': 'building',
                'machinery': 'equipment',
                'tool': 'equipment',
                'application': 'software',
                'platform': 'software',
                'network': 'infrastructure',
                'server': 'infrastructure',
                'car': 'vehicle',
                'truck': 'vehicle',
                'transport': 'vehicle'
            }
            
            for key, category in category_mapping.items():
                if key in value:
                    return category
        
        return "other"
    
    def _parse_date(self, value) -> Optional[datetime]:
        """Parse date from various formats"""
        if value is None or value == '':
            return None
        
        if isinstance(value, datetime):
            return value
        
        if isinstance(value, str):
            try:
                # Try common date formats
                for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%Y/%m/%d']:
                    try:
                        return datetime.strptime(value, fmt)
                    except ValueError:
                        continue
            except Exception:
                pass
        
        return None
    
    def get_schema_info(self, schema_key: str) -> Optional[Dict[str, Any]]:
        """Get schema information for API documentation"""
        schema = get_schema(schema_key)
        if not schema:
            return None
        
        return {
            "name": schema.name,
            "module": schema.module,
            "upload_purpose": schema.upload_purpose,
            "description": schema.description,
            "allowed_file_types": schema.allowed_file_types,
            "max_file_size_mb": schema.max_file_size_mb,
            "required_fields": schema.required_fields,
            "optional_fields": schema.optional_fields,
            "field_definitions": {
                name: {
                    "type": field.type.value,
                    "required": field.required,
                    "description": field.description,
                    "example": field.example,
                    "enum_values": field.enum_values,
                    "validation_rules": field.validation_rules
                }
                for name, field in schema.fields.items()
            },
            "validation_config": schema.validation_config,
            "transform_config": schema.transform_config
        }
    
    def get_all_schemas(self) -> Dict[str, Dict[str, Any]]:
        """Get all available schemas"""
        from config.upload_schemas import UPLOAD_SCHEMAS
        
        return {
            key: self.get_schema_info(key)
            for key in UPLOAD_SCHEMAS.keys()
        } 