"""
Workflow Execution Validator - Validates execution-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional, List
from uuid import UUID
from datetime import datetime

from api_gateway.contracts.v1.workflow.execution import (
    StartWorkflowRunRequest,
    ResubmitWorkflowRunRequest,
    WorkflowRunStatus
)


class WorkflowExecutionValidator:
    """Validates workflow execution-related requests using contracts"""
    
    @staticmethod
    def validate_start_workflow_run(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate start workflow run request
        
        Args:
            data: Plain dictionary with workflow run data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = StartWorkflowRunRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "workflow_definition_id" in error_msg.lower():
                return False, {}, "Invalid workflow definition ID"
            elif "entity_type" in error_msg.lower():
                return False, {}, "Entity type is required"
            elif "entity_id" in error_msg.lower():
                return False, {}, "Invalid entity ID format"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_resubmit_workflow_run(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate resubmit workflow run request
        
        Args:
            data: Plain dictionary with resubmit data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = ResubmitWorkflowRunRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            error_msg = str(e)
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_list_filters(
        status: Optional[str] = None,
        target_entity_type: Optional[str] = None,
        target_entity_id: Optional[str] = None,
        definition_id: Optional[str] = None,
        created_after: Optional[datetime] = None,
        created_before: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 10
    ) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate list workflow runs filters
        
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
                WorkflowRunStatus(status)
            except ValueError:
                valid_statuses = [s.value for s in WorkflowRunStatus]
                return False, {}, f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        
        # Validate UUIDs if provided
        if target_entity_id:
            try:
                UUID(target_entity_id)
            except ValueError:
                return False, {}, "Invalid target entity ID format"
        
        if definition_id:
            try:
                UUID(definition_id)
            except ValueError:
                return False, {}, "Invalid definition ID format"
        
        # Validate date range
        if created_after and created_before and created_after > created_before:
            return False, {}, "created_after cannot be after created_before"
        
        return True, {
            "status": status,
            "target_entity_type": target_entity_type,
            "target_entity_id": UUID(target_entity_id) if target_entity_id else None,
            "definition_id": UUID(definition_id) if definition_id else None,
            "created_after": created_after,
            "created_before": created_before,
            "page": page,
            "page_size": page_size
        }, ""