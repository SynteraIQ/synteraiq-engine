"""
Entity Validation Service

Validates entities against JSON schemas before workflow execution.
Provides clear, user-friendly validation error messages.

This ensures type-safety and prevents invalid data from entering workflows.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from dataclasses import dataclass
import jsonschema
from jsonschema import Draft7Validator, validators
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.entities.workflow import EntityTypeRegistry, WorkflowDefinition
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationError:
    """
    Represents a single validation error.
    """
    field: str  # Field path (e.g., "amount", "address.city")
    message: str  # User-friendly error message
    validator: str  # Type of validation that failed (e.g., "required", "minimum")
    constraint: Optional[Any] = None  # The constraint value (e.g., minimum=0)


@dataclass
class ValidationResult:
    """
    Result of entity validation.
    """
    valid: bool
    errors: List[ValidationError]
    error_summary: Optional[str] = None  # Summary message for display
    
    @property
    def error_count(self) -> int:
        """Number of validation errors"""
        return len(self.errors)
    
    def get_field_errors(self, field: str) -> List[ValidationError]:
        """Get all errors for a specific field"""
        return [e for e in self.errors if e.field == field]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses"""
        return {
            "valid": self.valid,
            "error_count": self.error_count,
            "error_summary": self.error_summary,
            "errors": [
                {
                    "field": e.field,
                    "message": e.message,
                    "validator": e.validator,
                    "constraint": e.constraint
                }
                for e in self.errors
            ]
        }


