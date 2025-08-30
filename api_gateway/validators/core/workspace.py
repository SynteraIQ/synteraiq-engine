"""
Workspace Validator - Validates workspace-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional
from uuid import UUID

from api_gateway.contracts.v1.core.workspace import (
    WorkspaceCreateRequest,
    WorkspaceUpdateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceMemberUpdateRequest
)


class WorkspaceValidator:
    """Validates workspace-related requests using contracts"""
    
    @staticmethod
    def validate_create_workspace(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate create workspace request
        
        Args:
            data: Plain dictionary with workspace data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = WorkspaceCreateRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Invalid workspace name. Must be 1-100 characters"
            elif "slug" in error_msg.lower():
                if "lowercase" in error_msg.lower() or "hyphen" in error_msg.lower():
                    return False, {}, "Slug must contain only lowercase letters, numbers, and hyphens"
                else:
                    return False, {}, "Invalid workspace slug"
            elif "description" in error_msg.lower():
                return False, {}, "Description too long (max 500 characters)"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_update_workspace(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update workspace request
        
        Args:
            data: Plain dictionary with workspace update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = WorkspaceUpdateRequest(**data)
            
            # Return validated data as dict (exclude unset fields)
            return True, contract.dict(exclude_unset=True), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Invalid workspace name. Must be 1-100 characters"
            elif "description" in error_msg.lower():
                return False, {}, "Description too long (max 500 characters)"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_add_member(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate add workspace member request
        
        Args:
            data: Plain dictionary with member data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = WorkspaceMemberAddRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "user_id" in error_msg.lower():
                return False, {}, "Invalid user ID format"
            elif "role" in error_msg.lower():
                return False, {}, "Invalid role. Must be one of: owner, admin, member, viewer"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_update_member(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update workspace member request
        
        Args:
            data: Plain dictionary with member update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = WorkspaceMemberUpdateRequest(**data)
            
            # Return validated data as dict (exclude unset fields)
            return True, contract.dict(exclude_unset=True), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "role" in error_msg.lower():
                return False, {}, "Invalid role. Must be one of: owner, admin, member, viewer"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_list_filters(
        page: int = 1,
        page_size: int = 20,
        is_active: Optional[bool] = None,
        account_id: Optional[str] = None
    ) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate list workspaces filters
        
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