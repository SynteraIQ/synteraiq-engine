# assistants/finance/capex/services/workflow_builder.py
"""
Dynamic workflow builder for CapEx proposals.
"""

from typing import Dict, Any, List, Optional
from decimal import Decimal
from uuid import UUID

from flow.core.models import (
    WorkflowDefinition, StepGroup, Step,
    ExecutionType, StepType
)
from core_platform.entities.finance.capex.capex_proposal import CapExProposal as CapexProposal


class CapexWorkflowBuilder:
    """
    Builds dynamic workflow definitions based on CapEx proposals and account settings.
    """
    
    # Default thresholds
    DEFAULT_AUTO_THRESHOLD = Decimal("10000")
    DEFAULT_ENTERPRISE_THRESHOLD = Decimal("100000")
    DEFAULT_BOARD_THRESHOLD = Decimal("1000000")
    
    @classmethod
    def build_from_proposal(
        cls,
        proposal: CapexProposal,
        account_settings: Optional[Dict[str, Any]] = None
    ) -> WorkflowDefinition:
        """
        Build a dynamic workflow definition from a CapEx proposal.
        
        Args:
            proposal: The CapEx proposal
            account_settings: Account-specific settings (thresholds, approvers, etc.)
        
        Returns:
            WorkflowDefinition instance
        """
        settings = account_settings or {}
        
        # Extract thresholds
        auto_threshold = Decimal(str(settings.get('auto_threshold', cls.DEFAULT_AUTO_THRESHOLD)))
        enterprise_threshold = Decimal(str(settings.get('enterprise_threshold', cls.DEFAULT_ENTERPRISE_THRESHOLD)))
        board_threshold = Decimal(str(settings.get('board_threshold', cls.DEFAULT_BOARD_THRESHOLD)))
        
        # Build steps
        steps = cls._build_steps(
            proposal=proposal,
            auto_threshold=auto_threshold,
            enterprise_threshold=enterprise_threshold,
            board_threshold=board_threshold,
            settings=settings
        )
        
        # Create step group
        approval_group = StepGroup(
            id="initial_approvals",
            name="Initial Approvals",
            description="Finance and executive approvals based on amount",
            execution_type=ExecutionType.SEQUENTIAL,
            steps=steps,
            stop_on_failure=True
        )
        
        # Create workflow definition
        workflow = WorkflowDefinition(
            name=f"CapEx Approval - {proposal.title}",
            description=f"Approval workflow for {proposal.amount} {proposal.currency} CapEx request",
            version="1.0.0",
            step_groups=[approval_group],
            metadata={
                "proposal_id": str(proposal.id),
                "amount": float(proposal.amount),
                "currency": proposal.currency,
                "department": proposal.department,
                "auto_threshold": float(auto_threshold),
                "enterprise_threshold": float(enterprise_threshold)
            },
            tags=["capex", "approval", proposal.department.lower()]
        )
        
        return workflow
    
    @classmethod
    def _build_steps(
        cls,
        proposal: CapexProposal,
        auto_threshold: Decimal,
        enterprise_threshold: Decimal,
        board_threshold: Decimal,
        settings: Dict[str, Any]
    ) -> List[Step]:
        """Build the approval steps based on amount and settings."""
        steps = []
        
        # 1. Finance approval (always required)
        finance_approvers = cls._get_finance_approvers(proposal.department, settings)
        
        finance_step = Step(
            id="finance_approval",
            name="Finance Team Approval",
            type=StepType.APPROVAL,
            agent_type="approval",  # Maps to ApprovalAgent
            inputs={
                "approvers": finance_approvers,
                "min_approvals": 1,
                "auto_approve": proposal.amount <= auto_threshold,
                "timeout_hours": 48,
                "level": "L1",
                "department": "Finance",
                "threshold": float(auto_threshold)
            },
            timeout_seconds=48 * 3600,  # 48 hours
            metadata={
                "auto_threshold": float(auto_threshold),
                "actual_amount": float(proposal.amount)
            }
        )
        steps.append(finance_step)
        
        # 2. CFO approval (if above enterprise threshold)
        if proposal.amount > enterprise_threshold:
            cfo_email = settings.get('cfo_email', 'cfo@example.com')
            
            cfo_step = Step(
                id="cfo_approval",
                name="CFO Approval",
                type=StepType.APPROVAL,
                agent_type="approval",
                inputs={
                    "approvers": [cfo_email],
                    "min_approvals": 1,
                    "auto_approve": False,  # Never auto-approve CFO level
                    "timeout_hours": 72,
                    "level": "C-Suite",
                    "role": "CFO"
                },
                timeout_seconds=72 * 3600,  # 72 hours
                metadata={
                    "threshold_triggered": float(enterprise_threshold),
                    "actual_amount": float(proposal.amount)
                }
            )
            steps.append(cfo_step)
        
        # 3. Board approval (if above board threshold)
        if proposal.amount > board_threshold:
            board_members = settings.get('board_members', ['board@example.com'])
            
            board_step = Step(
                id="board_approval",
                name="Board Approval",
                type=StepType.APPROVAL,
                agent_type="approval",
                inputs={
                    "approvers": board_members,
                    "min_approvals": len(board_members) // 2 + 1,  # Majority
                    "auto_approve": False,
                    "timeout_hours": 168,  # 7 days
                    "level": "Board",
                    "requires_quorum": True
                },
                timeout_seconds=168 * 3600,
                metadata={
                    "threshold_triggered": float(board_threshold),
                    "actual_amount": float(proposal.amount)
                }
            )
            steps.append(board_step)
        
        return steps
    
    @classmethod
    def _get_finance_approvers(
        cls,
        department: str,
        settings: Dict[str, Any]
    ) -> List[str]:
        """Get finance approvers based on department."""
        # Department-specific approvers
        dept_approvers = settings.get('department_approvers', {})
        if department in dept_approvers:
            return dept_approvers[department]
        
        # Default finance approvers
        return settings.get('default_finance_approvers', [
            'finance.manager@example.com',
            'finance.director@example.com'
        ])
    
    def to_dict(self, workflow: WorkflowDefinition) -> Dict[str, Any]:
        """
        Convert WorkflowDefinition to dictionary for storage.
        
        Args:
            workflow: WorkflowDefinition instance
        
        Returns:
            Dictionary representation
        """
        return {
            "name": workflow.name,
            "description": workflow.description,
            "version": workflow.version,
            "step_groups": [
                {
                    "id": group.id,
                    "name": group.name,
                    "description": group.description,
                    "execution_type": group.execution_type.value,
                    "steps": [
                        {
                            "id": step.id,
                            "name": step.name,
                            "type": step.type.value,
                            "agent_type": step.agent_type,
                            "inputs": step.inputs,
                            "timeout_seconds": step.timeout_seconds,
                            "retries": step.retries,
                            "metadata": step.metadata
                        }
                        for step in group.steps
                    ],
                    "stop_on_failure": group.stop_on_failure,
                    "metadata": group.metadata
                }
                for group in workflow.step_groups
            ],
            "metadata": workflow.metadata,
            "tags": workflow.tags
        }