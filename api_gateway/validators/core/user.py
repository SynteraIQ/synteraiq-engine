"""
User Validator - Validates user-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional
from uuid import UUID

from api_gateway.contracts.v1.core.user import (
    UserCreateRequest,
    UserUpdateRequest,
    PasswordChangeRequest
)


class UserValidator:
    """Validates user-related requests using contracts"""
    
    @staticmethod
    def validate_create_user(data: Dict[str, Any]) -> Tuple[ Dict[str, Any], str]:
        """
        Validate create user request
        
        Args:
            data: Plain dictionary with user data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UserCreateRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "email" in error_msg.lower() or "identifier" in error_msg.lower() or "user id" in error_msg.lower():
                return False, {}, error_msg if len(error_msg) < 300 else "Invalid email address or user ID"
            elif "password" in error_msg.lower():
                return False, {}, "Invalid password. Must be at least 8 characters"
            elif "first_name" in error_msg.lower():
                return False, {}, "First name is required"
            elif "last_name" in error_msg.lower():
                return False, {}, "Last name is required"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_update_user(data: Dict[str, Any]) -> Tuple[ Dict[str, Any], str]:
        """
        Validate update user request
        
        Args:
            data: Plain dictionary with user update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UserUpdateRequest(**data)
            
            # Return validated data as dict (exclude unset fields)
            return True, contract.dict(exclude_unset=True), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "email" in error_msg.lower():
                return False, {}, "Invalid email address"
            elif "first_name" in error_msg.lower():
                return False, {}, "Invalid first name"
            elif "last_name" in error_msg.lower():
                return False, {}, "Invalid last name"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_password_change(data: Dict[str, Any]) -> Tuple[ Dict[str, Any], str]:
        """
        Validate password change request
        
        Args:
            data: Plain dictionary with password change data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = PasswordChangeRequest(**data)
            
            # Additional validation
            if contract.current_password == contract.new_password:
                return False, {}, "New password must be different from current password"
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "current_password" in error_msg.lower():
                return False, {}, "Current password is required"
            elif "new_password" in error_msg.lower():
                return False, {}, "Invalid new password. Must be at least 8 characters"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_list_filters(
        page: int = 1,
        page_size: int = 20,
        is_active: Optional[bool] = None,
        account_id: Optional[str] = None
    ) -> Tuple[ Dict[str, Any], str]:
        """
        Validate list users filters
        
        Args:
            page: Page number
            page_size: Items per page
            is_active: Optional active status filter
            account_id: Optional account filter
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Validate page
        if page < 1:
            return False, {}, "Page must be greater than 0"
        
        # Validate page_size
        if page_size < 1 or page_size > 100:
            return False, {}, "Page size must be between 1 and 100"
        
        # Validate account_id if provided
        if account_id:
            try:
                UUID(account_id)
            except ValueError:
                return False, {}, "Invalid account ID format"
        
        return True, {
            "page": page,
            "page_size": page_size,
            "is_active": is_active,
            "account_id": account_id
        }, ""