"""
Autofill Validator - Validates autofill requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, List
from api_gateway.contracts.v1.finance.capex.autofill import (
    AutoFillRequest
)


class AutofillValidator:
    """Validates autofill-related requests using contracts"""
    
    @staticmethod
    def validate_autofill_request(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate autofill request data
        
        Args:
            data: Plain dictionary with autofill parameters
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = AutoFillRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors if possible
            error_msg = str(e)
            if "aop_id" in error_msg.lower():
                return False, {}, "AOP ID is required for budgeted proposals"
            elif "proposal_type" in error_msg.lower():
                return False, {}, "Invalid proposal type"
            elif "priority" in error_msg.lower():
                return False, {}, "Invalid priority level"
            elif "additional_context" in error_msg.lower():
                return False, {}, "Additional context is too long (max 1000 characters)"
            return False, {}, error_msg
    
    @staticmethod
    def validate_file_constraints(files: List) -> Tuple[bool, str]:
        """
        Validate file upload constraints
        
        Args:
            files: List of uploaded files
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Validate number of files (max 10)
        if len(files) > 10:
            return False, "Maximum 10 files allowed"
        
        # Validate total file size (max 100MB combined)
        total_size = sum(file.size for file in files if file.size)
        if total_size > 100 * 1024 * 1024:
            return False, "Combined file size exceeds 100MB limit"
        
        return True, ""