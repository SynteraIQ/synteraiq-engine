"""
Workspace Mapper - Transforms workspace entities to response dictionaries

Clean architecture implementation:
- Converts workspace entities to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from uuid import UUID


class WorkspaceMapper:
    """Maps workspace entities to response dictionaries"""
    
    @staticmethod
    def to_response_dict(workspace: Any) -> Dict[str, Any]:
        """
        Transform workspace entity to response dictionary.
        
        Args:
            workspace: Workspace entity or dict with workspace data
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(workspace, dict):
            # Handle dictionary input
            return {
                "id": str(workspace.get("id")) if workspace.get("id") else None,
                "name": workspace.get("name"),
                "slug": workspace.get("slug"),
                "description": workspace.get("description"),
                "account_id": str(workspace.get("account_id")) if workspace.get("account_id") else None,
                "is_default": workspace.get("is_default", False),
                "is_active": workspace.get("is_active", True),
                "settings": workspace.get("settings", {}),
                "member_count": workspace.get("member_count", 0),
                "created_at": WorkspaceMapper._format_datetime(workspace.get("created_at")),
                "updated_at": WorkspaceMapper._format_datetime(workspace.get("updated_at")),
                "created_by": str(workspace.get("created_by")) if workspace.get("created_by") else None
            }
        else:
            # Handle SQLAlchemy entity object - extract only the specific fields we need
            # This prevents SQLAlchemy metadata and other internal attributes from being serialized
            workspace_dict = {}
            
            # Primary fields
            if hasattr(workspace, 'id') and workspace.id:
                workspace_dict["id"] = str(workspace.id)
            else:
                workspace_dict["id"] = None
                
            workspace_dict["name"] = getattr(workspace, 'name', None)
            workspace_dict["slug"] = getattr(workspace, 'slug', None) 
            workspace_dict["description"] = getattr(workspace, 'description', None)
            
            if hasattr(workspace, 'account_id') and workspace.account_id:
                workspace_dict["account_id"] = str(workspace.account_id)
            else:
                workspace_dict["account_id"] = None
                
            workspace_dict["is_default"] = getattr(workspace, 'is_default', False)
            workspace_dict["is_active"] = True  # Default for all workspaces
            
            # Extract settings from metadata if available
            metadata = getattr(workspace, 'metadata', {}) or {}
            workspace_dict["settings"] = metadata.get('settings', {})
            
            workspace_dict["member_count"] = 0  # Will be enriched by service
            workspace_dict["created_at"] = WorkspaceMapper._format_datetime(getattr(workspace, 'created_at', None))
            workspace_dict["updated_at"] = WorkspaceMapper._format_datetime(getattr(workspace, 'updated_at', None))
            workspace_dict["created_by"] = None  # Field doesn't exist on entity
            
            return workspace_dict
    
    @staticmethod
    def to_list_response_dict(workspaces: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of workspaces to list response dictionary.
        
        Args:
            workspaces: List of workspace entities or dicts
            total: Total count for pagination
            
        Returns:
            Dictionary with workspaces list and metadata
        """
        return {
            "items": [WorkspaceMapper.to_response_dict(workspace) for workspace in workspaces],
            "total": total,
            "count": len(workspaces)
        }
    
    @staticmethod
    def to_detail_dict(workspace_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform workspace data to detailed response.
        
        Args:
            workspace_data: Dict[str, Any]ionary with workspace details including members
            
        Returns:
            Dictionary formatted for detailed response
        """
        base_response = WorkspaceMapper.to_response_dict(workspace_data.get("workspace", workspace_data))
        
        # Add additional details if available
        if "members" in workspace_data:
            base_response["members"] = workspace_data["members"]
            base_response["member_count"] = len(workspace_data["members"])
        
        if "owner" in workspace_data:
            base_response["owner"] = workspace_data["owner"]
        
        if "stats" in workspace_data:
            base_response["stats"] = workspace_data["stats"]
        
        return base_response
    
    @staticmethod
    def to_member_dict(member_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform workspace member data to response dictionary.
        
        Args:
            member_data: Dict[str, Any]ionary with member data
            
        Returns:
            Dictionary formatted for member response
        """
        return {
            "user_id": str(member_data.get("user_id")) if member_data.get("user_id") else None,
            "workspace_id": str(member_data.get("workspace_id")) if member_data.get("workspace_id") else None,
            "email": member_data.get("email"),
            "first_name": member_data.get("first_name"),
            "last_name": member_data.get("last_name"),
            "role": member_data.get("role"),
            "permissions": member_data.get("permissions", []),
            "is_active": member_data.get("is_active", True),
            "joined_at": WorkspaceMapper._format_datetime(member_data.get("joined_at")),
            "invited_by": str(member_data.get("invited_by")) if member_data.get("invited_by") else None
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