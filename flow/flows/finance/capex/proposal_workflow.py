"""
CapEx proposal approval workflow definitions.
"""
from typing import Dict, Any, List
from decimal import Decimal

from flow.core.models import (
    WorkflowDefinition,
    StepGroup,
    Step,
    StepRule,
    RuleCondition
)


def get_capex_proposal_workflow() -> WorkflowDefinition:
    """
    Get the standard CapEx proposal approval workflow.
    
    This workflow handles:
    1. Initial validation
    2. LLM extraction of key information
    3. Multi-level approvals based on amount
    4. Notifications at each stage
    
    Returns:
        WorkflowDefinition for CapEx proposals
    """
    return WorkflowDefinition(
        name="capex_proposal_approval",
        description="Standard CapEx proposal approval workflow",
        version="1.0.0",
        step_groups=[
            # Group 1: Initial Processing (Parallel)
            StepGroup(
                id="initial_processing",
                name="Initial Processing",
                execution_type="parallel",
                steps=[
                    Step(
                        id="validate_proposal",
                        name="Validate Proposal",
                        type="validation",
                        agent_type="validation",
                        inputs={
                            "required_fields": [
                                "project_name",
                                "amount",
                                "currency",
                                "department",
                                "justification"
                            ],
                            "rules": [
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
                        name="Extract Details with LLM",
                        type="ai_task",
                        agent_type="llm_extract",
                        inputs={
                            "source_field": "justification",
                            "extract_fields": [
                                "objectives",
                                "risks",
                                "timeline",
                                "budget_justification",
                                "category"
                            ],
                            "model": "gpt-3.5-turbo"
                        }
                    )
                ]
            ),
            
            # Group 2: Department Approval (Sequential)
            StepGroup(
                id="department_approval",
                name="Department Approval",
                execution_type="sequential",
                stop_on_failure=True,
                steps=[
                    Step(
                        id="notify_department_head",
                        name="Notify Department Head",
                        type="notification",
                        agent_type="notification",
                        inputs={
                            "channel": "email",
                            "template": "approval_request",
                            "subject": "CapEx Approval Required: {project_name}"
                        }
                    ),
                    Step(
                        id="department_head_approval",
                        name="Department Head Approval",
                        type="approval",
                        agent_type="approval",
                        inputs={
                            "approval_level": "level_1",  # Department level
                            "auto_approve_threshold": 50000,
                            "timeout_hours": 48
                        },
                        rules=[
                            StepRule(
                                name="skip_for_small_amounts",
                                conditions=[
                                    RuleCondition(
                                        field="amount",
                                        operator="less_than",
                                        value=10000
                                    )
                                ],
                                action="skip",
                                reason="Amount below department approval threshold"
                            )
                        ]
                    )
                ]
            ),
            
            # Group 3: Finance Review (Sequential)
            StepGroup(
                id="finance_review",
                name="Finance Review",
                execution_type="sequential",
                steps=[
                    Step(
                        id="finance_validation",
                        name="Finance Validation",
                        type="validation",
                        agent_type="validation",
                        inputs={
                            "required_fields": ["budget_code", "cost_center"],
                            "rules": [
                                {
                                    "field": "budget_code",
                                    "type": "pattern",
                                    "value": "^[A-Z]{3}-\\d{4}$"
                                }
                            ]
                        },
                        rules=[
                            StepRule(
                                name="skip_for_IT_dept",
                                conditions=[
                                    RuleCondition(
                                        field="department",
                                        operator="equals",
                                        value="IT"
                                    ),
                                    RuleCondition(
                                        field="amount",
                                        operator="less_than",
                                        value=100000
                                    )
                                ],
                                action="skip",
                                reason="IT department has pre-approved budget"
                            )
                        ]
                    ),
                    Step(
                        id="finance_approval",
                        name="Finance Approval",
                        type="approval",
                        agent_type="approval",
                        inputs={
                            "approval_level": "level_2",  # Division level
                            "auto_approve_threshold": 25000
                        },
                        rules=[
                            StepRule(
                                name="require_for_large_amounts",
                                conditions=[
                                    RuleCondition(
                                        field="amount",
                                        operator="greater_than",
                                        value=100000
                                    )
                                ],
                                action="execute",
                                reason="Large amount requires finance review"
                            )
                        ]
                    )
                ]
            ),
            
            # Group 4: Executive Approval (Sequential)
            StepGroup(
                id="executive_approval",
                name="Executive Approval",
                execution_type="sequential",
                steps=[
                    Step(
                        id="cfo_approval",
                        name="CFO Approval",
                        type="approval",
                        agent_type="approval",
                        inputs={
                            "approval_level": "level_6",  # Deputy CEO level (CFO)
                            "auto_approve": False
                        },
                        rules=[
                            StepRule(
                                name="cfo_for_large_amounts",
                                conditions=[
                                    RuleCondition(
                                        field="amount",
                                        operator="greater_than",
                                        value=500000
                                    )
                                ],
                                action="execute",
                                reason="Amount exceeds CFO approval threshold"
                            ),
                            StepRule(
                                name="skip_cfo_for_small",
                                conditions=[
                                    RuleCondition(
                                        field="amount",
                                        operator="less_than_or_equal",
                                        value=500000
                                    )
                                ],
                                action="skip",
                                reason="Amount below CFO approval threshold"
                            )
                        ]
                    ),
                    Step(
                        id="ceo_approval",
                        name="CEO Approval",
                        type="approval",
                        agent_type="approval",
                        inputs={
                            "approval_level": "level_7",  # CEO level
                            "auto_approve": False
                        },
                        rules=[
                            StepRule(
                                name="ceo_for_very_large",
                                conditions=[
                                    RuleCondition(
                                        field="amount",
                                        operator="greater_than",
                                        value=1000000
                                    )
                                ],
                                action="execute",
                                reason="Amount exceeds CEO approval threshold"
                            ),
                            StepRule(
                                name="skip_ceo_otherwise",
                                conditions=[
                                    RuleCondition(
                                        field="amount",
                                        operator="less_than_or_equal",
                                        value=1000000
                                    )
                                ],
                                action="skip",
                                reason="Amount below CEO approval threshold"
                            )
                        ]
                    )
                ]
            ),
            
            # Group 5: Final Processing (Parallel)
            StepGroup(
                id="final_processing",
                name="Final Processing",
                execution_type="parallel",
                steps=[
                    Step(
                        id="update_erp",
                        name="Update ERP System",
                        type="integration",
                        agent_type="transform",
                        inputs={
                            "type": "enrich",
                            "static_fields": {
                                "status": "approved",
                                "system": "ERP"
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
                            "template": "approval_complete",
                            "subject": "Your CapEx Proposal Has Been Approved"
                        }
                    ),
                    Step(
                        id="archive_documents",
                        name="Archive Documents",
                        type="computation",
                        agent_type="transform",
                        inputs={
                            "type": "mapping",
                            "mappings": {
                                "proposal_id": "archive_id",
                                "documents": "archived_documents"
                            }
                        }
                    )
                ]
            )
        ],
        metadata={
            "category": "finance",
            "subcategory": "capex",
            "compliance": ["SOX", "ISO-27001"],
            "sla_hours": 72
        }
    )


def get_capex_resubmission_workflow() -> WorkflowDefinition:
    """
    Get the CapEx resubmission workflow.
    
    This is a simplified workflow for resubmitted proposals that:
    1. Validates changes
    2. Reviews previous feedback
    3. Routes to appropriate approval level
    
    Returns:
        WorkflowDefinition for CapEx resubmissions
    """
    return WorkflowDefinition(
        name="capex_proposal_resubmission",
        description="CapEx proposal resubmission workflow",
        version="1.0.0",
        step_groups=[
            # Group 1: Resubmission Validation
            StepGroup(
                id="resubmission_validation",
                name="Resubmission Validation",
                execution_type="sequential",
                steps=[
                    Step(
                        id="validate_changes",
                        name="Validate Changes",
                        type="validation",
                        agent_type="validation",
                        inputs={
                            "required_fields": [
                                "revision_comment",
                                "changes_summary"
                            ]
                        }
                    ),
                    Step(
                        id="compare_versions",
                        name="Compare with Previous Version",
                        type="computation",
                        agent_type="transform",
                        inputs={
                            "type": "enrich",
                            "computed_fields": {
                                "amount_change": {
                                    "type": "expression",
                                    "expression": "amount - original_amount"
                                }
                            }
                        }
                    )
                ]
            ),
            
            # Group 2: Expedited Review
            StepGroup(
                id="expedited_review",
                name="Expedited Review",
                execution_type="sequential",
                steps=[
                    Step(
                        id="notify_previous_approvers",
                        name="Notify Previous Approvers",
                        type="notification",
                        agent_type="notification",
                        inputs={
                            "channel": "email",
                            "template": "resubmission_notification",
                            "subject": "CapEx Resubmission: {project_name}"
                        }
                    ),
                    Step(
                        id="expedited_approval",
                        name="Expedited Approval",
                        type="approval",
                        agent_type="approval",
                        inputs={
                            "approval_level": "expedited",
                            "previous_approvers_only": True,
                            "timeout_hours": 24
                        },
                        rules=[
                            StepRule(
                                name="auto_approve_minor_changes",
                                conditions=[
                                    RuleCondition(
                                        field="amount_change",
                                        operator="less_than",
                                        value=10000
                                    )
                                ],
                                action="skip",
                                reason="Minor change auto-approved"
                            )
                        ]
                    )
                ]
            ),
            
            # Group 3: Final Update
            StepGroup(
                id="final_update",
                name="Final Update",
                execution_type="parallel",
                steps=[
                    Step(
                        id="update_status",
                        name="Update Proposal Status",
                        type="computation",
                        agent_type="transform",
                        inputs={
                            "type": "enrich",
                            "static_fields": {
                                "status": "resubmitted_approved",
                                "revision_count": 1
                            }
                        }
                    ),
                    Step(
                        id="notify_completion",
                        name="Notify Completion",
                        type="notification",
                        agent_type="notification",
                        inputs={
                            "channel": "email",
                            "template": "resubmission_approved"
                        }
                    )
                ]
            )
        ],
        metadata={
            "category": "finance",
            "subcategory": "capex_resubmission",
            "parent_workflow": "capex_proposal_approval",
            "sla_hours": 24
        }
    )