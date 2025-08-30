"""
Workflow Definition Validator - Validates definition-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional, List
from uuid import UUID
from datetime import datetime

from api_gateway.contracts.v1.workflow.definition import (
    CreateWorkflowDefinitionRequest,
    UpdateWorkflowDefinitionRequest,
    PublishWorkflowDefinitionRequest,
    WorkflowDefinitionStatus
)


class WorkflowDefinitionValidator:
    """Validates workflow definition-related requests using contracts"""
    
    @staticmethod
    def validate_create_workflow_definition(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate create workflow definition request
        
        Args:
            data: Plain dictionary with workflow definition data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = CreateWorkflowDefinitionRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Workflow name is required"
            elif "schema_json" in error_msg.lower():
                return False, {}, "Workflow schema is required"
            elif "sla_days" in error_msg.lower():
                return False, {}, "SLA days must be a positive integer"
            elif "tat_hours" in error_msg.lower():
                return False, {}, "TAT hours must be a positive integer"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_update_workflow_definition(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update workflow definition request
        
        Args:
            data: Plain dictionary with update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UpdateWorkflowDefinitionRequest(**data)
            
            # Return validated data as dict (exclude unset fields)
            return True, contract.dict(exclude_unset=True), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Workflow name must not be empty"
            elif "sla_days" in error_msg.lower():
                return False, {}, "SLA days must be a positive integer"
            elif "tat_hours" in error_msg.lower():
                return False, {}, "TAT hours must be a positive integer"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_publish_workflow_definition(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate publish workflow definition request
        
        Args:
            data: Plain dictionary with publish data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = PublishWorkflowDefinitionRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            error_msg = str(e)
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_list_filters(
        status: Optional[str] = None,
        category: Optional[str] = None,
        workspace_id: Optional[str] = None,
        created_by: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate list workflow definitions filters
        
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Validate page
        if page < 1:
            return False, {}, "Page must be greater than 0"
        
        # Validate page_size
        if page_size < 1 or page_size > 100:
            return False, {}, "Page size must be between 1 and 100"
        
        # Validate status if provided
        if status:
            try:
                WorkflowDefinitionStatus(status)
            except ValueError:
                valid_statuses = [s.value for s in WorkflowDefinitionStatus]
                return False, {}, f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        
        # Validate UUIDs if provided
        if workspace_id:
            try:
                UUID(workspace_id)
            except ValueError:
                return False, {}, "Invalid workspace ID format"
        
        if created_by:
            try:
                UUID(created_by)
            except ValueError:
                return False, {}, "Invalid created_by ID format"
        
        return True, {
            "status": status,
            "category": category,
            "workspace_id": UUID(workspace_id) if workspace_id else None,
            "created_by": UUID(created_by) if created_by else None,
            "page": page,
            "page_size": page_size
        }, ""
    
    @staticmethod
    def validate_deprecate_workflow_definition(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate deprecate workflow definition request
        
        Args:
            data: Plain dictionary with deprecation data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Simple validation for deprecation (might have reason field)
        reason = data.get("reason", "")
        if reason and len(reason) > 500:
            return False, {}, "Deprecation reason too long (max 500 characters)"
        
        return True, {
            "reason": reason
        }, ""
    
    @staticmethod
    def validate_search_parameters(
        status: Optional[str] = None,
        category: Optional[str] = None,
        workspace_id: Optional[str] = None,
        search: Optional[str] = None,
        tags: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 10
    ) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate search/list parameters
        
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Validate page
        if page < 1:
            return False, {}, "Page must be greater than 0"
        
        # Validate page_size
        if page_size < 1 or page_size > 100:
            return False, {}, "Page size must be between 1 and 100"
        
        # Validate status if provided
        if status:
            try:
                WorkflowDefinitionStatus(status)
            except ValueError:
                valid_statuses = [s.value for s in WorkflowDefinitionStatus]
                return False, {}, f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        
        # Validate workspace_id if provided
        if workspace_id:
            try:
                UUID(workspace_id)
            except ValueError:
                return False, {}, "Invalid workspace ID format"
        
        # Validate search length
        if search and len(search) > 200:
            return False, {}, "Search term too long (max 200 characters)"
        
        # Validate tags
        if tags:
            if len(tags) > 10:
                return False, {}, "Too many tags (max 10)"
            for tag in tags:
                if not tag or len(tag) > 50:
                    return False, {}, "Invalid tag format (max 50 characters each)"
        
        return True, {
            "status": status,
            "category": category,
            "workspace_id": UUID(workspace_id) if workspace_id else None,
            "search": search,
            "tags": tags or [],
            "page": page,
            "page_size": page_size
        }, ""
    
    @staticmethod
    def validate_workflow_slug(slug: str) -> Tuple[bool, str]:
        """
        Validate workflow slug format
        
        Args:
            slug: Workflow slug to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not slug:
            return False, "Slug cannot be empty"
        
        if len(slug) < 3:
            return False, "Slug must be at least 3 characters"
        
        if len(slug) > 50:
            return False, "Slug cannot exceed 50 characters"
        
        # Check for valid slug characters (alphanumeric, hyphens, underscores)
        if not all(c.isalnum() or c in '-_' for c in slug):
            return False, "Slug can only contain letters, numbers, hyphens, and underscores"
        
        if slug.startswith('-') or slug.endswith('-'):
            return False, "Slug cannot start or end with a hyphen"
        
        return True, ""