"""
Workflow template library.

Pre-built workflow templates for common patterns.
"""
from typing import List, Dict, Any, Optional
from uuid import uuid4


class WorkflowTemplateLibrary:
    """Library of reusable workflow templates."""
    
    @staticmethod
    def capex_approval(
        threshold: float = 1000000,
        require_executive: bool = True,
        parallel_approvals: bool = True
    ) -> Dict[str, Any]:
        """
        Standard CapEx approval workflow template.
        
        Args:
            threshold: Amount threshold for executive approval
            require_executive: Whether to require executive approval
            parallel_approvals: Whether team approvals run in parallel
        
        Returns:
            Complete workflow definition
        """
        workflow = {
            "id": str(uuid4()),
            "name": "CapEx Standard Approval",
            "version": "1.0.0",
            "description": "Standard capital expenditure approval workflow",
            
            "steps": [
                {
                    "id": "validate",
                    "uses": "validation",
                    "name": "Validate Proposal",
                    "inputs": {
                        "required_fields": ["amount", "justification", "department"],
                        "max_amount": 10000000
                    },
                    "retry": {
                        "max_attempts": 2,
                        "backoff": "linear"
                    }
                },
                {
                    "id": "budget-check",
                    "uses": "validation",
                    "name": "Check Budget",
                    "inputs": {
                        "check_type": "department_budget"
                    },
                    "cost_estimate": {
                        "tokens": 100,
                        "cost_per_1k": 0.002
                    }
                },
                {
                    "id": "manager-approval",
                    "uses": "approval",
                    "name": "Manager Approval",
                    "inputs": {
                        "approver_role": "department_manager",
                        "timeout_hours": 24
                    }
                },
                {
                    "id": "finance-approval",
                    "uses": "approval",
                    "name": "Finance Approval",
                    "inputs": {
                        "approver_role": "finance_team",
                        "timeout_hours": 48
                    }
                },
                {
                    "id": "notify",
                    "uses": "notification",
                    "name": "Send Notifications",
                    "inputs": {
                        "template": "approval_complete"
                    }
                }
            ],
            
            "groups": [
                {
                    "id": "validation",
                    "name": "Validation",
                    "type": "sequential",
                    "steps": ["validate", "budget-check"],
                    "stop_on_failure": True
                },
                {
                    "id": "approvals",
                    "name": "Approvals",
                    "type": "parallel" if parallel_approvals else "sequential",
                    "steps": ["manager-approval", "finance-approval"],
                    "stop_on_failure": False
                },
                {
                    "id": "completion",
                    "name": "Completion",
                    "type": "sequential",
                    "steps": ["notify"],
                    "stop_on_failure": False
                }
            ],
            
            "flow": ["validation", "approvals"],
            
            "hooks": {
                "on_error": [
                    {
                        "type": "notification",
                        "config": {
                            "template": "workflow_error",
                            "recipients": ["admin"]
                        }
                    }
                ],
                "on_complete": [
                    {
                        "type": "audit_log",
                        "config": {"level": "info"}
                    }
                ]
            },
            
            "config": {
                "max_retries": 3,
                "timeout_hours": 72
            }
        }
        
        # Add executive approval if required
        if require_executive:
            workflow["steps"].append({
                "id": "executive-approval",
                "uses": "approval",
                "name": "Executive Approval",
                "inputs": {
                    "approver_role": "executive",
                    "required_for_amount_above": threshold
                }
            })
            workflow["groups"].insert(2, {
                "id": "executive",
                "name": "Executive Review",
                "type": "sequential",
                "steps": ["executive-approval"],
                "stop_on_failure": True
            })
            workflow["flow"].insert(2, "executive")
        
        workflow["flow"].append("completion")
        
        return workflow
    
    @staticmethod
    def simple_approval(
        approvers: List[str],
        parallel: bool = False,
        timeout_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Simple approval workflow template.
        
        Args:
            approvers: List of approver identifiers
            parallel: Whether approvals run in parallel
            timeout_hours: Timeout for each approval
        
        Returns:
            Complete workflow definition
        """
        steps = []
        step_ids = []
        
        for i, approver in enumerate(approvers):
            step_id = f"approval-{i+1}"
            steps.append({
                "id": step_id,
                "uses": "approval",
                "name": f"Approval from {approver}",
                "inputs": {
                    "approver": approver,
                    "timeout_hours": timeout_hours
                }
            })
            step_ids.append(step_id)
        
        return {
            "id": str(uuid4()),
            "name": "Simple Approval Workflow",
            "version": "1.0.0",
            "steps": steps,
            "groups": [
                {
                    "id": "approvals",
                    "name": "Approvals",
                    "type": "parallel" if parallel else "sequential",
                    "steps": step_ids,
                    "stop_on_failure": True
                }
            ],
            "flow": ["approvals"]
        }
    
    @staticmethod
    def data_processing_pipeline(
        stages: List[Dict[str, Any]],
        parallel_processing: bool = False
    ) -> Dict[str, Any]:
        """
        Data processing pipeline template.
        
        Args:
            stages: List of processing stages
            parallel_processing: Whether stages can run in parallel
        
        Returns:
            Complete workflow definition
        """
        steps = []
        groups = []
        flow = []
        
        for i, stage in enumerate(stages):
            stage_id = f"stage-{i+1}"
            step_id = f"process-{i+1}"
            
            steps.append({
                "id": step_id,
                "uses": stage.get("processor", "transform"),
                "name": stage.get("name", f"Stage {i+1}"),
                "inputs": stage.get("inputs", {}),
                "retry": {
                    "max_attempts": 3,
                    "backoff": "exponential"
                },
                "compensate": stage.get("compensate")  # Rollback logic
            })
            
            groups.append({
                "id": stage_id,
                "name": stage.get("name", f"Stage {i+1}"),
                "type": "sequential",
                "steps": [step_id],
                "stop_on_failure": True
            })
            
            flow.append(stage_id)
        
        return {
            "id": str(uuid4()),
            "name": "Data Processing Pipeline",
            "version": "1.0.0",
            "steps": steps,
            "groups": groups,
            "flow": flow,
            "config": {
                "parallel_processing": parallel_processing,
                "checkpoint_enabled": True
            }
        }
    
    @staticmethod
    def conditional_workflow(
        condition_step: Dict[str, Any],
        true_branch: List[Dict[str, Any]],
        false_branch: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Workflow with conditional branching.
        
        Args:
            condition_step: Step that evaluates condition
            true_branch: Steps to execute if condition is true
            false_branch: Steps to execute if condition is false
        
        Returns:
            Complete workflow definition
        """
        steps = [condition_step]
        
        # Add branch steps
        true_step_ids = []
        for i, step in enumerate(true_branch):
            step_id = f"true-{i+1}"
            step["id"] = step_id
            steps.append(step)
            true_step_ids.append(step_id)
        
        false_step_ids = []
        for i, step in enumerate(false_branch):
            step_id = f"false-{i+1}"
            step["id"] = step_id
            steps.append(step)
            false_step_ids.append(step_id)
        
        return {
            "id": str(uuid4()),
            "name": "Conditional Workflow",
            "version": "1.0.0",
            "steps": steps,
            "groups": [
                {
                    "id": "condition",
                    "name": "Evaluate Condition",
                    "type": "sequential",
                    "steps": [condition_step["id"]],
                    "stop_on_failure": True
                },
                {
                    "id": "true-branch",
                    "name": "True Branch",
                    "type": "sequential",
                    "steps": true_step_ids,
                    "condition": "{{steps.condition.output.result}} == true"
                },
                {
                    "id": "false-branch",
                    "name": "False Branch",
                    "type": "sequential",
                    "steps": false_step_ids,
                    "condition": "{{steps.condition.output.result}} == false"
                }
            ],
            "flow": ["condition", "true-branch", "false-branch"]
        }


# Convenience functions
def get_template(template_name: str, **kwargs) -> Dict[str, Any]:
    """
    Get a workflow template by name.
    
    Args:
        template_name: Name of the template
        **kwargs: Template-specific parameters
    
    Returns:
        Workflow definition
    """
    templates = {
        "capex_approval": WorkflowTemplateLibrary.capex_approval,
        "simple_approval": WorkflowTemplateLibrary.simple_approval,
        "data_pipeline": WorkflowTemplateLibrary.data_processing_pipeline,
        "conditional": WorkflowTemplateLibrary.conditional_workflow
    }
    
    template_func = templates.get(template_name)
    if not template_func:
        raise ValueError(f"Unknown template: {template_name}")
    
    return template_func(**kwargs)