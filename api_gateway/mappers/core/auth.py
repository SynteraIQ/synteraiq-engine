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
        workspace_data: Optional[Dict[str, Any]],
        account_status: Optional[str] = None,
        include_iq_modules: bool = True,
        iq_modules_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Transform login result to response dictionary

        Args:
            access_token: JWT access token
            refresh_token: JWT refresh token
            user_data: User information
            account_data: Account information
            workspace_data: Workspace information (optional - can be None)
            account_status: Account status
            include_iq_modules: Whether to include IQ modules catalog
            iq_modules_data: Pre-fetched IQ modules data (optional - if provided, will use this instead of fetching)

        Returns:
            Dictionary with login response data
        """
        # Extract roles and permissions from JWT token
        from core_platform.services.token_service import decode_token
        token_payload = decode_token(access_token)

        response = {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": {
                "id": str(user_data.get("id", "")),
                "email": user_data.get("email", ""),
                "first_name": user_data.get("first_name"),
                "last_name": user_data.get("last_name"),
                "roles": token_payload.get("roles", []) if token_payload else [],
                "permissions": token_payload.get("permissions", []) if token_payload else []
            },
            "account": {
                "id": str(account_data.get("id", "")),
                "slug": account_data.get("slug", ""),
                "name": account_data.get("name"),
                "status": account_status or token_payload.get("account_status") if token_payload else account_status
            },
            "workspace": {
                "id": str(workspace_data.get("id", "")),
                "slug": workspace_data.get("slug", ""),
                "name": workspace_data.get("name")
            } if workspace_data else None
        }

        # Include IQ modules catalog if requested
        if include_iq_modules:
            # If pre-fetched IQ modules data is provided, use it
            if iq_modules_data:
                response["iq_modules"] = iq_modules_data
            else:
                # Fall back to basic catalog without deployment info (for backward compatibility)
                from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog

                # Get user permissions from token payload
                user_permissions = token_payload.get("permissions", []) if token_payload else []

                # Prepare workspace settings
                workspace_settings = {}
                workspace_enabled_modules = []
                if workspace_data and workspace_data.get("settings"):
                    workspace_settings = workspace_data.get("settings", {})
                    workspace_enabled_modules = workspace_settings.get("iq_modules", [])

                # Get catalog with access control fields
                catalog = get_iq_modules_catalog(
                    user_permissions=user_permissions,
                    workspace_settings=workspace_settings
                )

                # Add workspace context
                catalog["workspace_context"] = {
                    "workspace_id": str(workspace_data.get("id", "")) if workspace_data else None,
                    "enabled_modules": workspace_enabled_modules,
                    "account_slug": account_data.get("slug", "")
                }

                response["iq_modules"] = catalog

        return response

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
            roles: List of user roles
            account_info: Account information
            
        Returns:
            Dictionary with user info response data
        """
        return {
            "id": str(current_user.id),
            "email": current_user.email,
            "first_name": current_user.first_name,
            "last_name": current_user.last_name,
            "account": {
                "id": str(current_user.account_id) if current_user.account_id else None,
                "name": account_info.get("name") if account_info else None,
                "slug": account_info.get("slug") if account_info else None
            } if current_user.account_id else None,
            "current_workspace_id": str(current_user.workspace_id) if hasattr(current_user, 'workspace_id') and current_user.workspace_id else str(default_workspace_id) if default_workspace_id else None,
            "default_workspace_id": str(default_workspace_id) if default_workspace_id else None,
            "roles": getattr(current_user, 'roles', []) if roles is None else roles,
            "permissions": getattr(current_user, 'permissions', [])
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
            token_type: Type of token (default: bearer)

        Returns:
            Dictionary with token response data
        """
        return {
            "access_token": access_token,
            "token_type": token_type
        }


