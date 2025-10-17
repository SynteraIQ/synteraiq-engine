"""
Approval Agent for Workflow Orchestration

Handles approval steps in workflows, integrating with the approval system.
"""

from typing import Dict, Any
from datetime import datetime, timedelta
from uuid import UUID
from .base import BaseStepAgent, StepConfig, ExecutionContext, StepResult, StepStatus
from .registry import AgentRegistry


@AgentRegistry.register("approval")
@AgentRegistry.register("approval_agent")  # Alias for React Flow compatibility
@AgentRegistry.register("approval_user")  # Another common alias
class ApprovalAgent(BaseStepAgent):
    """
    Agent for handling approval workflow steps.
    
    This agent creates approval requests in the database and returns pending status.
    The workflow waits until an approval decision is made via the API.
    """
    
    def __init__(self):
        super().__init__("approval")
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute approval step.
        
        Creates an approval request in the database and returns pending status.
        The workflow will be resumed when approval is granted via signal.
        
        Config inputs:
            - title: Title of approval request (required)
            - description: Detailed description (optional)
            - assigned_to: List of user IDs or role slugs (required)
            - priority: Priority level (low, normal, high, critical)
            - timeout_hours: Hours until timeout (optional)
        """
        try:
            # Extract approval configuration
            title = config.inputs.get("title", "Approval Required")
            description = config.inputs.get("description")
            assigned_to = config.inputs.get("assigned_to", [])
            priority = config.inputs.get("priority", "normal")
            timeout_hours = config.inputs.get("timeout_hours")
            
            # Validate assigned_to
            if not assigned_to:
                return StepResult.error(
                    config.id,
                    "Approval step requires 'assigned_to' (list of user IDs or roles)"
                )
            
            # Calculate timeout
            timeout_at = None
            if timeout_hours:
                timeout_at = datetime.utcnow() + timedelta(hours=timeout_hours)
            
            # Get entity info and workspace info from context
            entity_type = context.inputs.get("entity_type")
            entity_id_str = context.inputs.get("entity_id")
            entity_id = UUID(entity_id_str) if entity_id_str else None
            workspace_id = context.inputs.get("workspace_id", context.account_id)  # Fallback to account_id
            
            self.logger.info(
                f"Creating approval request for step {config.id}",
                extra={
                    "workflow_run_id": context.workflow_run_id,
                    "assigned_to": assigned_to,
                    "priority": priority
                }
            )
            
            # Create approval request data (to be created by Temporal activity)
            # The activity will have access to the database session
            approval_request_data = {
                "workflow_run_id": context.workflow_run_id,
                "step_id": config.id,
                "title": title,
                "description": description,
                "assigned_to": assigned_to,
                "priority": priority,
                "timeout_at": timeout_at.isoformat() if timeout_at else None,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id else None,
                "account_id": context.account_id,
                "workspace_id": workspace_id,
                "metadata": {
                    "step_name": config.name,
                    "step_type": config.type,
                    "workflow_context": {
                        "inputs": context.inputs
                    }
                }
            }
            
            # Return pending status - workflow will wait for approval signal
            return StepResult(
                step_id=config.id,
                status=StepStatus.PENDING,
                outputs={
                    "approval_request_data": approval_request_data,
                    "status": "pending_approval",
                    "message": f"Waiting for approval from: {', '.join(assigned_to)}"
                },
                metadata={
                    "requires_approval": True,
                    "assigned_to": assigned_to,
                    "priority": priority,
                    "timeout_at": timeout_at.isoformat() if timeout_at else None
                }
            )
            
        except Exception as e:
            self.logger.error(f"Failed to create approval request: {e}", exc_info=True)
            return StepResult.error(config.id, f"Approval setup failed: {str(e)}")
    
    async def validate_inputs(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> str | None:
        """Validate approval configuration"""
        
        approval_config = config.inputs.get("approval")
        if not approval_config:
            return "Missing approval configuration"
        
        if not approval_config.get("title"):
            return "Approval title is required"
        
        return None