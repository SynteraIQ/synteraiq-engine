"""
Department Mapper - Transforms department entities to response dictionaries

Clean architecture implementation:
- Converts department entities to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import Any, Dict, List, Optional
from datetime import datetime
from uuid import UUID
from ..base_display_mapper import BaseDisplayMapper


class DepartmentMapper(BaseDisplayMapper):
    """Maps department entities to response dictionaries"""

    @classmethod
    def to_response_dict(cls, department: Any, include_display: bool = True) -> Dict[str, Any]:
        """
        Transform department entity to response dictionary with display fields.

        Args:
            department: Department entity or dict with department data
            include_display: Whether to include _display fields

        Returns:
            Dictionary formatted for API response with display fields
        """
        if not department:
            return None

        if isinstance(department, dict):
            # Handle dictionary input
            base_data = {
                "id": str(department.get("id")) if department.get("id") else None,
                "account_id": str(department.get("account_id")) if department.get("account_id") else None,
                "code": department.get("code"),
                "name": department.get("name"),
                "description": department.get("description"),
                "parent_id": str(department.get("parent_id")) if department.get("parent_id") else None,
                "manager_id": str(department.get("manager_id")) if department.get("manager_id") else None,
                "cost_center": department.get("cost_center"),
                "annual_budget": department.get("annual_budget"),
                "currency": department.get("currency", "INR"),
                "is_active": department.get("is_active", True),
                "email": department.get("email"),
                "phone": department.get("phone"),
                "location": department.get("location"),
                "created_at": cls._format_datetime(department.get("created_at")),
                "updated_at": cls._format_datetime(department.get("updated_at")),
                "created_by": str(department.get("created_by")) if department.get("created_by") else None,
                "updated_by": str(department.get("updated_by")) if department.get("updated_by") else None,
                # Computed fields
                "full_path": department.get("full_path"),
                "level": department.get("level", 0),
                "parent_name": department.get("parent_name"),
                "manager_name": department.get("manager_name"),
                "children_count": department.get("children_count", 0),
                "member_count": department.get("member_count", 0)
            }

            # Add display fields if requested
            if include_display:
                base_data = cls.add_standard_display_fields(base_data)
                base_data["status_display"] = "Active" if department.get("is_active", True) else "Inactive"
                base_data["budget_display"] = cls.format_currency(
                    department.get("annual_budget"),
                    department.get("currency", "INR")
                ) if department.get("annual_budget") else None
                base_data["hierarchy_display"] = department.get("full_path")

            return base_data
        else:
            # Handle entity object
            base_data = {
                "id": str(department.id) if hasattr(department, 'id') else None,
                "account_id": str(department.account_id) if hasattr(department, 'account_id') and department.account_id else None,
                "code": department.code if hasattr(department, 'code') else None,
                "name": department.name if hasattr(department, 'name') else None,
                "description": department.description if hasattr(department, 'description') else None,
                "parent_id": str(department.parent_id) if hasattr(department, 'parent_id') and department.parent_id else None,
                "manager_id": str(department.manager_id) if hasattr(department, 'manager_id') and department.manager_id else None,
                "cost_center": department.cost_center if hasattr(department, 'cost_center') else None,
                "annual_budget": float(department.annual_budget) if hasattr(department, 'annual_budget') and department.annual_budget else None,
                "currency": department.currency if hasattr(department, 'currency') else "INR",
                "is_active": department.is_active if hasattr(department, 'is_active') else True,
                "email": department.email if hasattr(department, 'email') else None,
                "phone": department.phone if hasattr(department, 'phone') else None,
                "location": department.location if hasattr(department, 'location') else None,
                "created_at": cls._format_datetime(department.created_at if hasattr(department, 'created_at') else None),
                "updated_at": cls._format_datetime(department.updated_at if hasattr(department, 'updated_at') else None),
                "created_by": str(department.created_by) if hasattr(department, 'created_by') and department.created_by else None,
                "updated_by": str(department.updated_by) if hasattr(department, 'updated_by') and department.updated_by else None,
                # Computed fields - safely access relationships
                "full_path": cls._get_full_path(department),
                "level": cls._get_level(department),
                "parent_name": cls._get_parent_name(department),
                "manager_name": cls._get_manager_name(department),
                "children_count": cls._get_children_count(department),
                "member_count": cls._get_member_count(department)
            }

            # Add display fields if requested
            if include_display:
                base_data = cls.add_standard_display_fields(base_data, department)
                base_data["status_display"] = "Active" if base_data["is_active"] else "Inactive"
                base_data["budget_display"] = cls.format_currency(
                    base_data["annual_budget"],
                    base_data["currency"]
                ) if base_data["annual_budget"] else None
                base_data["hierarchy_display"] = base_data["full_path"]

            return base_data

    @classmethod
    def to_list_response_dict(cls, departments: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of departments to list response dictionary with display fields.

        Args:
            departments: List of department entities or dicts
            total: Total count for pagination

        Returns:
            Dictionary with departments list and metadata
        """
        return {
            "items": [cls.to_response_dict(department, include_display=True) for department in departments if department],
            "total": total,
            "count": len(departments)
        }

    @classmethod
    def to_hierarchy_response_dict(cls, departments: List[Any]) -> Dict[str, Any]:
        """
        Transform list of departments to hierarchy response.

        Args:
            departments: List of department entities in hierarchical order

        Returns:
            Dictionary with departments hierarchy
        """
        return {
            "departments": [cls.to_response_dict(department, include_display=True) for department in departments],
            "total": len(departments)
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

    @staticmethod
    def _get_full_path(department: Any) -> Optional[str]:
        """Safely get department full path"""
        try:
            # Check if parent relationship is loaded
            if hasattr(department, '__dict__') and 'parent' in department.__dict__:
                # Parent is loaded, safe to access full_path
                return department.full_path if hasattr(department, 'full_path') else department.name
            else:
                # Parent not loaded, just return name
                return department.name if hasattr(department, 'name') else None
        except Exception:
            # Any error, just return name
            return department.name if hasattr(department, 'name') else None

    @staticmethod
    def _get_level(department: Any) -> int:
        """Safely get department level"""
        try:
            # Check if parent relationship is loaded
            if hasattr(department, '__dict__') and 'parent' in department.__dict__:
                # Parent is loaded, safe to access level
                return department.level if hasattr(department, 'level') else 0
            else:
                # Parent not loaded, check if it's a root department
                return 0 if not (hasattr(department, 'parent_id') and department.parent_id) else 1
        except Exception:
            return 0

    @staticmethod
    def _get_parent_name(department: Any) -> Optional[str]:
        """Safely get parent department name"""
        try:
            # Check if parent relationship is loaded
            if hasattr(department, '__dict__') and 'parent' in department.__dict__:
                # Parent is loaded, safe to access
                return department.parent.name if department.parent else None
            else:
                # Parent not loaded
                return None
        except Exception:
            return None

    @staticmethod
    def _get_manager_name(department: Any) -> Optional[str]:
        """Safely get manager name"""
        try:
            # Check if manager relationship is loaded
            if hasattr(department, '__dict__') and 'manager' in department.__dict__:
                # Manager is loaded, safe to access
                if department.manager:
                    # Try to get full name or email
                    if hasattr(department.manager, 'full_name') and department.manager.full_name:
                        return department.manager.full_name
                    elif hasattr(department.manager, 'first_name') and hasattr(department.manager, 'last_name'):
                        first = department.manager.first_name or ''
                        last = department.manager.last_name or ''
                        return f"{first} {last}".strip() if (first or last) else None
                    elif hasattr(department.manager, 'email'):
                        return department.manager.email
                return None
            else:
                # Manager not loaded
                return None
        except Exception:
            return None

    @staticmethod
    def _get_children_count(department: Any) -> int:
        """Safely get children count"""
        try:
            # Check if children relationship is loaded
            if hasattr(department, '__dict__') and 'children' in department.__dict__:
                # Children is loaded, safe to access
                return len(department.children) if department.children else 0
            else:
                # Children not loaded
                return 0
        except Exception:
            return 0

    @staticmethod
    def _get_member_count(department: Any) -> int:
        """Safely get member count"""
        try:
            # Check if memberships relationship is loaded
            if hasattr(department, '__dict__') and 'memberships' in department.__dict__:
                # Members is loaded, safe to access
                return len(department.memberships) if department.memberships else 0
            elif hasattr(department, 'member_count'):
                # Member count might be pre-calculated
                return department.member_count
            else:
                # Members not loaded
                return 0
        except Exception:
            return 0