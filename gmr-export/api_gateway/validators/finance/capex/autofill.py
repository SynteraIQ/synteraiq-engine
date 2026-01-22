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
    def validate_autofill_request(data: Dict[str, Any]) -> Tuple[ Dict[str, Any], str]:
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
    def validate_file_constraints(files: List[Any]) -> Tuple[ str]:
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
    
    @staticmethod
    def validate_reprocess_request(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate reprocess request data
        
        Args:
            data: Plain dictionary with reprocess parameters
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Basic validation for reprocess request
            extract_mode = data.get("extract_mode", "comprehensive")
            focus_areas = data.get("focus_areas", [])
            
            # Validate extract_mode
            if extract_mode not in ["quick", "comprehensive", "detailed"]:
                return False, {}, "Invalid extract mode. Must be 'quick', 'comprehensive', or 'detailed'"
            
            # Validate focus_areas
            if not isinstance(focus_areas, list):
                return False, {}, "Focus areas must be a list"
            
            validated = {
                "extract_mode": extract_mode,
                "focus_areas": focus_areas
            }
            
            return True, validated, ""
            
        except Exception as e:
            return False, {}, str(e)
    
    @staticmethod
    def validate_extracted_data(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate extracted data before proposal creation
        
        Args:
            data: Dictionary with extracted proposal data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Basic validation for extracted data
            # We'll accept any dictionary structure here since the service will handle detailed validation
            if not isinstance(data, dict):
                return False, {}, "Extracted data must be a dictionary"
                
            if not data:
                return False, {}, "Extracted data cannot be empty"
                
            return True, data, ""
            
        except Exception as e:
            return False, {}, str(e)