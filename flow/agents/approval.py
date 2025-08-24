"""
Approval Agent for Workflow Orchestration

Handles approval steps in workflows, integrating with the approval system.
"""

from typing import Dict, Any
from .base import BaseStepAgent, StepConfig, ExecutionContext, StepResult, StepStatus


class ApprovalAgent(BaseStepAgent):
    """
    Agent for handling approval workflow steps.
    
    This agent creates approval requests and manages the approval lifecycle.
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
        
        Creates an approval request and returns pending status.
        The workflow will be resumed when approval is granted.
        """
        try:
            # Extract approval configuration
            approval_config = config.inputs.get("approval", {})
            
            # Create approval request data
            approval_data = {
                "title": approval_config.get("title", "Approval Required"),
                "description": approval_config.get("description", "Please review and approve this request"),
                "approver_roles": approval_config.get("approver_roles", ["admin"]),
                "required_approvals": approval_config.get("required_approvals", 1),
                "workflow_run_id": context.workflow_run_id,
                "step_id": config.id,
                "entity_data": context.outputs
            }
            
            self.logger.info(f"Creating approval request for step {config.id}")
            
            # Return pending status - the approval system will handle the rest
            return StepResult(
                step_id=config.id,
                status=StepStatus.PENDING,
                outputs={
                    "approval_request": approval_data,
                    "status": "waiting_for_approval"
                },
                metadata={
                    "requires_approval": True,
                    "approval_type": approval_config.get("type", "standard")
                }
            )
            
        except Exception as e:
            self.logger.error(f"Failed to create approval request: {e}")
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