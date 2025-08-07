"""
Approval agent for handling approval steps in workflows.
"""
from typing import Dict, Any, Optional
import asyncio
from datetime import datetime, timezone

from flow.agents.base import BaseStepAgent, StepConfig, StepResult, ExecutionContext, StepStatus
from flow.core.registry import register_agent


@register_agent("approval")
class ApprovalAgent(BaseStepAgent):
    """
    Agent that handles approval steps.
    
    Can auto-approve based on thresholds or wait for external approval.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute approval logic.
        
        Args:
            config: Step configuration with approval rules
            context: Execution context
            
        Returns:
            StepResult with approval decision
        """
        # Get approval configuration
        threshold = config.inputs.get("threshold")
        auto_approve = config.inputs.get("auto_approve", False)
        approver = config.inputs.get("approver", "system")
        timeout_hours = config.inputs.get("timeout_hours", 24)
        
        # Get amount from context
        amount = context.get("amount") or context.get("budget_requested", 0)
        currency = context.get("currency", "INR")
        
        self.logger.info(
            f"Processing approval for amount: {currency} {amount:,.2f}",
            extra={
                "step_id": config.id,
                "approver": approver,
                "threshold": threshold
            }
        )
        
        # Check if auto-approval is enabled and within threshold
        if auto_approve and threshold:
            if amount <= threshold:
                self.logger.info(f"Auto-approving: amount {amount} within threshold {threshold}")
                return StepResult.success(
                    config.id,
                    {
                        "approved": True,
                        "approver": "auto",
                        "reason": f"Auto-approved: within threshold of {threshold}",
                        "approved_at": datetime.now(timezone.utc).isoformat(),
                        "amount": amount,
                        "currency": currency
                    }
                )
        
        # For demo/testing, simulate approval after short delay
        if config.inputs.get("demo_mode", True):
            await asyncio.sleep(0.1)  # Simulate processing
            
            # Demo logic: approve if amount is reasonable
            approved = amount < 10000000  # Approve up to 10M
            
            return StepResult.success(
                config.id,
                {
                    "approved": approved,
                    "approver": approver,
                    "reason": "Demo approval" if approved else "Amount too high for demo",
                    "approved_at": datetime.now(timezone.utc).isoformat(),
                    "amount": amount,
                    "currency": currency
                }
            )
        
        # In production, this would integrate with external approval system
        # For now, return pending status
        return StepResult.success(
            config.id,
            {
                "approved": False,
                "status": "pending_approval",
                "approver": approver,
                "timeout_hours": timeout_hours,
                "amount": amount,
                "currency": currency,
                "message": "Awaiting external approval"
            }
        )
    
    async def validate_inputs(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> Optional[str]:
        """
        Validate approval inputs.
        
        Args:
            config: Step configuration
            context: Execution context
            
        Returns:
            Error message if validation fails
        """
        # Check for amount in context
        amount = context.get("amount") or context.get("budget_requested")
        if amount is None:
            return "No amount found in context for approval"
        
        # Validate approver if required
        if not config.inputs.get("auto_approve", False):
            approver = config.inputs.get("approver")
            if not approver:
                return "No approver specified for manual approval"
        
        return None