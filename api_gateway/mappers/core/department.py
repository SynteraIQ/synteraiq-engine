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


class DepartmentMapper:
    """Maps department entities to response dictionaries"""

    @staticmethod
    def to_response_dict(department: Any) -> Dict[str, Any]:
        """
        Transform department entity to response dictionary.

        Args:
            department: Department entity or dict with department data

        Returns:
            Dictionary formatted for API response
        """
        if not department:
            return None

        if isinstance(department, dict):
            # Handle dictionary input
            return {
                "id": str(department.get("id")) if department.get("id") else None,
                "account_id": str(department.get("account_id")) if department.get("account_id") else None,
                "code": department.get("code"),
                "name": department.get("name"),
                "description": department.get("description"),
                "parent_id": str(department.get("parent_id")) if department.get("parent_id") else None,
                "manager_id": str(department.get("manager_id")) if department.get("manager_id") else None,
                "cost_center": department.get("cost_center"),
                "annual_budget": department.get("annual_budget"),
                "currency": department.get("currency", "USD"),
                "is_active": department.get("is_active", True),
                "email": department.get("email"),
                "phone": department.get("phone"),
                "location": department.get("location"),
                "created_at": DepartmentMapper._format_datetime(department.get("created_at")),
                "updated_at": DepartmentMapper._format_datetime(department.get("updated_at")),
                "created_by": str(department.get("created_by")) if department.get("created_by") else None,
                "updated_by": str(department.get("updated_by")) if department.get("updated_by") else None,
                # Computed fields
                "full_path": department.get("full_path"),
                "level": department.get("level", 0),
                "parent_name": department.get("parent_name"),
                "manager_name": department.get("manager_name"),
                "children_count": department.get("children_count", 0)
            }
        else:
            # Handle entity object
            return {
                "id": str(department.id) if hasattr(department, 'id') else None,
                "account_id": str(department.account_id) if hasattr(department, 'account_id') and department.account_id else None,
                "code": department.code if hasattr(department, 'code') else None,
                "name": department.name if hasattr(department, 'name') else None,
                "description": department.description if hasattr(department, 'description') else None,
                "parent_id": str(department.parent_id) if hasattr(department, 'parent_id') and department.parent_id else None,
                "manager_id": str(department.manager_id) if hasattr(department, 'manager_id') and department.manager_id else None,
                "cost_center": department.cost_center if hasattr(department, 'cost_center') else None,
                "annual_budget": department.annual_budget if hasattr(department, 'annual_budget') else None,
                "currency": department.currency if hasattr(department, 'currency') else "USD",
                "is_active": department.is_active if hasattr(department, 'is_active') else True,
                "email": department.email if hasattr(department, 'email') else None,
                "phone": department.phone if hasattr(department, 'phone') else None,
                "location": department.location if hasattr(department, 'location') else None,
                "created_at": DepartmentMapper._format_datetime(department.created_at if hasattr(department, 'created_at') else None),
                "updated_at": DepartmentMapper._format_datetime(department.updated_at if hasattr(department, 'updated_at') else None),
                "created_by": str(department.created_by) if hasattr(department, 'created_by') and department.created_by else None,
                "updated_by": str(department.updated_by) if hasattr(department, 'updated_by') and department.updated_by else None,
                # Computed fields from entity properties (avoid lazy loading)
                "full_path": department.full_path if hasattr(department, 'full_path') else None,
                "level": department.level if hasattr(department, 'level') else 0,
                "parent_name": None,  # Computed in service layer to avoid lazy loading
                "manager_name": None,  # Computed in service layer to avoid lazy loading
                "children_count": 0   # Computed in service layer to avoid lazy loading
            }

    @staticmethod
    def to_list_response_dict(departments: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of departments to list response dictionary.

        Args:
            departments: List of department entities or dicts
            total: Total count for pagination

        Returns:
            Dictionary with departments list and metadata
        """
        return {
            "items": [DepartmentMapper.to_response_dict(department) for department in departments],
            "total": total,
            "count": len(departments)
        }

    @staticmethod
    def to_hierarchy_response_dict(departments: List[Any]) -> Dict[str, Any]:
        """
        Transform list of departments to hierarchy response.

        Args:
            departments: List of department entities in hierarchical order

        Returns:
            Dictionary with departments hierarchy
        """
        return {
            "departments": [DepartmentMapper.to_response_dict(department) for department in departments],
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