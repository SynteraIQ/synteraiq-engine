from typing import Dict, List, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID

from apps.api.db.database import get_db
from apps.api.middleware.auth import get_current_user
from apps.api.models.user import User
from apps.api.schemas.enums import UserRole
from apps.api.services.schema_management_service import SchemaManagementService

router = APIRouter(prefix="/admin/schemas", tags=["Schema Management"])


def require_admin_permissions(current_user: User = Depends(get_current_user)):
    """Require admin permissions for schema management"""
    if current_user.role not in [UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin permissions required for schema management"
        )
    return current_user


@router.get("/", response_model=List[Dict[str, Any]])
async def list_schemas(
    module: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """List all upload schemas, optionally filtered by module"""
    try:
        schema_service = SchemaManagementService(db)
        schemas = schema_service.list_schemas(module=module)
        return schemas
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list schemas: {str(e)}"
        )


@router.get("/{schema_key}", response_model=Dict[str, Any])
async def get_schema_details(
    schema_key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Get detailed information about a specific schema"""
    try:
        schema_service = SchemaManagementService(db)
        schema_details = schema_service.get_schema_details(schema_key)
        
        if not schema_details:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Schema '{schema_key}' not found"
            )
        
        return schema_details
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get schema details: {str(e)}"
        )


@router.post("/", response_model=Dict[str, Any])
async def create_schema(
    schema_data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Create a new upload schema"""
    try:
        schema_service = SchemaManagementService(db)
        
        # Validate schema definition
        validation_errors = schema_service.validate_schema_definition(schema_data)
        if validation_errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Schema validation failed", "errors": validation_errors}
            )
        
        # Create schema
        result = schema_service.create_schema(schema_data, current_user.id)
        return result
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create schema: {str(e)}"
        )


@router.put("/{schema_key}", response_model=Dict[str, Any])
async def update_schema(
    schema_key: str,
    schema_data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Update an existing upload schema"""
    try:
        schema_service = SchemaManagementService(db)
        
        # Validate schema definition
        validation_errors = schema_service.validate_schema_definition(schema_data)
        if validation_errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Schema validation failed", "errors": validation_errors}
            )
        
        # Update schema
        result = schema_service.update_schema(schema_key, schema_data, current_user.id)
        return result
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update schema: {str(e)}"
        )


@router.delete("/{schema_key}")
async def delete_schema(
    schema_key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Delete an upload schema"""
    try:
        schema_service = SchemaManagementService(db)
        success = schema_service.delete_schema(schema_key, current_user.id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Schema '{schema_key}' not found"
            )
        
        return {"message": f"Schema '{schema_key}' deleted successfully"}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete schema: {str(e)}"
        )


@router.get("/templates/list", response_model=Dict[str, Dict[str, Any]])
async def get_schema_templates(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Get available schema templates"""
    try:
        schema_service = SchemaManagementService(db)
        templates = schema_service.get_schema_templates()
        return templates
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get schema templates: {str(e)}"
        )


@router.post("/templates/{template_name}", response_model=Dict[str, Any])
async def create_schema_from_template(
    template_name: str,
    template_data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Create a new schema from a template"""
    try:
        schema_service = SchemaManagementService(db)
        templates = schema_service.get_schema_templates()
        
        if template_name not in templates:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Template '{template_name}' not found"
            )
        
        # Merge template with provided data
        base_template = templates[template_name]
        schema_data = {**base_template, **template_data}
        
        # Validate and create schema
        validation_errors = schema_service.validate_schema_definition(schema_data)
        if validation_errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Schema validation failed", "errors": validation_errors}
            )
        
        result = schema_service.create_schema(schema_data, current_user.id)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create schema from template: {str(e)}"
        )


@router.post("/{schema_key}/export", response_model=Dict[str, Any])
async def export_schema(
    schema_key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Export schema definition for backup/version control"""
    try:
        schema_service = SchemaManagementService(db)
        export_data = schema_service.export_schema(schema_key)
        return export_data
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export schema: {str(e)}"
        )


@router.post("/import", response_model=Dict[str, Any])
async def import_schema(
    schema_export: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Import schema from export"""
    try:
        schema_service = SchemaManagementService(db)
        result = schema_service.import_schema(schema_export, current_user.id)
        return result
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to import schema: {str(e)}"
        )


@router.post("/{schema_key}/validate", response_model=Dict[str, Any])
async def validate_schema_definition(
    schema_key: str,
    schema_data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """Validate schema definition without creating/updating"""
    try:
        schema_service = SchemaManagementService(db)
        validation_errors = schema_service.validate_schema_definition(schema_data)
        
        return {
            "is_valid": len(validation_errors) == 0,
            "errors": validation_errors,
            "schema_key": schema_key
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to validate schema: {str(e)}"
        )


@router.get("/modules/list", response_model=List[str])
async def list_available_modules(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """List all available modules for schema creation"""
    return ["capex", "opex", "hr", "finance", "legal", "general"]


@router.get("/field-types/list", response_model=List[Dict[str, str]])
async def list_field_types(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """List all available field types for schema creation"""
    from config.upload_schemas import FieldType
    
    return [
        {"value": field_type.value, "name": field_type.name}
        for field_type in FieldType
    ]


@router.get("/validation-rules/list", response_model=List[Dict[str, str]])
async def list_validation_rules(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_permissions)
):
    """List all available validation rules for schema creation"""
    from config.upload_schemas import ValidationRule
    
    return [
        {"value": rule.value, "name": rule.name}
        for rule in ValidationRule
    ] 