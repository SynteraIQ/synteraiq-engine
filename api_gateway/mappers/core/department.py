"""
Department Mapper - Transforms department data to response dictionaries

Following the architecture pattern:
- Service returns department data
- Mapper transforms to response format
- No business logic, only transformation
"""

from typing import Any, Dict, List, Optional
from uuid import UUID


class DepartmentMapper:
    """Mapper for transforming department data to response dictionaries"""

    @staticmethod
    def to_department_response(department_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform department data to response dictionary.

        Args:
            department_data: Department data from service

        Returns:
            Dictionary with department response data
        """
        if not department_data:
            return None

        return {
            "id": department_data.get("id"),
            "name": department_data.get("name"),
            "code": department_data.get("code"),
            "description": department_data.get("description"),
            "parent_id": department_data.get("parent_id"),
            "manager_id": department_data.get("manager_id"),
            "cost_center": department_data.get("cost_center"),
            "annual_budget": department_data.get("annual_budget"),
            "currency": department_data.get("currency", "USD"),
            "email": department_data.get("email"),
            "phone": department_data.get("phone"),
            "location": department_data.get("location"),
            "level": department_data.get("level", 0),
            "full_path": department_data.get("full_path"),
            "is_active": department_data.get("is_active", True),
            "created_at": department_data.get("created_at"),
            "updated_at": department_data.get("updated_at")
        }

    @staticmethod
    def to_tree_node_response(node_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform department tree node to response dictionary.

        Args:
            node_data: Department node data from service

        Returns:
            Dictionary with tree node response data
        """
        if not node_data:
            return None

        return {
            "id": node_data.get("id"),
            "name": node_data.get("name"),
            "code": node_data.get("code"),
            "description": node_data.get("description"),
            "parent_id": node_data.get("parent_id"),
            "manager_id": node_data.get("manager_id"),
            "cost_center": node_data.get("cost_center"),
            "level": node_data.get("level", 0),
            "full_path": node_data.get("full_path"),
            "is_active": node_data.get("is_active", True),
            "has_children": node_data.get("has_children", False),
            "children": [
                DepartmentMapper.to_tree_node_response(child)
                for child in node_data.get("children", [])
            ],
            "created_at": node_data.get("created_at")
        }

    @staticmethod
    def to_list_response(departments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Transform list of departments to response list.

        Args:
            departments: List of department data from service

        Returns:
            List of department response dictionaries
        """
        return [
            DepartmentMapper.to_department_response(dept)
            for dept in departments
            if dept
        ]

    @staticmethod
    def to_tree_response(tree_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Transform department tree to response format.

        Args:
            tree_data: Tree data from service

        Returns:
            List of tree node response dictionaries
        """
        return [
            DepartmentMapper.to_tree_node_response(node)
            for node in tree_data
            if node
        ]

    @staticmethod
    def to_move_response(move_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform department move result to response dictionary.

        Args:
            move_data: Move result data from service

        Returns:
            Dictionary with move response data
        """
        if not move_data:
            return None

        return {
            "id": move_data.get("id"),
            "name": move_data.get("name"),
            "code": move_data.get("code"),
            "old_parent_id": move_data.get("old_parent_id"),
            "new_parent_id": move_data.get("new_parent_id"),
            "level": move_data.get("level", 0),
            "full_path": move_data.get("full_path"),
            "moved": True
        }

    @staticmethod
    def to_children_response(children_data: List[Dict[str, Any]], recursive: bool = False) -> Dict[str, Any]:
        """
        Transform department children to response dictionary.

        Args:
            children_data: Children data from service
            recursive: Whether this was a recursive query

        Returns:
            Dictionary with children response data
        """
        return {
            "children": DepartmentMapper.to_list_response(children_data),
            "total": len(children_data),
            "recursive": recursive
        }