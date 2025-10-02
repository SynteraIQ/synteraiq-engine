"""
Validation Handler - Centralized input validation

Provides consistent validation with clear error messages.
"""
# type: ignore

from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import HTTPException, status


class ValidationHandler:
    """
    Centralized validation with field-specific error messages.
    
    Usage:
        @router.post("/items")
        async def create_item(
            data: Dict[str, Any],
            validator: ValidationHandler = Depends()
        ):
            # Validate required fields
            validator.require("name", data)
            validator.require("amount", data, "Amount is required for items")
            
            # Validate field constraints
            validator.validate_length("name", data.get("name"), min_len=3, max_len=100)
            validator.validate_amount(data.get("amount"), max_val=1000000)
            
            # Check for errors
            validator.check()  # Raises HTTPException if any errors
            
            # Or check manually
            if not validator.is_valid():
                return {"errors": validator.errors}
    """
    
    def __init__(self) -> None:
        self.errors: List[Dict[str, Any]] = []
    
    def require(self, field: str, data: Dict[str, Any], message: Optional[str] = None):
        """
        Validate required field.
        
        Args:
            field: Field name to check
            data: Data dictionary
            message: Custom error message
        """
        if field not in data or data[field] is None or data[field] == "":
            self.errors.append({
                "field": field,
                "message": message or f"{field.replace('_', ' ').title()} is required",
                "code": "REQUIRED_FIELD"
            })
            return False
        return True
    
    def validate_length(
        self,
        field: str,
        value: Optional[str],
        min_len: Optional[int] = None,
        max_len: Optional[int] = None,
        exact_len: Optional[int] = None
    ) -> bool:
        """
        Validate string length.
        
        Args:
            field: Field name for error messages
            value: String value to validate
            min_len: Minimum length
            max_len: Maximum length
            exact_len: Exact length required
        """
        if value is None:
            return True
        
        length = len(value)
        
        if exact_len and length != exact_len:
            self.errors.append({
                "field": field,
                "message": f"{field.replace('_', ' ').title()} must be exactly {exact_len} characters",
                "code": "INVALID_LENGTH",
                "expected": exact_len,
                "actual": length
            })
            return False
        
        if min_len and length < min_len:
            self.errors.append({
                "field": field,
                "message": f"{field.replace('_', ' ').title()} must be at least {min_len} characters",
                "code": "TOO_SHORT",
                "min_length": min_len,
                "actual": length
            })
            return False
        
        if max_len and length > max_len:
            self.errors.append({
                "field": field,
                "message": f"{field.replace('_', ' ').title()} must be at most {max_len} characters",
                "code": "TOO_LONG",
                "max_length": max_len,
                "actual": length
            })
            return False
        
        return True
    
    def validate_amount(
        self,
        value: Optional[float],
        field: str = "amount",
        min_val: float = 0,
        max_val: Optional[float] = None,
        allow_negative: bool = False
    ) -> bool:
        """
        Validate numeric amount.
        
        Args:
            value: Numeric value to validate (can be string or number)
            field: Field name for error messages
            min_val: Minimum value
            max_val: Maximum value
            allow_negative: Whether negative values are allowed
        """
        if value is None:
            return True
        
        # Convert string to number if needed
        try:
            if isinstance(value, str):
                # Try to convert string to appropriate numeric type
                if '.' in str(value):
                    numeric_value = float(value)
                else:
                    numeric_value = int(value)
            else:
                numeric_value = float(value) if not isinstance(value, (int, float)) else value
        except (ValueError, TypeError):
            self.errors.append({
                "field": field,
                "message": f"{field.replace('_', ' ').title()} must be a valid number",
                "code": "INVALID_NUMBER",
                "value": value
            })
            return False
        
        if not allow_negative and numeric_value < 0:
            self.errors.append({
                "field": field,
                "message": f"{field.replace('_', ' ').title()} cannot be negative",
                "code": "NEGATIVE_VALUE",
                "value": value
            })
            return False
        
        if value < min_val:
            self.errors.append({
                "field": field,
                "message": f"{field.replace('_', ' ').title()} must be at least {min_val}",
                "code": "TOO_SMALL",
                "min_value": min_val,
                "value": value
            })
            return False
        
        if max_val is not None and value > max_val:
            self.errors.append({
                "field": field,
                "message": f"{field.replace('_', ' ').title()} must be at most {max_val}",
                "code": "TOO_LARGE",
                "max_value": max_val,
                "value": value
            })
            return False
        
        return True
    
    def validate_email(self, email: Optional[str], field: str = "email") -> bool:
        """Validate email format."""
        if not email:
            return True
        
        import re
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        
        if not re.match(email_pattern, email):
            self.errors.append({
                "field": field,
                "message": "Invalid email format",
                "code": "INVALID_EMAIL",
                "value": email
            })
            return False
        
        return True
    
    def validate_uuid(self, field: str, value: Any) -> bool:
        """Validate UUID format."""
        if value is None:
            return True
        
        try:
            UUID(str(value))
            return True
        except ValueError:
            self.errors.append({
                "field": field,
                "message": f"Invalid UUID format for {field.replace('_', ' ')}",
                "code": "INVALID_UUID",
                "value": str(value)
            })
            return False
    
    def validate_enum(
        self,
        field: str,
        value: Any,
        allowed_values: List[Any],
        case_sensitive: bool = True
    ) -> bool:
        """
        Validate value is in allowed list.
        
        Args:
            field: Field name
            value: Value to check
            allowed_values: List of allowed values
            case_sensitive: Whether to do case-sensitive comparison
        """
        if value is None:
            return True
        
        check_value = value if case_sensitive else str(value).lower()
        check_list = allowed_values if case_sensitive else [str(v).lower() for v in allowed_values]
        
        if check_value not in check_list:
            self.errors.append({
                "field": field,
                "message": f"Invalid {field.replace('_', ' ')}. Must be one of: {', '.join(map(str, allowed_values))}",
                "code": "INVALID_ENUM",
                "value": value,
                "allowed": allowed_values
            })
            return False
        
        return True
    
    def validate_pattern(
        self,
        field: str,
        value: Optional[str],
        pattern: str,
        message: Optional[str] = None
    ) -> bool:
        """Validate value matches regex pattern."""
        if value is None:
            return True
        
        import re
        if not re.match(pattern, value):
            self.errors.append({
                "field": field,
                "message": message or f"Invalid format for {field.replace('_', ' ')}",
                "code": "INVALID_PATTERN",
                "value": value,
                "pattern": pattern
            })
            return False
        
        return True
    
    def add_error(self, field: str, message: str, code: str = "VALIDATION_ERROR", **details):
        """Add custom validation error."""
        error = {
            "field": field,
            "message": message,
            "code": code
        }
        error.update(details)
        self.errors.append(error)
    
    def check(self):
        """
        Raise HTTPException if validation errors exist.
        
        Raises:
            HTTPException: 422 status with detailed error information
        """
        if self.errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Validation failed",
                    "errors": self.errors,
                    "error_count": len(self.errors)
                }
            )
    
    def is_valid(self) -> bool:
        """Check if validation passed."""
        return len(self.errors) == 0
    
    def get_errors(self) -> List[Dict[str, Any]]:
        """Get all validation errors."""
        return self.errors
    
    def clear(self):
        """Clear all errors."""
        self.errors = []


# Convenience function for dependency injection
def get_validator() -> ValidationHandler:
    """Get validation handler dependency."""
    return ValidationHandler()