# assistants/finance/capex/services/workflow_builder_v2.py
"""
Dynamic workflow builder for CapEx proposals V2.
Generates workflow definitions matching the new structure.
"""

from typing import Dict, Any, List, Optional
from decimal import Decimal
from uuid import UUID


class CapexWorkflowBuilderV2:
    """
    Builds dynamic workflow definitions based on CapEx proposals.
    Generates the complete workflow structure with step groups, validation, and DoP routing.
    """
    
    @classmethod
    def build_workflow_definition(
        cls,
        proposal_amount: Decimal,
        department: str,
        account_settings: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Build a complete workflow definition for a CapEx proposal.
        
        Args:
            proposal_amount: The amount requested
            department: Department making the request
            account_settings: Account-specific configurations
        
        Returns:
            Complete workflow definition as dict
        """
        settings = account_settings or {}
        
        # Build the workflow structure
        workflow = {
            "name": "CapEx Approval (Standard)",
            "slug": "capex-approval",
            "version": "1.0.0",
            "metadata": {
                "domain": "finance",
                "use_case": "capex",
                "ui": {
                    "show_sla": True,
                    "show_meeting_and_comments": True
                }
            },
            "step_groups": [],
            "flow": []
        }
        
        # 1. Initiation Checks Group
        initiation_group = cls._build_initiation_group()
        workflow["step_groups"].append(initiation_group)
        workflow["flow"].append(initiation_group["id"])
        
        # 2. HOD Review Group
        hod_group = cls._build_hod_review_group(department)
        workflow["step_groups"].append(hod_group)
        workflow["flow"].append(hod_group["id"])
        
        # 3. Finance Hygiene Check
        hygiene_group = cls._build_finance_hygiene_group()
        workflow["step_groups"].append(hygiene_group)
        workflow["flow"].append(hygiene_group["id"])
        
        # 4. DoP-Based Approvals
        dop_group = cls._build_dop_approval_group(
            proposal_amount,
            settings.get('dop_rules', cls._get_default_dop_rules())
        )
        workflow["step_groups"].append(dop_group)
        workflow["flow"].append(dop_group["id"])
        
        # 5. Finalization (only for approved proposals)
        finalization_group = cls._build_finalization_group()
        workflow["step_groups"].append(finalization_group)
        workflow["flow"].append(finalization_group["id"])
        
        return workflow
    
    @classmethod
    def _build_initiation_group(cls) -> Dict[str, Any]:
        """Build the initiation checks group."""
        return {
            "id": "g_initiation_checks",
            "name": "Initiation Checks",
            "execution_type": "sequential",
            "stop_on_failure": True,
            "steps": [
                {
                    "id": "validate_payload",
                    "name": "Validate Proposal Payload",
                    "type": "validation",
                    "agent_type": "validation",
                    "inputs": {
                        "required_fields": [
                            "title", "amount", "currency", 
                            "department", "justification", "attachments"
                        ]
                    }
                },
                {
                    "id": "budget_guardrail",
                    "name": "Budget Guardrail",
                    "type": "validation",
                    "agent_type": "validation",
                    "inputs": {
                        "mode": "budgeted",  # MVP scope: budgeted path
                        "compare": "requested_vs_aop",  # uses AOP line in context
                        "allow_equal_or_less": True
                    }
                }
            ]
        }
    
    @classmethod
    def _build_hod_review_group(cls, department: str) -> Dict[str, Any]:
        """Build the HOD review group."""
        return {
            "id": "g_hod_review",
            "name": "HOD Review",
            "execution_type": "sequential",
            "stop_on_failure": True,
            "steps": [
                {
                    "id": "hod_approval",
                    "name": "HOD Approval",
                    "type": "approval",
                    "agent_type": "approval",
                    "inputs": {
                        "approvers_source": "role:DEPT_HEAD",  # resolved by RBAC map
                        "department": department,
                        "min_approvals": 1,
                        "timeout_hours": 48,
                        "allow_actions": [
                            "approve", "reject", 
                            "request_meeting", "add_comments"
                        ]
                    }
                }
            ]
        }
    
    @classmethod
    def _build_finance_hygiene_group(cls) -> Dict[str, Any]:
        """Build the finance hygiene check group."""
        return {
            "id": "g_finance_hygiene",
            "name": "Finance Hygiene Check",
            "execution_type": "sequential",
            "stop_on_failure": True,
            "steps": [
                {
                    "id": "finance_hygiene",
                    "name": "Finance Hygiene",
                    "type": "approval",
                    "agent_type": "approval",
                    "inputs": {
                        "approvers_source": "role:FINANCE_TEAM",
                        "min_approvals": 1,
                        "timeout_hours": 48,
                        "allow_actions": [
                            "approve", "reject",
                            "request_meeting", "add_comments"
                        ]
                    }
                }
            ]
        }
    
    @classmethod
    def _build_dop_approval_group(
        cls,
        amount: Decimal,
        dop_rules: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Build the DoP-based approval group."""
        
        # Determine the approval level based on amount
        approval_level = cls._determine_dop_level(amount, dop_rules)
        
        steps = []
        
        # First step: Initial finance approval
        steps.append({
            "id": "finance_approval",
            "name": f"Finance Approval ({approval_level['name']})",
            "type": "approval",
            "agent_type": "approval",
            "inputs": {
                "approvers_source": approval_level["route_to"],
                "min_approvals": 1,
                "timeout_hours": 48,
                "auto_approve": False,
                "dop_rules": dop_rules,
                "amount": float(amount)
            }
        })
        
        # If escalation is needed (amount > L1 threshold)
        if approval_level.get("needs_escalation", False):
            steps.append({
                "id": "finance_approval_escalated",
                "name": "Finance/CFO Approval (DoP Escalation)",
                "type": "approval",
                "agent_type": "approval",
                "inputs": {
                    "approvers_source": "dynamic:prior_step_route_to",
                    "min_approvals": 1,
                    "timeout_hours": 72,
                    "allow_actions": [
                        "approve", "reject",
                        "request_meeting", "add_comments"
                    ]
                }
            })
        
        return {
            "id": "g_dop",
            "name": "DoP-Based Approvals",
            "execution_type": "sequential",
            "stop_on_failure": True,
            "steps": steps
        }
    
    @classmethod
    def _build_finalization_group(cls) -> Dict[str, Any]:
        """Build the finalization group."""
        return {
            "id": "g_finalization",
            "name": "Finance Finalization & IO/WBS",
            "execution_type": "sequential",
            "stop_on_failure": False,
            "steps": [
                {
                    "id": "finance_processing",
                    "name": "Finance Final Processing",
                    "type": "notification",
                    "agent_type": "notification",
                    "inputs": {
                        "notify": "role:FINANCE_BACKOFFICE",
                        "message_template": "Final finance processing started for CapEx proposal {{proposal_id}}"
                    }
                },
                {
                    "id": "io_wbs_creation",
                    "name": "Create IO/WBS in SAP",
                    "type": "integration",
                    "agent_type": "transform",
                    "inputs": {
                        "system": "SAP",
                        "operation": "create_io_wbs",
                        "payload_from": "proposal_and_approvals"
                    }
                }
            ]
        }
    
    @classmethod
    def _get_default_dop_rules(cls) -> List[Dict[str, Any]]:
        """Get default DoP rules."""
        return [
            {
                "max_amount": 2500000,
                "route_to": "role:FINANCE_APPROVER_L1",
                "name": "DoP Level 1"
            },
            {
                "min_amount": 2500000,
                "max_amount": 10000000,
                "route_to": "role:FINANCE_APPROVER_L2",
                "name": "DoP Level 2",
                "needs_escalation": True
            },
            {
                "min_amount": 10000000,
                "route_to": "role:CFO",
                "name": "CFO Level",
                "needs_escalation": True
            }
        ]
    
    @classmethod
    def _determine_dop_level(
        cls,
        amount: Decimal,
        dop_rules: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Determine the DoP level based on amount."""
        amount_float = float(amount)
        
        for rule in dop_rules:
            min_amt = rule.get("min_amount", 0)
            max_amt = rule.get("max_amount", float('inf'))
            
            if min_amt <= amount_float <= max_amt:
                return rule
        
        # Default to highest level if no rule matches
        return dop_rules[-1] if dop_rules else {
            "route_to": "role:CFO",
            "name": "CFO Level",
            "needs_escalation": True
        }
    
    @classmethod
    def build_role_mappings(cls, account_id: UUID) -> Dict[str, List[str]]:
        """
        Build role to user/email mappings for an account.
        In production, this would query the RBAC system.
        
        Args:
            account_id: Account ID
        
        Returns:
            Dict mapping role names to list of user emails/IDs
        """
        # For MVP, return static mappings
        # In production, query the roles and user_roles tables
        return {
            "DEPT_HEAD": ["hod@example.com"],
            "FINANCE_TEAM": ["finance.team@example.com"],
            "FINANCE_APPROVER_L1": ["finance.l1@example.com"],
            "FINANCE_APPROVER_L2": ["finance.l2@example.com"],
            "CFO": ["cfo@example.com"],
            "FINANCE_BACKOFFICE": ["finance.backoffice@example.com"]
        }
    
    @classmethod
    def resolve_approvers(
        cls,
        approvers_source: str,
        role_mappings: Dict[str, List[str]],
        context: Dict[str, Any]
    ) -> List[str]:
        """
        Resolve approvers from source specification.
        
        Args:
            approvers_source: Source specification (role:ROLE_NAME or dynamic:...)
            role_mappings: Role to user mappings
            context: Runtime context
        
        Returns:
            List of approver emails/IDs
        """
        if approvers_source.startswith("role:"):
            role_name = approvers_source.replace("role:", "")
            return role_mappings.get(role_name, [])
        
        elif approvers_source.startswith("dynamic:"):
            # Handle dynamic routing based on prior steps
            if approvers_source == "dynamic:prior_step_route_to":
                # Get from context or prior step output
                return context.get("escalated_approvers", [])
        
        # Default fallback
        return [approvers_source] if approvers_source else []