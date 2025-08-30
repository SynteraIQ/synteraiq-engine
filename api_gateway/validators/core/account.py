"""
Account Validator - Validates requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple
from api_gateway.contracts.v1.core.account import (
    CreateAccountRequest,
    UpdateAccountRequest,
    AccountSignupRequest
)


class AccountValidator:
    """Validates account-related requests using contracts"""
    
    @staticmethod
    def validate_create(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate create account request
        
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = CreateAccountRequest(**data)
            
            # Return validated data as dict
            return True, contract.model_dump(), ""
            
        except Exception as e:
            return False, {}, str(e)
    
    @staticmethod
    def validate_update(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update account request
        
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            contract = UpdateAccountRequest(**data)
            # Exclude unset fields so we only update what was provided
            return True, contract.model_dump(exclude_unset=True), ""
        except Exception as e:
            return False, {}, str(e)
    
    @staticmethod
    def validate_signup(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate account signup request with RBAC
        
        Args:
            data: Plain dictionary with signup data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = AccountSignupRequest(**data)
            
            # Return validated data as dict
            return True, contract.model_dump(), ""
            
        except Exception as e:
            # Extract field-specific errors if possible
            error_msg = str(e)
            if hasattr(e, '__cause__') and hasattr(e.__cause__, 'errors'):
                errors = e.__cause__.errors()
                if errors:
                    first_error = errors[0]
                    field = '.'.join(str(loc) for loc in first_error.get('loc', []))
                    msg = first_error.get('msg', str(e))
                    error_msg = f"Validation error in {field}: {msg}"
            
            return False, {}, error_msg