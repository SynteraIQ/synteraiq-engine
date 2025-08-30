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
                "error_message": run.error_message if hasattr(run, 'error_message') else None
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
    def to_execution_response_dict(run: Any, steps: List[Any] = None, current_user_id: UUID = None) -> Dict[str, Any]:
        """
        Transform workflow run to execution response with calculated fields.
        
        Args:
            run: WorkflowRun entity
            steps: Optional list of StepRun entities
            current_user_id: Current user ID for permission checks
            
        Returns:
            Dictionary formatted for execution response
        """
        # Calculate elapsed time
        elapsed_hours = None
        if hasattr(run, 'started_at') and run.started_at:
            from datetime import datetime, timezone
            now_utc = datetime.now(timezone.utc)
            started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=timezone.utc)
            elapsed = now_utc - started
            elapsed_hours = round(elapsed.total_seconds() / 3600, 2)
        
        # Get current step info if available
        current_step_name = None
        current_step = 0
        total_steps = 0
        
        if steps:
            total_steps = len(steps)
            # Find the first pending/running step as current
            for idx, step in enumerate(steps):
                if hasattr(step, 'status') and step.status in ["pending", "in_progress", "running"]:
                    current_step = idx + 1
                    current_step_name = step.step_name if hasattr(step, 'step_name') else None
                    break
            # If no pending/running, we're at the end
            if current_step == 0 and total_steps > 0:
                current_step = total_steps
        
        base_dict = WorkflowMapper.to_run_dict(run)
        base_dict.update({
            "current_step": current_step,
            "total_steps": total_steps,
            "current_step_name": current_step_name,
            "elapsed_hours": elapsed_hours,
            "output_data": run.output_data if hasattr(run, 'output_data') else None
        })
        
        return base_dict
    
    @staticmethod
    def to_step_response_dict(step: Any, current_user_id: UUID = None) -> Dict[str, Any]:
        """
        Transform step run to response with user-specific metadata.
        
        Args:
            step: StepRun entity
            current_user_id: Current user ID for permission checks
            
        Returns:
            Dictionary formatted for step response
        """
        # Check if step is active
        is_active = hasattr(step, 'status') and step.status in ["pending", "in_progress"]
        
        # Check if current user can approve (get from context)
        assigned_to = []
        approvals_received = []
        if hasattr(step, 'context') and step.context:
            assigned_to = step.context.get('assigned_to', [])
            approvals_received = step.context.get('approvals_received', [])
        
        can_approve = (
            is_active and 
            current_user_id and
            str(current_user_id) in assigned_to and
            str(current_user_id) not in approvals_received
        )
        
        base_dict = WorkflowMapper.to_step_dict(step)
        
        # Merge additional data into context instead of separate metadata
        if 'context' not in base_dict:
            base_dict['context'] = {}
        
        # Add step-specific data to context
        base_dict['context'].update({
            "assigned_to": assigned_to,
            "approvals_received": approvals_received,
            "is_active": is_active,
            "can_approve": can_approve
        })
        
        # Add timestamps at root level
        base_dict.update({
            "input_data": step.context.get('input_data', {}) if hasattr(step, 'context') and step.context else {},
            "output_data": step.result or {} if hasattr(step, 'result') else {},
            "created_at": WorkflowMapper._format_datetime(step.created_at if hasattr(step, 'created_at') else None),
            "updated_at": WorkflowMapper._format_datetime(step.updated_at if hasattr(step, 'updated_at') else None)
        })
        
        return base_dict
    
    @staticmethod
    def to_execution_detail_dict(run_data: Dict[str, Any], current_user_id: UUID = None) -> Dict[str, Any]:
        """
        Transform workflow run to detailed execution response.
        
        Args:
            run_data: Dictionary with run and steps data
            current_user_id: Current user ID for permission checks
            
        Returns:
            Dictionary formatted for detailed execution response
        """
        run = run_data.get("workflow_run", run_data)
        steps = run_data.get("steps", [])
        
        # Get execution response with calculated fields
        run_dict = WorkflowMapper.to_execution_response_dict(run, steps, current_user_id)
        
        # Add detailed steps
        if steps:
            run_dict["steps"] = [
                WorkflowMapper.to_step_response_dict(step, current_user_id) 
                for step in steps
            ]
            # Sort steps by creation time
            run_dict["steps"].sort(key=lambda x: x.get("created_at") or "")
        else:
            run_dict["steps"] = []
        
        # Add additional detail fields
        run_dict.update({
            "input_data": run.input_data if hasattr(run, 'input_data') else {},
            "entity_data": run.context.get("entity_data", {}) if hasattr(run, 'context') and run.context else {}
        })
        
        return run_dict
    
    @staticmethod
    def to_start_execution_response_dict(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform workflow execution start result to response dictionary.
        
        Args:
            result: Dictionary with execution start result
            
        Returns:
            Dictionary formatted for start execution response
        """
        return {
            "workflow_run_id": str(result.get("workflow_run_id")) if result.get("workflow_run_id") else None,
            "status": result.get("status"),
            "temporal_workflow_id": result.get("temporal_workflow_id"),
            "message": result.get("message", "Workflow run started successfully")
        }
    
    @staticmethod
    def to_execution_list_response_dict(
        runs: List[Any], 
        total: int, 
        page: int = 1, 
        page_size: int = 10
    ) -> Dict[str, Any]:
        """
        Transform list of workflow runs to execution list response.
        
        Args:
            runs: List of workflow run entities
            total: Total count for pagination
            page: Current page number
            page_size: Items per page
            
        Returns:
            Dictionary with runs list and pagination metadata
        """
        items = [WorkflowMapper.to_execution_response_dict(run) for run in runs]
        has_more = (page * page_size) < total
        
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": has_more
        }
    
    @staticmethod
    def to_definition_response_dict(definition: Any, current_user: Any = None) -> Dict[str, Any]:
        """
        Transform workflow definition to response with user-specific fields.
        
        Args:
            definition: WorkflowDefinition entity
            current_user: Current user for permission checks
            
        Returns:
            Dictionary formatted for definition response
        """
        # Calculate user-specific permissions
        is_editable = False
        can_publish = False
        
        if current_user and hasattr(definition, 'status'):
            from api_gateway.contracts.v1.workflow.definition import WorkflowDefinitionStatus
            
            is_editable = (
                definition.status == WorkflowDefinitionStatus.DRAFT and
                (str(definition.created_by) == str(current_user.id) if hasattr(definition, 'created_by') else False or 
                 getattr(current_user, 'role', None) in ["Admin", "SPG"])
            )
            
            can_publish = (
                definition.status == WorkflowDefinitionStatus.DRAFT and
                getattr(current_user, 'role', None) in ["Admin", "SPG"]
            )
        
        base_dict = WorkflowMapper.to_definition_dict(definition)
        base_dict.update({
            "slug": definition.slug if hasattr(definition, 'slug') else None,
            "schema_json": definition.schema_json if hasattr(definition, 'schema_json') else {},
            "category": definition.category if hasattr(definition, 'category') else None,
            "requires_dop": definition.requires_dop if hasattr(definition, 'requires_dop') else False,
            "sla_days": definition.sla_days if hasattr(definition, 'sla_days') else None,
            "tat_hours": definition.tat_hours if hasattr(definition, 'tat_hours') else None,
            "approval_matrix": definition.approval_matrix if hasattr(definition, 'approval_matrix') else {},
            "metadata": definition.meta_data if hasattr(definition, 'meta_data') else {},
            "published_at": WorkflowMapper._format_datetime(definition.published_at if hasattr(definition, 'published_at') else None),
            "published_by": str(definition.published_by) if hasattr(definition, 'published_by') and definition.published_by else None,
            "is_editable": is_editable,
            "can_publish": can_publish,
            "validation_status": None
        })
        
        return base_dict
    
    @staticmethod
    def to_definition_detail_dict(definition_data: Dict[str, Any], current_user: Any = None) -> Dict[str, Any]:
        """
        Transform workflow definition to detailed response.
        
        Args:
            definition_data: Dictionary with definition and optional stats
            current_user: Current user for permission checks
            
        Returns:
            Dictionary formatted for detailed definition response
        """
        definition = definition_data.get("definition", definition_data)
        
        # Get base response
        base_dict = WorkflowMapper.to_definition_response_dict(definition, current_user)
        
        # Add detailed fields if available
        if "validation_result" in definition_data:
            validation = definition_data["validation_result"]
            base_dict["validation_result"] = {
                "is_valid": validation.get("is_valid", True),
                "errors": validation.get("errors", []),
                "warnings": validation.get("warnings", [])
            }
        
        if "run_count" in definition_data:
            base_dict["run_count"] = definition_data["run_count"]
        
        if "last_run_at" in definition_data:
            base_dict["last_run_at"] = WorkflowMapper._format_datetime(definition_data["last_run_at"])
        
        return base_dict
    
    @staticmethod
    def to_definition_list_response_dict(
        definitions: List[Any], 
        total: int, 
        page: int = 1, 
        page_size: int = 20,
        current_user: Any = None
    ) -> Dict[str, Any]:
        """
        Transform list of workflow definitions to list response.
        
        Args:
            definitions: List of workflow definition entities
            total: Total count for pagination
            page: Current page number
            page_size: Items per page
            current_user: Current user for permission checks
            
        Returns:
            Dictionary with definitions list and pagination metadata
        """
        items = [WorkflowMapper.to_definition_response_dict(definition, current_user) for definition in definitions]
        has_more = (page * page_size) < total
        
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": has_more
        }
    
    @staticmethod
    def to_validation_result_dict(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform validation result to response dictionary.
        
        Args:
            result: Dictionary with validation result
            
        Returns:
            Dictionary formatted for validation response
        """
        return {
            "is_valid": result.get("is_valid", False),
            "errors": result.get("errors", []),
            "warnings": result.get("warnings", [])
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