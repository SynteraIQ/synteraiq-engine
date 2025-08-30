"""
Role Validator - Validates requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple
from api_gateway.contracts.v1.core.role import (
    CreateRoleRequest,
    UpdateRoleRequest,
    AssignRoleRequest,
    PermissionCheckRequest
)


class RoleValidator:
    """Validates role-related requests using contracts"""
    
    @staticmethod
    def validate_create(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate create role request
        
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = CreateRoleRequest(**data)
            
            # Return validated data as dict
            return True, contract.model_dump(), ""
            
        except Exception as e:
            return False, {}, str(e)
    
    @staticmethod
    def validate_update(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """Validate update role request"""
        try:
            contract = UpdateRoleRequest(**data)
            return True, contract.model_dump(exclude_unset=True), ""
        except Exception as e:
            return False, {}, str(e)
    
    @staticmethod
    def validate_assign(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """Validate assign role request"""
        try:
            contract = AssignRoleRequest(**data)
            return True, contract.model_dump(), ""
        except Exception as e:
            return False, {}, str(e)
    
    @staticmethod
    def validate_permission_check(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """Validate permission check request"""
        try:
            contract = PermissionCheckRequest(**data)
            return True, contract.model_dump(), ""
        except Exception as e:
            return False, {}, str(e)