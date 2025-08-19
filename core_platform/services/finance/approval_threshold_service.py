"""
ApprovalThreshold Service

Business logic for managing approval thresholds and building dynamic approval workflows.
"""

from typing import List, Dict, Any, Optional
from decimal import Decimal
from uuid import UUID
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.capex import ApprovalThreshold
from core_platform.repositories.finance.approval_threshold_repository import ApprovalThresholdRepository

logger = logging.getLogger(__name__)

class ApprovalThresholdService:
    """
    Service for managing approval thresholds and generating dynamic approval workflows.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.threshold_repo = ApprovalThresholdRepository(session)
    
    async def get_approval_workflow_for_proposal(
        self,
        workspace_id: UUID,
        amount: Decimal,
        is_budgeted: bool = False
    ) -> Dict[str, Any]:
        """
        Generate dynamic approval workflow based on proposal amount and workspace thresholds.
        
        Args:
            workspace_id: Workspace UUID
            amount: Proposal amount in base currency
            is_budgeted: Whether proposal is budgeted in AOP
            
        Returns:
            Dictionary with workflow step groups for approvals
        """
        logger.info(f"Building approval workflow for workspace {workspace_id}, amount {amount}, budgeted={is_budgeted}")
        
        # Check for auto-approval first
        auto_approval = await self.threshold_repo.check_auto_approval(
            workspace_id, amount, is_budgeted
        )
        
        if auto_approval:
            logger.info(f"Auto-approval found: {auto_approval.approval_title}")
            return self._build_auto_approval_workflow(auto_approval, amount)
        
        # Get all applicable thresholds for this amount
        thresholds = await self.threshold_repo.get_thresholds_for_amount_range(
            workspace_id, amount
        )
        
        if not thresholds:
            logger.warning(f"No approval thresholds found for workspace {workspace_id}")
            return self._build_default_approval_workflow()
        
        logger.info(f"Found {len(thresholds)} applicable thresholds")
        
        # Build sequential approval workflow
        return self._build_threshold_approval_workflow(thresholds, amount, is_budgeted)
    
    def _build_auto_approval_workflow(
        self, 
        threshold: ApprovalThreshold, 
        amount: Decimal
    ) -> Dict[str, Any]:
        """Build workflow for auto-approved proposals."""
        return {
            "step_groups": [
                {
                    "id": "auto_approval",
                    "name": "Auto Approval",
                    "execution_type": "sequential",
                    "steps": [
                        {
                            "id": "auto_approve_step",
                            "name": f"Auto-Approved ({threshold.approval_title})",
                            "type": "validation",
                            "agent_type": "system",
                            "inputs": {
                                "auto_approve": True,
                                "reason": f"Amount ${amount:,.2f} below auto-approval threshold",
                                "threshold": threshold.to_workflow_step()
                            }
                        }
                    ]
                }
            ]
        }
    
    def _build_threshold_approval_workflow(
        self,
        thresholds: List[ApprovalThreshold],
        amount: Decimal,
        is_budgeted: bool
    ) -> Dict[str, Any]:
        """Build sequential approval workflow from thresholds."""
        
        approval_steps = []
        
        for threshold in thresholds:
            # Check if this threshold should be skipped
            if threshold.should_auto_approve(amount, is_budgeted):
                logger.info(f"Skipping threshold {threshold.approval_title} - auto-approval conditions met")
                continue
            
            # Check if amount falls within this threshold's range
            if not threshold.applies_to_amount(amount):
                logger.info(f"Skipping threshold {threshold.approval_title} - amount outside range")
                continue
            
            step = self._threshold_to_approval_step(threshold, amount)
            approval_steps.append(step)
        
        if not approval_steps:
            # No specific approvals needed, create a simple validation step
            approval_steps.append({
                "id": "final_validation",
                "name": "Final Validation",
                "type": "validation",
                "agent_type": "system",
                "inputs": {
                    "validation_type": "automatic",
                    "reason": "No additional approvals required"
                }
            })
        
        return {
            "step_groups": [
                {
                    "id": "approval_workflow",
                    "name": "Approval Workflow",
                    "execution_type": "sequential",
                    "stop_on_failure": True,
                    "steps": approval_steps
                }
            ]
        }
    
    def _threshold_to_approval_step(
        self, 
        threshold: ApprovalThreshold, 
        amount: Decimal
    ) -> Dict[str, Any]:
        """Convert ApprovalThreshold to workflow step configuration."""
        
        step_id = f"approval_{threshold.approval_role}_{threshold.approval_level}"
        
        return {
            "id": step_id,
            "name": threshold.approval_title,
            "type": "approval",
            "agent_type": "human",
            "inputs": {
                "approval_level": threshold.approval_role,
                "approval_title": threshold.approval_title,
                "required_role": threshold.approval_role,
                "timeout_hours": threshold.sla_hours,
                "can_delegate": threshold.can_delegate,
                "amount": float(amount),
                "min_amount": float(threshold.min_amount),
                "max_amount": float(threshold.max_amount) if threshold.max_amount else None,
                "notification_template": threshold.notification_template,
                "threshold_config": threshold.to_workflow_step()
            },
            "metadata": {
                "threshold_id": str(threshold.id),
                "approval_level": threshold.approval_level,
                "role": threshold.approval_role,
                "sla_hours": threshold.sla_hours
            }
        }
    
    def _build_default_approval_workflow(self) -> Dict[str, Any]:
        """Build fallback approval workflow when no thresholds are configured."""
        logger.warning("Building default approval workflow - no thresholds configured")
        
        return {
            "step_groups": [
                {
                    "id": "default_approval",
                    "name": "Default Approval",
                    "execution_type": "sequential",
                    "steps": [
                        {
                            "id": "manager_approval",
                            "name": "Manager Approval",
                            "type": "approval",
                            "agent_type": "human",
                            "inputs": {
                                "approval_level": "manager",
                                "timeout_hours": 48,
                                "can_delegate": True
                            }
                        }
                    ]
                }
            ]
        }
    
    async def get_thresholds_for_workspace(self, workspace_id: UUID) -> List[ApprovalThreshold]:
        """Get all active approval thresholds for a workspace."""
        return await self.threshold_repo.get_thresholds_for_workspace(workspace_id)
    
    async def create_default_thresholds(self, workspace_id: UUID) -> List[ApprovalThreshold]:
        """Create default approval thresholds for a workspace."""
        logger.info(f"Creating default approval thresholds for workspace {workspace_id}")
        return await self.threshold_repo.create_default_thresholds(workspace_id)
    
    async def update_threshold(
        self,
        threshold_id: UUID,
        **update_data
    ) -> Optional[ApprovalThreshold]:
        """Update an approval threshold."""
        threshold = await self.threshold_repo.get_by_id(threshold_id)
        if not threshold:
            return None
        
        for key, value in update_data.items():
            if hasattr(threshold, key):
                setattr(threshold, key, value)
        
        await self.session.flush()
        return threshold
    
    async def simulate_approval_workflow(
        self,
        workspace_id: UUID,
        amount: Decimal,
        is_budgeted: bool = False
    ) -> Dict[str, Any]:
        """
        Simulate what approval workflow would be generated for given parameters.
        
        Useful for testing and preview purposes.
        """
        workflow = await self.get_approval_workflow_for_proposal(
            workspace_id, amount, is_budgeted
        )
        
        # Add simulation metadata
        thresholds = await self.get_thresholds_for_workspace(workspace_id)
        
        return {
            "simulated_workflow": workflow,
            "parameters": {
                "workspace_id": str(workspace_id),
                "amount": float(amount),
                "is_budgeted": is_budgeted
            },
            "available_thresholds": [
                {
                    "id": str(t.id),
                    "role": t.approval_role,
                    "level": t.approval_level,
                    "min_amount": float(t.min_amount),
                    "max_amount": float(t.max_amount) if t.max_amount else None,
                    "applies": t.applies_to_amount(amount),
                    "auto_approve": t.should_auto_approve(amount, is_budgeted)
                }
                for t in thresholds
            ]
        }