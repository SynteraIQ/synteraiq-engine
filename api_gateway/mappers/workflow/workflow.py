"""
Workflow Mapper - Transforms workflow entities to response dictionaries

Clean architecture implementation:
- Converts workflow definitions, runs, and steps to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from uuid import UUID


class WorkflowMapper:
    """Maps workflow entities to response dictionaries"""
    
    @staticmethod
    def to_definition_dict(definition: Any) -> Dict[str, Any]:
        """
        Transform workflow definition to response dictionary.
        
        Args:
            definition: WorkflowDefinition entity or dict
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(definition, dict):
            return {
                "id": str(definition.get("id")) if definition.get("id") else None,
                "name": definition.get("name"),
                "description": definition.get("description"),
                "workflow_type": definition.get("workflow_type"),
                "workspace_id": str(definition.get("workspace_id")) if definition.get("workspace_id") else None,
                "account_id": str(definition.get("account_id")) if definition.get("account_id") else None,
                "definition": definition.get("definition", {}),
                "settings": definition.get("settings", {}),
                "is_active": definition.get("is_active", True),
                "version": definition.get("version", "1.0.0"),
                "created_at": WorkflowMapper._format_datetime(definition.get("created_at")),
                "updated_at": WorkflowMapper._format_datetime(definition.get("updated_at")),
                "created_by": str(definition.get("created_by")) if definition.get("created_by") else None
            }
        else:
            return {
                "id": str(definition.id) if hasattr(definition, 'id') else None,
                "name": definition.name if hasattr(definition, 'name') else None,
                "description": definition.description if hasattr(definition, 'description') else None,
                "workflow_type": definition.workflow_type if hasattr(definition, 'workflow_type') else None,
                "workspace_id": str(definition.workspace_id) if hasattr(definition, 'workspace_id') and definition.workspace_id else None,
                "account_id": str(definition.account_id) if hasattr(definition, 'account_id') and definition.account_id else None,
                "definition": definition.definition if hasattr(definition, 'definition') else {},
                "settings": definition.settings if hasattr(definition, 'settings') else {},
                "is_active": definition.is_active if hasattr(definition, 'is_active') else True,
                "version": definition.version if hasattr(definition, 'version') else "1.0.0",
                "created_at": WorkflowMapper._format_datetime(definition.created_at if hasattr(definition, 'created_at') else None),
                "updated_at": WorkflowMapper._format_datetime(definition.updated_at if hasattr(definition, 'updated_at') else None),
                "created_by": str(definition.created_by) if hasattr(definition, 'created_by') and definition.created_by else None
            }
    
    @staticmethod
    def to_run_dict(run: Any) -> Dict[str, Any]:
        """
        Transform workflow run to response dictionary.
        
        Args:
            run: WorkflowRun entity or dict
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(run, dict):
            return {
                "id": str(run.get("id")) if run.get("id") else None,
                "workflow_definition_id": str(run.get("workflow_definition_id")) if run.get("workflow_definition_id") else None,
                "run_number": run.get("run_number"),
                "entity_type": run.get("entity_type"),
                "entity_id": str(run.get("entity_id")) if run.get("entity_id") else None,
                "status": run.get("status"),
                "current_step": run.get("current_step"),
                "context": run.get("context", {}),
                "started_at": WorkflowMapper._format_datetime(run.get("started_at")),
                "completed_at": WorkflowMapper._format_datetime(run.get("completed_at")),
                "started_by": str(run.get("started_by")) if run.get("started_by") else None,
                "workspace_id": str(run.get("workspace_id")) if run.get("workspace_id") else None,
                "account_id": str(run.get("account_id")) if run.get("account_id") else None,
                "error_message": run.get("error_message"),
                "metadata": run.get("metadata", {})
            }
        else:
            return {
                "id": str(run.id) if hasattr(run, 'id') else None,
                "workflow_definition_id": str(run.workflow_definition_id) if hasattr(run, 'workflow_definition_id') and run.workflow_definition_id else None,
                "run_number": run.run_number if hasattr(run, 'run_number') else None,
                "entity_type": run.entity_type if hasattr(run, 'entity_type') else None,
                "entity_id": str(run.entity_id) if hasattr(run, 'entity_id') and run.entity_id else None,
                "status": run.status if hasattr(run, 'status') else None,
                "current_step": run.current_step if hasattr(run, 'current_step') else None,
                "context": run.context if hasattr(run, 'context') else {},
                "started_at": WorkflowMapper._format_datetime(run.started_at if hasattr(run, 'started_at') else None),
                "completed_at": WorkflowMapper._format_datetime(run.completed_at if hasattr(run, 'completed_at') else None),
                "started_by": str(run.started_by) if hasattr(run, 'started_by') and run.started_by else None,
                "workspace_id": str(run.workspace_id) if hasattr(run, 'workspace_id') and run.workspace_id else None,
                "account_id": str(run.account_id) if hasattr(run, 'account_id') and run.account_id else None,
                "error_message": run.error_message if hasattr(run, 'error_message') else None,
                "metadata": {}
            }
    
    @staticmethod
    def to_step_dict(step: Any) -> Dict[str, Any]:
        """
        Transform workflow step to response dictionary.
        
        Args:
            step: StepRun entity or dict
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(step, dict):
            return {
                "id": str(step.get("id")) if step.get("id") else None,
                "workflow_run_id": str(step.get("workflow_run_id")) if step.get("workflow_run_id") else None,
                "step_id": step.get("step_id"),
                "step_name": step.get("step_name"),
                "step_type": step.get("step_type"),
                "status": step.get("status"),
                "context": step.get("context", {}),
                "result": step.get("result", {}),
                "started_at": WorkflowMapper._format_datetime(step.get("started_at")),
                "completed_at": WorkflowMapper._format_datetime(step.get("completed_at")),
                "assigned_to": str(step.get("assigned_to")) if step.get("assigned_to") else None,
                "completed_by": str(step.get("completed_by")) if step.get("completed_by") else None,
                "error_message": step.get("error_message"),
                "retry_count": step.get("retry_count", 0)
            }
        else:
            return {
                "id": str(step.id) if hasattr(step, 'id') else None,
                "workflow_run_id": str(step.workflow_run_id) if hasattr(step, 'workflow_run_id') and step.workflow_run_id else None,
                "step_id": step.step_id if hasattr(step, 'step_id') else None,
                "step_name": step.step_name if hasattr(step, 'step_name') else None,
                "step_type": step.step_type if hasattr(step, 'step_type') else None,
                "status": step.status if hasattr(step, 'status') else None,
                "context": step.context if hasattr(step, 'context') else {},
                "result": step.result if hasattr(step, 'result') else {},
                "started_at": WorkflowMapper._format_datetime(step.started_at if hasattr(step, 'started_at') else None),
                "completed_at": WorkflowMapper._format_datetime(step.completed_at if hasattr(step, 'completed_at') else None),
                "assigned_to": str(step.assigned_to) if hasattr(step, 'assigned_to') and step.assigned_to else None,
                "completed_by": str(step.completed_by) if hasattr(step, 'completed_by') and step.completed_by else None,
                "error_message": step.error_message if hasattr(step, 'error_message') else None,
                "retry_count": step.retry_count if hasattr(step, 'retry_count') else 0
            }
    
    @staticmethod
    def to_run_detail_dict(run_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform workflow run with steps to detailed response.
        
        Args:
            run_data: Dictionary with run and steps data
            
        Returns:
            Dictionary formatted for detailed response
        """
        run_dict = WorkflowMapper.to_run_dict(run_data.get("workflow_run", run_data))
        
        # Add steps if available
        if "steps" in run_data:
            run_dict["steps"] = [WorkflowMapper.to_step_dict(step) for step in run_data["steps"]]
        
        # Add definition if available
        if "definition" in run_data:
            run_dict["definition"] = WorkflowMapper.to_definition_dict(run_data["definition"])
        
        # Add entity details if available
        if "entity" in run_data:
            run_dict["entity"] = run_data["entity"]
        
        return run_dict
    
    @staticmethod
    def to_list_response_dict(runs: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of workflow runs to list response dictionary.
        
        Args:
            runs: List of workflow run entities or dicts
            total: Total count for pagination
            
        Returns:
            Dictionary with runs list and metadata
        """
        return {
            "items": [WorkflowMapper.to_run_dict(run) for run in runs],
            "total": total,
            "count": len(runs)
        }
    
    @staticmethod
    def to_start_response_dict(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform workflow start result to response dictionary.
        
        Args:
            result: Dictionary with workflow start result
            
        Returns:
            Dictionary formatted for start response
        """
        return {
            "success": result.get("success", False),
            "workflow_run_id": str(result.get("workflow_run_id")) if result.get("workflow_run_id") else None,
            "run_number": result.get("run_number"),
            "status": result.get("status"),
            "message": result.get("message"),
            "next_step": result.get("next_step"),
            "metadata": result.get("metadata", {})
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