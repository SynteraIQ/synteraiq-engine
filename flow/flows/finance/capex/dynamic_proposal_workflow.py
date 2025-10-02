"""
Dynamic CapEx Proposal Workflow Builder

Builds approval workflows dynamically based on database-configured approval thresholds
instead of hardcoded rules.
"""

from typing import Dict, Any
from decimal import Decimal
from uuid import UUID

from flow.core.models import (
    WorkflowDefinition,
    StepGroup,
    Step,
    ExecutionType
)
from core_platform.services.finance.approval_threshold_service import ApprovalThresholdService


async def build_dynamic_capex_workflow(
    threshold_service: ApprovalThresholdService,
    workspace_id: UUID,
    amount: Decimal,
    is_budgeted: bool = False,
    proposal_context: Dict[str, Any] = None
) -> WorkflowDefinition:
    """
    Build a dynamic CapEx approval workflow based on database-configured thresholds.
    
    Args:
        threshold_service: Service for querying approval thresholds
        workspace_id: Workspace (department) UUID
        amount: Proposal amount in base currency
        is_budgeted: Whether proposal is budgeted in AOP
        proposal_context: Additional proposal context
        
    Returns:
        WorkflowDefinition with dynamic approval steps
    """
    proposal_context = proposal_context or {}
    
    # Get dynamic approval workflow from service
    approval_config = await threshold_service.get_approval_workflow_for_proposal(
        workspace_id, amount, is_budgeted
    )
    
    # Build workflow step groups
    step_groups = []
    
    # 1. Initial Processing (always included)
    step_groups.append(_build_initial_processing_group())
    
    # 2. Dynamic Approval Groups (from database thresholds)
    approval_groups = _convert_approval_config_to_groups(approval_config)
    step_groups.extend(approval_groups)
    
    # 3. Final Processing (always included)
    step_groups.append(_build_final_processing_group())
    
    # Create workflow definition
    workflow_def = WorkflowDefinition(
        name="dynamic_capex_approval",
        description=f"Dynamic CapEx approval workflow for ${amount:,.2f}",
        version="1.0.0",
        step_groups=step_groups,
        metadata={
            "category": "finance",
            "subcategory": "capex",
            "amount": float(amount),
            "is_budgeted": is_budgeted,
            "workspace_id": str(workspace_id),
            "generated_from": "approval_thresholds",
            "compliance": ["SOX", "ISO-27001"]
        }
    )
    
    return workflow_def


def _build_initial_processing_group() -> StepGroup:
    """Build initial validation and processing steps."""
    return StepGroup(
        id="initial_processing",
        name="Initial Processing",
        execution_type=ExecutionType.PARALLEL,
        steps=[
            Step(
                id="validate_proposal",
                name="Validate Proposal",
                type="validation",
                agent_type="system",
                inputs={
                    "required_fields": [
                        "project_name",
                        "amount",
                        "currency",
                        "justification"
                    ],
                    "validation_rules": [
                        {
                            "field": "amount",
                            "type": "range",
                            "min": 0,
                            "max": 100000000
                        },
                        {
                            "field": "project_name",
                            "type": "min_length",
                            "value": 3
                        }
                    ]
                }
            ),
            Step(
                id="extract_details",
                name="Extract Key Details",
                type="ai_task",
                agent_type="system",
                inputs={
                    "source_field": "justification",
                    "extract_fields": [
                        "objectives",
                        "risks",
                        "timeline",
                        "budget_justification"
                    ],
                    "processing_type": "lightweight"
                }
            )
        ]
    )


def _convert_approval_config_to_groups(approval_config: Dict[str, Any]) -> list[StepGroup]:
    """Convert approval configuration from service to StepGroup objects."""
    step_groups = []
    
    for group_config in approval_config.get("step_groups", []):
        steps = []
        
        for step_config in group_config.get("steps", []):
            step = Step(
                id=step_config["id"],
                name=step_config["name"],
                type=step_config["type"],
                agent_type=step_config["agent_type"],
                inputs=step_config.get("inputs", {}),
                metadata=step_config.get("metadata", {})
            )
            steps.append(step)
        
        step_group = StepGroup(
            id=group_config["id"],
            name=group_config["name"],
            execution_type=ExecutionType.SEQUENTIAL,  # Approvals are always sequential
            stop_on_failure=group_config.get("stop_on_failure", True),
            steps=steps
        )
        step_groups.append(step_group)
    
    return step_groups


def _build_final_processing_group() -> StepGroup:
    """Build final processing steps after approvals."""
    return StepGroup(
        id="final_processing",
        name="Final Processing",
        execution_type=ExecutionType.PARALLEL,
        steps=[
            Step(
                id="update_status",
                name="Update Proposal Status",
                type="computation",
                agent_type="system",
                inputs={
                    "type": "status_update",
                    "target_status": "approved",
                    "update_fields": {
                        "approved_at": "current_timestamp",
                        "workflow_completed": True
                    }
                }
            ),
            Step(
                id="notify_requester",
                name="Notify Requester",
                type="notification",
                agent_type="notification",
                inputs={
                    "channel": "email",
                    "template": "capex_approval_complete",
                    "subject": "Your CapEx Proposal Has Been Approved"
                }
            ),
            Step(
                id="create_audit_record",
                name="Create Audit Record",
                type="computation",
                agent_type="system",
                inputs={
                    "type": "audit",
                    "action": "proposal_approved",
                    "retain_data": {
                        "approval_chain": "workflow_outputs",
                        "final_approver": "last_approver",
                        "approval_date": "current_timestamp"
                    }
                }
            )
        ]
    )


# Convenience function that matches the existing interface
def get_dynamic_capex_proposal_workflow() -> WorkflowDefinition:
    """
    Get a template workflow definition for dynamic CapEx proposals.
    
    Note: This returns a template. The actual dynamic workflow is built
    by build_dynamic_capex_workflow() using live database thresholds.
    """
    return WorkflowDefinition(
        name="dynamic_capex_approval_template",
        description="Template for dynamic CapEx approval workflows",
        version="1.0.0",
        step_groups=[
            _build_initial_processing_group(),
            # Approval steps will be dynamically inserted here
            _build_final_processing_group()
        ],
        metadata={
            "category": "finance",
            "subcategory": "capex",
            "template": True,
            "requires_dynamic_build": True
        }
    )