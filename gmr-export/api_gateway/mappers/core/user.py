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
from ..base_display_mapper import BaseDisplayMapper


class UserMapper(BaseDisplayMapper):
    """Maps user entities to response dictionaries"""

    @classmethod
    def to_response_dict(cls, user: Any, include_display: bool = True) -> Dict[str, Any]:
        """
        Transform user entity to response dictionary with display fields.

        Args:
            user: User entity or dict with user data
            include_display: Whether to include _display fields

        Returns:
            Dictionary formatted for API response with display fields
        """
        if isinstance(user, dict):
            # Handle dictionary input
            base_data = {
                "id": str(user.get("id")) if user.get("id") else None,
                "email": user.get("email"),
                "first_name": user.get("first_name"),
                "last_name": user.get("last_name"),
                "full_name": f"{user.get('first_name', '')} {user.get('last_name', '')}".strip(),
                "is_active": user.get("is_active", True),
                "is_verified": user.get("is_verified", False),
                "account_id": str(user.get("account_id")) if user.get("account_id") else None,
                "workspace_id": str(user.get("workspace_id")) if user.get("workspace_id") else None,
                "workspace_ids": [str(w) for w in (user.get("workspace_ids") or ([] if not user.get("workspace_id") else [user.get("workspace_id")]))],
                "created_at": cls._format_datetime(user.get("created_at")),
                "updated_at": cls._format_datetime(user.get("updated_at")),
                "last_login_at": cls._format_datetime(user.get("last_login_at")),
                "metadata": user.get("settings", {})
            }

            # Add roles (excluding permissions for cleaner response)
            if user.get("roles"):
                roles_formatted = cls._format_roles(user.get("roles"))
                base_data["roles"] = roles_formatted
                base_data["role_ids"] = [r.get("id") for r in roles_formatted if r.get("id")]
            else:
                base_data["roles"] = []
                base_data["role_ids"] = []

            # Add departments
            if user.get("departments"):
                departments_formatted = cls._format_departments(user.get("departments"))
                base_data["departments"] = departments_formatted
                base_data["department_ids"] = [d.get("id") for d in departments_formatted if d.get("id")]
            elif user.get("department_memberships"):
                departments_formatted = cls._format_departments(user.get("department_memberships"))
                base_data["departments"] = departments_formatted
                base_data["department_ids"] = [d.get("id") for d in departments_formatted if d.get("id")]
            else:
                base_data["departments"] = []
                base_data["department_ids"] = []

            # Add display fields if requested
            if include_display:
                base_data = cls.add_standard_display_fields(base_data)
                base_data["status_display"] = "Active" if user.get("is_active", True) else "Inactive"

                # Add additional display fields for consistency
                if base_data.get("last_login_at"):
                    base_data["last_login_at_relative"] = cls.format_relative_time(base_data.get("last_login_at"))

            return base_data
        else:
            # Handle entity object
            # Extract account_id and workspace_id from memberships
            account_id = None
            workspace_id = None

            # Get account from account_memberships
            if hasattr(user, 'account_memberships') and user.account_memberships:
                account_id = str(user.account_memberships[0].account_id) if user.account_memberships[0].account_id else None

            # Get workspace from workspace_memberships (prefer user preference, else default workspace, else first active)
            workspace_ids: List[str] = []
            primary_workspace_id: Optional[str] = None
            if hasattr(user, 'workspace_memberships') and user.workspace_memberships:
                for membership in user.workspace_memberships:
                    if hasattr(membership, 'workspace_id') and membership.workspace_id:
                        # prefer default workspace
                        if hasattr(membership, 'workspace') and getattr(membership.workspace, 'is_default', False):
                            primary_workspace_id = str(membership.workspace_id)
                        # capture active as fallback
                        if hasattr(membership, 'status') and membership.status == 'active' and not workspace_id:
                            workspace_id = str(membership.workspace_id)
                        workspace_ids.append(str(membership.workspace_id))
                # Fallback primary if none marked active
                if primary_workspace_id:
                    workspace_id = primary_workspace_id
                elif not workspace_id and workspace_ids:
                    workspace_id = workspace_ids[0]

            # Use user.settings default if present
            user_default_ws = None
            try:
                if hasattr(user, 'settings') and isinstance(user.settings, dict):
                    user_default_ws = user.settings.get('default_workspace_id')
            except Exception:
                user_default_ws = None

            if user_default_ws and str(user_default_ws) in workspace_ids:
                workspace_id = str(user_default_ws)

            base_data = {
                "id": str(user.id) if hasattr(user, 'id') else None,
                "email": user.email if hasattr(user, 'email') else None,
                "first_name": user.first_name if hasattr(user, 'first_name') else None,
                "last_name": user.last_name if hasattr(user, 'last_name') else None,
                "full_name": f"{user.first_name or ''} {user.last_name or ''}".strip() if hasattr(user, 'first_name') else "",
                "is_active": user.status == 'active' if hasattr(user, 'status') else True,
                "is_verified": user.email_verified if hasattr(user, 'email_verified') else False,
                "account_id": account_id,
                "workspace_id": workspace_id,
                "workspace_ids": workspace_ids,
                "default_workspace_id": str(user_default_ws) if user_default_ws else None,
                "created_at": cls._format_datetime(user.created_at if hasattr(user, 'created_at') else None),
                "updated_at": cls._format_datetime(user.updated_at if hasattr(user, 'updated_at') else None),
                "last_login_at": cls._format_datetime(user.last_login_at if hasattr(user, 'last_login_at') else None),
                "metadata": user.settings if hasattr(user, 'settings') else {}
            }

            # Add roles from user_roles relationship
            if hasattr(user, 'user_roles') and user.user_roles:
                roles_formatted = cls._format_roles(user.user_roles)
                base_data["roles"] = roles_formatted
                base_data["role_ids"] = [r.get("id") for r in roles_formatted if r.get("id")]
            else:
                base_data["roles"] = []
                base_data["role_ids"] = []

            # Add departments from department_memberships relationship
            if hasattr(user, 'department_memberships') and user.department_memberships:
                departments_formatted = cls._format_departments(user.department_memberships)
                base_data["departments"] = departments_formatted
                base_data["department_ids"] = [d.get("id") for d in departments_formatted if d.get("id")]
            else:
                base_data["departments"] = []
                base_data["department_ids"] = []

            # Add display fields if requested
            if include_display:
                base_data = cls.add_standard_display_fields(base_data, user)
                base_data["status_display"] = "Active" if base_data["is_active"] else "Inactive"

                # Add additional display fields for consistency
                if base_data.get("last_login_at"):
                    base_data["last_login_at_relative"] = cls.format_relative_time(base_data.get("last_login_at"))

            return base_data

    @classmethod
    def to_list_response_dict(cls, users: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of users to list response dictionary.

        Args:
            users: List of user entities or dicts
            total: Total count for pagination

        Returns:
            Dictionary with users list and metadata
        """
        return {
            "items": [cls.to_response_dict(user, include_display=True) for user in users],
            "total": total,
            "count": len(users)
        }

    @staticmethod
    def _format_roles(roles: Any) -> List[Dict[str, Any]]:
        """
        Format roles for response.

        Args:
            roles: List of role entities or user_role relationships

        Returns:
            List of formatted role dictionaries
        """
        if not roles:
            return []

        formatted_roles = []
        for role_item in roles:
            if isinstance(role_item, dict):
                # Handle dict format
                assigned_at = role_item.get("assigned_at")
                formatted_roles.append({
                    "id": str(role_item.get("role_id") or role_item.get("id", "")),
                    "name": role_item.get("role_name") or role_item.get("name", ""),
                    "description": role_item.get("role_description") or role_item.get("description", ""),
                    "assigned_at": UserMapper._format_datetime(assigned_at),
                    "assigned_at_display": UserMapper.format_relative_time(assigned_at)
                })
            elif hasattr(role_item, 'role'):
                # Handle user_role relationship
                role = role_item.role
                assigned_at = role_item.created_at if hasattr(role_item, 'created_at') else None
                formatted_roles.append({
                    "id": str(role.id) if hasattr(role, 'id') else "",
                    "name": role.name if hasattr(role, 'name') else "",
                    "description": role.description if hasattr(role, 'description') else "",
                    "assigned_at": UserMapper._format_datetime(assigned_at),
                    "assigned_at_display": UserMapper.format_relative_time(assigned_at)
                })
            elif hasattr(role_item, 'name'):
                # Handle direct role entity
                formatted_roles.append({
                    "id": str(role_item.id) if hasattr(role_item, 'id') else "",
                    "name": role_item.name if hasattr(role_item, 'name') else "",
                    "description": role_item.description if hasattr(role_item, 'description') else "",
                    "assigned_at": None,
                    "assigned_at_display": ""
                })

        return formatted_roles

    @staticmethod
    def _format_departments(departments: Any) -> List[Dict[str, Any]]:
        """
        Format departments for response.

        Args:
            departments: List of department entities or department_membership relationships

        Returns:
            List of formatted department dictionaries
        """
        if not departments:
            return []

        formatted_depts = []
        for dept_item in departments:
            if isinstance(dept_item, dict):
                # Handle dict format
                formatted_depts.append({
                    "id": str(dept_item.get("department_id") or dept_item.get("id", "")),
                    "name": dept_item.get("department_name") or dept_item.get("name", ""),
                    "code": dept_item.get("department_code") or dept_item.get("code", ""),
                    "is_primary": dept_item.get("is_primary", False)
                })
            elif hasattr(dept_item, 'department'):
                # Handle department_membership relationship
                dept = dept_item.department
                formatted_depts.append({
                    "id": str(dept.id) if hasattr(dept, 'id') else "",
                    "name": dept.name if hasattr(dept, 'name') else "",
                    "code": dept.code if hasattr(dept, 'code') else "",
                    "is_primary": dept_item.is_primary if hasattr(dept_item, 'is_primary') else False
                })
            elif hasattr(dept_item, 'name'):
                # Handle direct department entity
                formatted_depts.append({
                    "id": str(dept_item.id) if hasattr(dept_item, 'id') else "",
                    "name": dept_item.name if hasattr(dept_item, 'name') else "",
                    "code": dept_item.code if hasattr(dept_item, 'code') else "",
                    "is_primary": False
                })

        return formatted_depts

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
