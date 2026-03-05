"""
Auth Validator - Validates authentication requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple
from api_gateway.contracts.v1.core.auth import (
    LoginRequest,
    RefreshTokenRequest,
    LogoutRequest
)


class AuthValidator:
    """Validates auth-related requests using contracts"""

    @staticmethod
    def validate_login(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate login request.

        When LDAP external API is enabled, the login field is treated as a generic
        identifier (email or employee ID) and format validation is relaxed.
        """
        from core_platform.config import settings

        use_external_ldap_api = getattr(settings, "LDAP_USE_EXTERNAL_API", False)
        if use_external_ldap_api:
            email_raw = (data.get("email") or "").strip()
            password_val = data.get("password")
            if not email_raw:
                return False, {}, "Email or employee ID is required"
            if not password_val:
                return False, {}, "Password is required"
            return True, {"email": email_raw, "password": password_val}, ""

        try:
            contract = LoginRequest(**data)
            return True, contract.model_dump(), ""
        except Exception as e:
            error_msg = str(e)
            if "email" in error_msg.lower():
                return False, {}, "Invalid email format"
            elif "password" in error_msg.lower():
                return False, {}, "Password is required"
            return False, {}, error_msg
    
    @staticmethod
    def validate_refresh_token(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate refresh token request
        
        Args:
            data: Plain dictionary with refresh token
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            contract = RefreshTokenRequest(**data)
            return True, contract.model_dump(), ""
        except Exception as e:
            return False, {}, f"Invalid refresh token request: {str(e)}"
    
    @staticmethod
    def validate_logout(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate logout request
        
        Args:
            data: Plain dictionary with optional refresh token
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            contract = LogoutRequest(**data)
            return True, contract.model_dump(), ""
        except Exception as e:
            return False, {}, f"Invalid logout request: {str(e)}"