"""
User Mapper - Transforms user entities to response dictionaries

Clean architecture implementation:
- Converts user entities to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from uuid import UUID


class UserMapper:
    """Maps user entities to response dictionaries"""
    
    @staticmethod
    def to_response_dict(user: Any) -> Dict[str, Any]:
        """
        Transform user entity to response dictionary.
        
        Args:
            user: User entity or dict with user data
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(user, dict):
            # Handle dictionary input
            return {
                "id": str(user.get("id")) if user.get("id") else None,
                "email": user.get("email"),
                "first_name": user.get("first_name"),
                "last_name": user.get("last_name"),
                "full_name": f"{user.get('first_name', '')} {user.get('last_name', '')}".strip(),
                "is_active": user.get("is_active", True),
                "is_verified": user.get("is_verified", False),
                "account_id": str(user.get("account_id")) if user.get("account_id") else None,
                "workspace_id": str(user.get("workspace_id")) if user.get("workspace_id") else None,
                "roles": user.get("roles", []),
                "permissions": user.get("permissions", []),
                "created_at": UserMapper._format_datetime(user.get("created_at")),
                "updated_at": UserMapper._format_datetime(user.get("updated_at")),
                "last_login_at": UserMapper._format_datetime(user.get("last_login_at")),
                "metadata": user.get("metadata", {})
            }
        else:
            # Handle entity object
            return {
                "id": str(user.id) if hasattr(user, 'id') else None,
                "email": user.email if hasattr(user, 'email') else None,
                "first_name": user.first_name if hasattr(user, 'first_name') else None,
                "last_name": user.last_name if hasattr(user, 'last_name') else None,
                "full_name": f"{user.first_name or ''} {user.last_name or ''}".strip() if hasattr(user, 'first_name') else "",
                "is_active": user.is_active if hasattr(user, 'is_active') else True,
                "is_verified": user.is_verified if hasattr(user, 'is_verified') else False,
                "account_id": str(user.account_id) if hasattr(user, 'account_id') and user.account_id else None,
                "workspace_id": str(user.workspace_id) if hasattr(user, 'workspace_id') and user.workspace_id else None,
                "roles": [],
                "permissions": [],
                "created_at": UserMapper._format_datetime(user.created_at if hasattr(user, 'created_at') else None),
                "updated_at": UserMapper._format_datetime(user.updated_at if hasattr(user, 'updated_at') else None),
                "last_login_at": UserMapper._format_datetime(user.last_login_at if hasattr(user, 'last_login_at') else None),
                "metadata": user.metadata if hasattr(user, 'metadata') else {}
            }
    
    @staticmethod
    def to_list_response_dict(users: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of users to list response dictionary.
        
        Args:
            users: List of user entities or dicts
            total: Total count for pagination
            
        Returns:
            Dictionary with users list and metadata
        """
        return {
            "items": [UserMapper.to_response_dict(user) for user in users],
            "total": total,
            "count": len(users)
        }
    
    @staticmethod
    def to_profile_dict(user_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform user data to profile response.
        
        Args:
            user_data: Dict[str, Any]ionary with user profile data
            
        Returns:
            Dictionary formatted for profile response
        """
        return {
            "id": str(user_data.get("id")) if user_data.get("id") else None,
            "email": user_data.get("email"),
            "first_name": user_data.get("first_name"),
            "last_name": user_data.get("last_name"),
            "full_name": f"{user_data.get('first_name', '')} {user_data.get('last_name', '')}".strip(),
            "avatar_url": user_data.get("avatar_url"),
            "phone": user_data.get("phone"),
            "timezone": user_data.get("timezone", "UTC"),
            "language": user_data.get("language", "en"),
            "is_active": user_data.get("is_active", True),
            "is_verified": user_data.get("is_verified", False),
            "account": user_data.get("account"),
            "workspace": user_data.get("workspace"),
            "roles": user_data.get("roles", []),
            "permissions": user_data.get("permissions", []),
            "preferences": user_data.get("preferences", {}),
            "created_at": UserMapper._format_datetime(user_data.get("created_at")),
            "last_login_at": UserMapper._format_datetime(user_data.get("last_login_at"))
        }
    
    @staticmethod
    def _format_datetime(dt: Any) -> Optional[str]:
        """Format datetime to ISO string"""
        if dt is None:
            return None
        if isinstance(dt, str):
            return dt
        if isinstance(dt, datetime):
            return dt.isoformat()
        return str(dt)