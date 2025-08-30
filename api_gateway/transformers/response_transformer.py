"""
Response Transformer - Ensures responses match contract schema

Optional layer that can validate responses against contracts
without exposing Pydantic to routers.
"""

from typing import Dict, Any, Optional, Type
from pydantic import BaseModel
import logging

logger = logging.getLogger(__name__)


class ResponseTransformer:
    """Transforms and optionally validates responses"""
    
    @staticmethod
    def transform(
        data: Dict[str, Any],
        contract: Optional[Type[BaseModel]] = None,
        validate: bool = False
    ) -> Dict[str, Any]:
        """
        Transform response data, optionally validating against contract
        
        Args:
            data: Response data dictionary
            contract: Optional Pydantic contract for validation
            validate: Whether to validate against contract
            
        Returns:
            Transformed response dictionary
        """
        if not validate or not contract:
            # No validation, return as-is
            return data
        
        try:
            # Validate against contract
            validated = contract(**data)
            # Return as dict (not Pydantic model)
            return validated.model_dump()
        except Exception as e:
            # Log validation error but don't fail the response
            logger.warning(f"Response validation warning: {e}")
            return data
    
    @staticmethod
    def format_error(
        message: str,
        code: Optional[str] = None,
        field: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Format error response consistently
        
        Returns:
            Formatted error dictionary
        """
        error = {
            "success": False,
            "message": message
        }
        
        if code:
            error["code"] = code
        if field:
            error["field"] = field
        if details:
            error["details"] = details
            
        return error
    
    @staticmethod
    def format_success(
        data: Any,
        message: Optional[str] = None,
        meta: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Format success response consistently
        
        Returns:
            Formatted success response dictionary
        """
        response = {
            "success": True,
            "data": data
        }
        
        if message:
            response["message"] = message
        if meta:
            response["meta"] = meta
            
        return response