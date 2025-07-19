from typing import Dict, List, Any, Optional
import json
import logging
from datetime import datetime
from uuid import UUID

from config.upload_schemas import (
    UploadSchema, FieldDefinition, FieldType, ValidationRule,
    UPLOAD_SCHEMAS, get_schema, validate_schema_exists
)
from apps.api.models.assistant import Assistant
from apps.api.models.user import User

logger = logging.getLogger(__name__)


class SchemaManagementService:
    """Service for managing upload schemas through admin interface"""
    
    def __init__(self, db_session):
        self.db = db_session
    
    def create_schema(self, schema_data: Dict[str, Any], created_by: UUID) -> Dict[str, Any]:
        """Create a new upload schema"""
        try:
            # Validate schema key format
            schema_key = f"{schema_data['module']}.{schema_data['name']}"
            if validate_schema_exists(schema_key):
                raise ValueError(f"Schema '{schema_key}' already exists")
            
            # Validate required fields
            required_fields = ["name", "module", "description", "fields"]
            for field in required_fields:
                if field not in schema_data:
                    raise ValueError(f"Required field '{field}' is missing")
            
            # Create field definitions
            fields = {}
            for field_name, field_data in schema_data["fields"].items():
                fields[field_name] = FieldDefinition(
                    name=field_name,
                    type=FieldType(field_data["type"]),
                    required=field_data.get("required", False),
                    default_value=field_data.get("default_value"),
                    validation_rules=field_data.get("validation_rules", {}),
                    description=field_data.get("description", ""),
                    example=field_data.get("example", ""),
                    enum_values=field_data.get("enum_values", []),
                    transform_function=field_data.get("transform_function")
                )
            
            # Create schema
            schema = UploadSchema(
                name=schema_data["name"],
                module=schema_data["module"],
                upload_purpose=schema_data.get("upload_purpose", "general"),
                description=schema_data["description"],
                allowed_file_types=schema_data.get("allowed_file_types", [".xlsx", ".csv"]),
                max_file_size_mb=schema_data.get("max_file_size_mb", 10),
                fields=fields,
                required_fields=schema_data.get("required_fields", []),
                optional_fields=schema_data.get("optional_fields", []),
                validation_config=schema_data.get("validation_config", {}),
                transform_config=schema_data.get("transform_config", {})
            )
            
            # Store schema (in production, this would be in database)
            UPLOAD_SCHEMAS[schema_key] = schema
            
            # Log schema creation
            logger.info(f"Schema '{schema_key}' created by user {created_by}")
            
            return {
                "schema_key": schema_key,
                "name": schema.name,
                "module": schema.module,
                "description": schema.description,
                "fields_count": len(schema.fields),
                "created_at": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Failed to create schema: {str(e)}")
            raise
    
    def update_schema(self, schema_key: str, schema_data: Dict[str, Any], updated_by: UUID) -> Dict[str, Any]:
        """Update an existing upload schema"""
        try:
            if not validate_schema_exists(schema_key):
                raise ValueError(f"Schema '{schema_key}' not found")
            
            existing_schema = get_schema(schema_key)
            
            # Update fields
            if "fields" in schema_data:
                fields = {}
                for field_name, field_data in schema_data["fields"].items():
                    fields[field_name] = FieldDefinition(
                        name=field_name,
                        type=FieldType(field_data["type"]),
                        required=field_data.get("required", False),
                        default_value=field_data.get("default_value"),
                        validation_rules=field_data.get("validation_rules", {}),
                        description=field_data.get("description", ""),
                        example=field_data.get("example", ""),
                        enum_values=field_data.get("enum_values", []),
                        transform_function=field_data.get("transform_function")
                    )
                
                # Update schema with new fields
                existing_schema.fields = fields
                existing_schema.required_fields = schema_data.get("required_fields", [])
                existing_schema.optional_fields = schema_data.get("optional_fields", [])
            
            # Update other properties
            if "description" in schema_data:
                existing_schema.description = schema_data["description"]
            if "allowed_file_types" in schema_data:
                existing_schema.allowed_file_types = schema_data["allowed_file_types"]
            if "max_file_size_mb" in schema_data:
                existing_schema.max_file_size_mb = schema_data["max_file_size_mb"]
            if "validation_config" in schema_data:
                existing_schema.validation_config = schema_data["validation_config"]
            if "transform_config" in schema_data:
                existing_schema.transform_config = schema_data["transform_config"]
            
            # Log schema update
            logger.info(f"Schema '{schema_key}' updated by user {updated_by}")
            
            return {
                "schema_key": schema_key,
                "name": existing_schema.name,
                "module": existing_schema.module,
                "description": existing_schema.description,
                "fields_count": len(existing_schema.fields),
                "updated_at": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Failed to update schema: {str(e)}")
            raise
    
    def delete_schema(self, schema_key: str, deleted_by: UUID) -> bool:
        """Delete an upload schema"""
        try:
            if not validate_schema_exists(schema_key):
                raise ValueError(f"Schema '{schema_key}' not found")
            
            # Check if schema is in use (would check database in production)
            # For now, just remove from registry
            del UPLOAD_SCHEMAS[schema_key]
            
            # Log schema deletion
            logger.info(f"Schema '{schema_key}' deleted by user {deleted_by}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete schema: {str(e)}")
            raise
    
    def get_schema_details(self, schema_key: str) -> Optional[Dict[str, Any]]:
        """Get detailed schema information"""
        schema = get_schema(schema_key)
        if not schema:
            return None
        
        return {
            "schema_key": schema_key,
            "name": schema.name,
            "module": schema.module,
            "upload_purpose": schema.upload_purpose,
            "description": schema.description,
            "allowed_file_types": schema.allowed_file_types,
            "max_file_size_mb": schema.max_file_size_mb,
            "required_fields": schema.required_fields,
            "optional_fields": schema.optional_fields,
            "fields": {
                name: {
                    "type": field.type.value,
                    "required": field.required,
                    "default_value": field.default_value,
                    "description": field.description,
                    "example": field.example,
                    "enum_values": field.enum_values,
                    "validation_rules": field.validation_rules,
                    "transform_function": field.transform_function
                }
                for name, field in schema.fields.items()
            },
            "validation_config": schema.validation_config,
            "transform_config": schema.transform_config
        }
    
    def list_schemas(self, module: Optional[str] = None) -> List[Dict[str, Any]]:
        """List all schemas, optionally filtered by module"""
        schemas = []
        
        for schema_key, schema in UPLOAD_SCHEMAS.items():
            if module and not schema_key.startswith(f"{module}."):
                continue
            
            schemas.append({
                "schema_key": schema_key,
                "name": schema.name,
                "module": schema.module,
                "upload_purpose": schema.upload_purpose,
                "description": schema.description,
                "fields_count": len(schema.fields),
                "required_fields_count": len(schema.required_fields),
                "optional_fields_count": len(schema.optional_fields)
            })
        
        return schemas
    
    def validate_schema_definition(self, schema_data: Dict[str, Any]) -> List[str]:
        """Validate schema definition before creation/update"""
        errors = []
        
        # Check required fields
        required_fields = ["name", "module", "description", "fields"]
        for field in required_fields:
            if field not in schema_data:
                errors.append(f"Required field '{field}' is missing")
        
        # Validate module name
        if "module" in schema_data:
            valid_modules = ["capex", "opex", "hr", "finance", "legal"]
            if schema_data["module"] not in valid_modules:
                errors.append(f"Module must be one of: {', '.join(valid_modules)}")
        
        # Validate field definitions
        if "fields" in schema_data:
            for field_name, field_data in schema_data["fields"].items():
                if "type" not in field_data:
                    errors.append(f"Field '{field_name}' missing type definition")
                else:
                    try:
                        FieldType(field_data["type"])
                    except ValueError:
                        errors.append(f"Field '{field_name}' has invalid type: {field_data['type']}")
                
                # Validate enum values if type is enum
                if field_data.get("type") == "enum" and "enum_values" not in field_data:
                    errors.append(f"Field '{field_name}' of type enum must have enum_values")
        
        return errors
    
    def get_schema_templates(self) -> Dict[str, Dict[str, Any]]:
        """Get schema templates for common use cases"""
        return {
            "basic_upload": {
                "name": "basic_upload",
                "module": "general",
                "description": "Basic file upload schema",
                "fields": {
                    "name": {
                        "type": "string",
                        "required": True,
                        "description": "Item name",
                        "validation_rules": {"min_length": 3, "max_length": 255}
                    },
                    "description": {
                        "type": "string",
                        "required": False,
                        "description": "Item description",
                        "validation_rules": {"max_length": 1000}
                    },
                    "amount": {
                        "type": "currency",
                        "required": True,
                        "description": "Amount",
                        "validation_rules": {"min_value": 0},
                        "transform_function": "parse_numeric"
                    }
                },
                "required_fields": ["name", "amount"],
                "optional_fields": ["description"]
            },
            "categorized_upload": {
                "name": "categorized_upload",
                "module": "general",
                "description": "Upload with category classification",
                "fields": {
                    "name": {
                        "type": "string",
                        "required": True,
                        "description": "Item name"
                    },
                    "category": {
                        "type": "enum",
                        "required": True,
                        "description": "Item category",
                        "enum_values": ["category1", "category2", "category3"]
                    },
                    "amount": {
                        "type": "currency",
                        "required": True,
                        "description": "Amount"
                    }
                },
                "required_fields": ["name", "category", "amount"],
                "optional_fields": []
            }
        }
    
    def export_schema(self, schema_key: str) -> Dict[str, Any]:
        """Export schema definition for backup/version control"""
        schema = get_schema(schema_key)
        if not schema:
            raise ValueError(f"Schema '{schema_key}' not found")
        
        return {
            "schema_key": schema_key,
            "exported_at": datetime.utcnow().isoformat(),
            "schema_definition": {
                "name": schema.name,
                "module": schema.module,
                "upload_purpose": schema.upload_purpose,
                "description": schema.description,
                "allowed_file_types": schema.allowed_file_types,
                "max_file_size_mb": schema.max_file_size_mb,
                "fields": {
                    name: {
                        "type": field.type.value,
                        "required": field.required,
                        "default_value": field.default_value,
                        "description": field.description,
                        "example": field.example,
                        "enum_values": field.enum_values,
                        "validation_rules": field.validation_rules,
                        "transform_function": field.transform_function
                    }
                    for name, field in schema.fields.items()
                },
                "required_fields": schema.required_fields,
                "optional_fields": schema.optional_fields,
                "validation_config": schema.validation_config,
                "transform_config": schema.transform_config
            }
        }
    
    def import_schema(self, schema_export: Dict[str, Any], imported_by: UUID) -> Dict[str, Any]:
        """Import schema from export"""
        try:
            schema_definition = schema_export["schema_definition"]
            schema_key = schema_export["schema_key"]
            
            # Check if schema already exists
            if validate_schema_exists(schema_key):
                raise ValueError(f"Schema '{schema_key}' already exists")
            
            # Create schema using existing method
            return self.create_schema(schema_definition, imported_by)
            
        except Exception as e:
            logger.error(f"Failed to import schema: {str(e)}")
            raise 