class EntityValidationService:
    """
    Service for validating entities against JSON schemas.
    
    Features:
    - Schema-based validation
    - User-friendly error messages
    - Field-level error details
    - Support for nested objects
    - Custom error formatting
    
    Usage:
        service = EntityValidationService(session)
        
        # Validate against workflow definition
        result = await service.validate_for_workflow(
            workflow_id=workflow_id,
            entity_data={"amount": 50000, "category": "equipment"}
        )
        
        if not result.valid:
            print(result.error_summary)
            for error in result.errors:
                print(f"  - {error.field}: {error.message}")
        
        # Validate against entity type
        result = await service.validate_for_entity_type(
            entity_type="capex_proposal",
            entity_data={...}
        )
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def validate_for_workflow(
        self,
        workflow_id: UUID,
        entity_data: Dict[str, Any]
    ) -> ValidationResult:
        """
        Validate entity data for a specific workflow.
        
        Loads the workflow definition and validates against its entity_schema.
        
        Args:
            workflow_id: Workflow definition ID
            entity_data: Entity data to validate
            
        Returns:
            ValidationResult with validation status and errors
            
        Example:
            result = await service.validate_for_workflow(
                workflow_id,
                {"amount": 50000, "category": "equipment"}
            )
            
            if not result.valid:
                print(f"Validation failed: {result.error_summary}")
                for error in result.errors:
                    print(f"  {error.field}: {error.message}")
        """
        try:
            # Load workflow definition
            stmt = select(WorkflowDefinition).where(
                WorkflowDefinition.id == workflow_id
            )
            result = await self.session.execute(stmt)
            workflow = result.scalar_one_or_none()
            
            if not workflow:
                return ValidationResult(
                    valid=False,
                    errors=[ValidationError(
                        field="workflow",
                        message=f"Workflow {workflow_id} not found",
                        validator="exists"
                    )],
                    error_summary=f"Workflow {workflow_id} not found"
                )
            
            # Validate against workflow's entity schema
            return self.validate_against_schema(
                entity_data=entity_data,
                schema=workflow.entity_schema,
                entity_type=workflow.entity_type
            )
            
        except Exception as e:
            logger.error(f"Error validating entity for workflow: {e}", exc_info=True)
            return ValidationResult(
                valid=False,
                errors=[ValidationError(
                    field="validation",
                    message=f"Validation error: {str(e)}",
                    validator="internal_error"
                )],
                error_summary=f"Validation error: {str(e)}"
            )
    
    async def validate_for_entity_type(
        self,
        entity_type: str,
        entity_data: Dict[str, Any],
        domain: Optional[str] = None
    ) -> ValidationResult:
        """
        Validate entity data against a registered entity type.
        
        Loads the entity type from registry and validates against its schema.
        
        Args:
            entity_type: Entity type ID (e.g., "capex_proposal")
            entity_data: Entity data to validate
            domain: Optional domain filter
            
        Returns:
            ValidationResult with validation status and errors
            
        Example:
            result = await service.validate_for_entity_type(
                "capex_proposal",
                {"amount": 50000, "category": "equipment"}
            )
        """
        try:
            # Load entity type from registry
            stmt = select(EntityTypeRegistry).where(
                EntityTypeRegistry.id == entity_type
            )
            
            if domain:
                stmt = stmt.where(EntityTypeRegistry.domain_id == domain)
            
            result = await self.session.execute(stmt)
            entity_type_def = result.scalar_one_or_none()
            
            if not entity_type_def:
                return ValidationResult(
                    valid=False,
                    errors=[ValidationError(
                        field="entity_type",
                        message=f"Entity type '{entity_type}' not found in registry",
                        validator="exists"
                    )],
                    error_summary=f"Entity type '{entity_type}' not found"
                )
            
            # Validate against entity type schema
            return self.validate_against_schema(
                entity_data=entity_data,
                schema=entity_type_def.entity_schema,
                entity_type=entity_type
            )
            
        except Exception as e:
            logger.error(f"Error validating entity type: {e}", exc_info=True)
            return ValidationResult(
                valid=False,
                errors=[ValidationError(
                    field="validation",
                    message=f"Validation error: {str(e)}",
                    validator="internal_error"
                )],
                error_summary=f"Validation error: {str(e)}"
            )
    
    def validate_against_schema(
        self,
        entity_data: Dict[str, Any],
        schema: Dict[str, Any],
        entity_type: str
    ) -> ValidationResult:
        """
        Validate entity data against a JSON schema.
        
        This is the core validation method.
        
        Args:
            entity_data: Entity data to validate
            schema: JSON schema to validate against
            entity_type: Entity type name for error messages
            
        Returns:
            ValidationResult with validation status and errors
            
        Example:
            schema = {
                "type": "object",
                "required": ["amount", "category"],
                "properties": {
                    "amount": {"type": "number", "minimum": 0},
                    "category": {"type": "string", "enum": ["equipment", "software"]}
                }
            }
            
            result = service.validate_against_schema(
                {"amount": -100},
                schema,
                "capex_proposal"
            )
            # ValidationResult(
            #     valid=False,
            #     errors=[
            #         ValidationError(field="category", message="Missing required field"),
            #         ValidationError(field="amount", message="Must be at least 0")
            #     ]
            # )
        """
        # If no schema provided, consider valid
        if not schema:
            logger.warning(f"No schema provided for entity type: {entity_type}")
            return ValidationResult(valid=True, errors=[])
        
        try:
            # Create validator
            validator = Draft7Validator(schema)
            
            # Validate
            errors = list(validator.iter_errors(entity_data))
            
            if not errors:
                return ValidationResult(valid=True, errors=[])
            
            # Convert jsonschema errors to our ValidationError format
            validation_errors = []
            
            for error in errors:
                validation_error = self._convert_jsonschema_error(error, entity_type)
                validation_errors.append(validation_error)
            
            # Create summary message
            error_summary = self._create_error_summary(validation_errors, entity_type)
            
            return ValidationResult(
                valid=False,
                errors=validation_errors,
                error_summary=error_summary
            )
            
        except jsonschema.exceptions.SchemaError as e:
            logger.error(f"Invalid JSON schema for {entity_type}: {e}")
            return ValidationResult(
                valid=False,
                errors=[ValidationError(
                    field="schema",
                    message=f"Invalid schema definition: {str(e)}",
                    validator="schema_error"
                )],
                error_summary=f"Invalid schema for {entity_type}"
            )
        except Exception as e:
            logger.error(f"Error validating entity: {e}", exc_info=True)
            return ValidationResult(
                valid=False,
                errors=[ValidationError(
                    field="validation",
                    message=f"Validation error: {str(e)}",
                    validator="internal_error"
                )],
                error_summary=f"Validation error: {str(e)}"
            )
    
    def _convert_jsonschema_error(
        self,
        error: jsonschema.exceptions.ValidationError,
        entity_type: str
    ) -> ValidationError:
        """
        Convert jsonschema validation error to user-friendly ValidationError.
        
        Handles different types of validation errors:
        - Required fields
        - Type mismatches
        - Range violations (minimum, maximum)
        - Pattern mismatches
        - Enum violations
        - And more...
        """
        # Get field path
        field_path = ".".join(str(p) for p in error.path) if error.path else "root"
        
        # Get validator type
        validator_type = error.validator
        
        # Get constraint value
        constraint = error.validator_value
        
        # Create user-friendly message based on validator type
        message = self._create_error_message(error, field_path)
        
        return ValidationError(
            field=field_path,
            message=message,
            validator=validator_type,
            constraint=constraint
        )
    
    def _create_error_message(
        self,
        error: jsonschema.exceptions.ValidationError,
        field_path: str
    ) -> str:
        """
        Create user-friendly error message from jsonschema error.
        """
        validator = error.validator
        value = error.instance
        constraint = error.validator_value
        
        # Handle different validator types
        if validator == "required":
            missing_field = constraint[0] if isinstance(constraint, list) and constraint else "field"
            return f"Missing required field: '{missing_field}'"
        
        elif validator == "type":
            expected_type = constraint
            actual_type = type(value).__name__
            return f"Invalid type for '{field_path}'. Expected {expected_type}, got {actual_type}"
        
        elif validator == "minimum":
            return f"'{field_path}' must be at least {constraint}"
        
        elif validator == "maximum":
            return f"'{field_path}' must be at most {constraint}"
        
        elif validator == "minLength":
            return f"'{field_path}' must be at least {constraint} characters long"
        
        elif validator == "maxLength":
            return f"'{field_path}' must be at most {constraint} characters long"
        
        elif validator == "pattern":
            return f"'{field_path}' does not match the required pattern: {constraint}"
        
        elif validator == "enum":
            allowed_values = ", ".join(str(v) for v in constraint)
            return f"'{field_path}' must be one of: {allowed_values}"
        
        elif validator == "format":
            return f"'{field_path}' must be a valid {constraint}"
        
        elif validator == "minItems":
            return f"'{field_path}' must have at least {constraint} items"
        
        elif validator == "maxItems":
            return f"'{field_path}' must have at most {constraint} items"
        
        elif validator == "uniqueItems":
            return f"'{field_path}' must contain unique items only"
        
        elif validator == "minProperties":
            return f"'{field_path}' must have at least {constraint} properties"
        
        elif validator == "maxProperties":
            return f"'{field_path}' must have at most {constraint} properties"
        
        elif validator == "multipleOf":
            return f"'{field_path}' must be a multiple of {constraint}"
        
        elif validator == "const":
            return f"'{field_path}' must be equal to {constraint}"
        
        elif validator == "additionalProperties":
            return f"'{field_path}' contains unexpected properties"
        
        else:
            # Fallback to error message from jsonschema
            return f"'{field_path}': {error.message}"
    
    def _create_error_summary(
        self,
        errors: List[ValidationError],
        entity_type: str
    ) -> str:
        """
        Create a summary error message from multiple validation errors.
        """
        error_count = len(errors)
        
        if error_count == 1:
            return f"Validation failed for {entity_type}: {errors[0].message}"
        
        # Group errors by type
        required_errors = [e for e in errors if e.validator == "required"]
        type_errors = [e for e in errors if e.validator == "type"]
        other_errors = [e for e in errors if e.validator not in ["required", "type"]]
        
        parts = []
        
        if required_errors:
            missing_fields = [e.constraint[0] if isinstance(e.constraint, list) else e.field 
                            for e in required_errors]
            parts.append(f"{len(required_errors)} missing required field(s): {', '.join(missing_fields)}")
        
        if type_errors:
            parts.append(f"{len(type_errors)} type error(s)")
        
        if other_errors:
            parts.append(f"{len(other_errors)} validation error(s)")
        
        summary = f"Validation failed for {entity_type}: " + ", ".join(parts)
        
        return summary
    
    async def get_entity_schema(
        self,
        workflow_id: Optional[UUID] = None,
        entity_type: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get the JSON schema for validation.
        
        Args:
            workflow_id: Get schema from workflow definition
            entity_type: Get schema from entity type registry
            
        Returns:
            JSON schema or None if not found
        """
        if workflow_id:
            stmt = select(WorkflowDefinition).where(
                WorkflowDefinition.id == workflow_id
            )
            result = await self.session.execute(stmt)
            workflow = result.scalar_one_or_none()
            
            if workflow:
                return workflow.entity_schema
        
        elif entity_type:
            stmt = select(EntityTypeRegistry).where(
                EntityTypeRegistry.id == entity_type
            )
            result = await self.session.execute(stmt)
            entity_type_def = result.scalar_one_or_none()
            
            if entity_type_def:
                return entity_type_def.entity_schema
        
        return None

