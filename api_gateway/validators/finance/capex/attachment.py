"""
Attachment Validator - Validates attachment-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional
from uuid import UUID

from api_gateway.contracts.v1.finance.capex.attachment import (
    UploadAttachmentRequest,
    UpdateAttachmentRequest
)


class AttachmentValidator:
    """Validates attachment-related requests using contracts"""
    
    @staticmethod
    def validate_upload_attachment(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate upload attachment request
        
        Args:
            data: Plain dictionary with attachment upload data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UploadAttachmentRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "entity_type" in error_msg.lower():
                return False, {}, "Invalid entity type. Must be one of: proposal, project, budget, document"
            elif "entity_id" in error_msg.lower():
                return False, {}, "Valid entity ID is required"
            elif "filename" in error_msg.lower():
                if "invalid characters" in error_msg:
                    return False, {}, "Filename contains invalid characters (no paths allowed)"
                return False, {}, "Valid filename is required (1-255 characters)"
            elif "description" in error_msg.lower():
                return False, {}, "Description too long (max 500 characters)"
            elif "category" in error_msg.lower():
                return False, {}, "Invalid category. Must be one of: document, image, spreadsheet, presentation, other"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_update_attachment(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update attachment request
        
        Args:
            data: Plain dictionary with attachment update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UpdateAttachmentRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "description" in error_msg.lower():
                return False, {}, "Description too long (max 500 characters)"
            elif "category" in error_msg.lower():
                return False, {}, "Invalid category. Must be one of: document, image, spreadsheet, presentation, other"
            return False, {}, f"Validation error: {error_msg}"