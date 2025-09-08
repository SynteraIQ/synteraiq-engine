"""
Auth Mapper - Transforms authentication data to response dictionaries

Following the architecture pattern:
- Service returns auth data or tokens
- Mapper transforms to response format
- No business logic, only transformation
"""

from typing import Any, Dict, Optional, Type
from uuid import UUID
from datetime import datetime


class AuthMapper:
    """Mapper for transforming auth data to response dictionaries"""
    
    @staticmethod
    def to_login_response(
        access_token: str,
        refresh_token: str,
        user_data: Dict[str, Any],
        account_data: Dict[str, Any],
        workspace_data: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Transform login result to response dictionary
        
        Args:
            access_token: JWT access token
            refresh_token: JWT refresh token
            user_data: User information
            account_data: Account information
            workspace_data: Workspace information (optional - can be None)
            
        Returns:
            Dictionary with login response data
        """
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user_id": str(user_data.get("id", "")),
            "email": user_data.get("email", ""),
            "first_name": user_data.get("first_name"),
            "last_name": user_data.get("last_name"),
            "account_id": str(account_data.get("id", "")),
            "account_slug": account_data.get("slug", ""),
            "account_name": account_data.get("name"),
            "account_status": account_data.get("status", ""),  # Include for setup detection
            "workspace_id": str(workspace_data.get("id", "")) if workspace_data else None,
            "workspace_slug": workspace_data.get("slug", "") if workspace_data else None,
            "workspace_name": workspace_data.get("name") if workspace_data else None
        }
    
    @staticmethod
    def to_refresh_response(
        access_token: str,
        expires_in: int = 3600
    ) -> Dict[str, Any]:
        """
        Transform refresh token result to response dictionary
        
        Args:
            access_token: New JWT access token
            expires_in: Token expiration time in seconds
            
        Returns:
            Dictionary with refresh response data
        """
        return {
            "access_token": access_token,
            "expires_in": expires_in
        }
    
    @staticmethod
    def to_logout_response(logged_out: bool = True) -> Dict[str, Any]:
        """
        Transform logout result to response dictionary
        
        Args:
            logged_out: Whether logout was successful
            
        Returns:
            Dictionary with logout response data
        """
        return {
            "logged_out": logged_out,
            "message": "Successfully logged out" if logged_out else "Logout failed"
        }
    
    @staticmethod
    def to_user_info_response(
        current_user: Any,
        user_info: Dict[str, Any],
        default_workspace_id: Optional[UUID] = None,
        roles: Optional[list] = None,
        account_info: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Transform user info to response dictionary
        
        Args:
            current_user: CurrentUser object
            user_info: User info from service
            default_workspace_id: User's default workspace ID
            roles: User's roles list
            account_info: Account info dict with slug and status
            
        Returns:
            Dictionary with user info response data
        """
        account_info = account_info or {}
        return {
            "id": str(current_user.id),
            "email": current_user.email,
            "first_name": current_user.first_name,
            "last_name": current_user.last_name,
            "account_id": str(current_user.account_id) if current_user.account_id else None,
            "account_slug": account_info.get("slug", ""),
            "account_status": account_info.get("status", ""),
            "workspace_id": str(default_workspace_id) if default_workspace_id else None,
            "roles": roles if roles is not None else [],
            "permissions": current_user.permissions,
            "accounts": user_info.get("accounts", [])
        }
    
    @staticmethod
    def to_token_response(
        access_token: str,
        token_type: str = "bearer"
    ) -> Dict[str, Any]:
        """
        Transform token to response dictionary
        
        Args:
            access_token: JWT access token
            token_type: Type[Any]of token (default: bearer)
            
        Returns:
            Dictionary with token response data
        """
        return {
            "access_token": access_token,
            "token_type": token_type
        }