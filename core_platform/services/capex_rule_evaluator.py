"""
CapEx Rule Evaluator Service

Evaluates business rules and generates dynamic workflow definitions
based on proposal characteristics.
"""

from typing import List, Dict, Any, Optional, Tuple
from uuid import UUID
from decimal import Decimal
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_

from core_platform.entities.finance.capex.capex_approval_rules import (
    CapexApprovalRule,
    RuleSet,
    RuleAction
)
from core_platform.entities.core.workflow_types import (
    WorkflowTemplate,
    WorkflowDefinition
)
from core_platform.data_layer.base_repository import BaseRepository

logger = logging.getLogger(__name__)


class CapexRuleEvaluator:
    """
    Evaluates CapEx approval rules and generates workflow definitions.
    
    Process:
    1. Load applicable rules based on proposal
    2. Evaluate rules in priority order
    3. Collect all actions from matching rules
    4. Build workflow definition from template + rule actions
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.rule_repo = BaseRepository(CapexApprovalRule, session)
    
    async def evaluate_proposal(
        self,
        proposal_data: Dict[str, Any],
        account_id: UUID
    ) -> Tuple[List[CapexApprovalRule], Dict[str, Any]]:
        """
        Evaluate all applicable rules for a proposal.
        
        Args:
            proposal_data: Proposal fields (amount, department, category, etc.)
            account_id: Account ID for multi-tenancy
            
        Returns:
            Tuple of (matched_rules, workflow_config)
        """
        # Load active rules for account
        rules = await self._load_applicable_rules(account_id, proposal_data)
        
        # Evaluate rules and collect matches
        matched_rules = []
        for rule in rules:
            if rule.evaluate(proposal_data):
                matched_rules.append(rule)
                logger.info(f"Rule {rule.rule_code} matched for proposal")
        
        # Build workflow configuration from matched rules
        workflow_config = await self._build_workflow_config(matched_rules, proposal_data)
        
        return matched_rules, workflow_config
    
    async def _load_applicable_rules(
        self,
        account_id: UUID,
        proposal_data: Dict[str, Any]
    ) -> List[CapexApprovalRule]:
        """Load rules that could apply to this proposal"""
        
        query = select(CapexApprovalRule).where(
            and_(
                CapexApprovalRule.account_id == account_id,
                CapexApprovalRule.is_active == True,
                CapexApprovalRule.is_current == True  # Only current versions
            )
        )
        
        # Pre-filter by amount if provided
        amount = proposal_data.get('amount')
        if amount:
            query = query.where(
                or_(
                    CapexApprovalRule.min_amount.is_(None),
                    CapexApprovalRule.min_amount <= amount
                )
            ).where(
                or_(
                    CapexApprovalRule.max_amount.is_(None),
                    CapexApprovalRule.max_amount >= amount
                )
            )
        
        # Pre-filter by department if provided
        department = proposal_data.get('department')
        if department:
            query = query.where(
                or_(
                    CapexApprovalRule.applicable_departments.is_(None),
                    CapexApprovalRule.applicable_departments.contains([department])
                )
            )
        
        # Order by priority
        query = query.order_by(CapexApprovalRule.priority)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def _build_workflow_config(
        self,
        matched_rules: List[CapexApprovalRule],
        proposal_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Build workflow configuration from matched rules.
        
        Combines all rule actions into a workflow definition config.
        """
        config = {
            "step_groups": [],
            "agents": {},
            "sla_hours": None,
            "notifications": [],
            "required_attachments": [],
            "metadata": {
                "rules_applied": [r.rule_code for r in matched_rules],
                "evaluation_timestamp": datetime.utcnow().isoformat()
            }
        }
        
        # Process each matched rule
        for rule in matched_rules:
            # Add step groups from rules
            if rule.step_group_template:
                config["step_groups"].append(rule.step_group_template)
            
            # Process actions
            for action in rule.actions:
                await self._apply_action(config, action, proposal_data)
        
        # Ensure we have at least basic approval steps
        if not config["step_groups"]:
            config["step_groups"] = self._get_default_approval_steps(proposal_data)
        
        return config
    
    async def _apply_action(
        self,
        config: Dict[str, Any],
        action: Dict[str, Any],
        proposal_data: Dict[str, Any]
    ):
        """Apply a rule action to the workflow configuration"""
        
        action_type = action["type"]
        action_config = action["config"]
        
        if action_type == "add_approver":
            # Add an approval step
            step = {
                "id": f"approval_{action_config['role']}",
                "name": action_config.get('step_name', f"{action_config['role']} Approval"),
                "type": "approval",
                "agent": "human-in-loop",
                "config": {
                    "assignee": {"role": action_config['role']},
                    "timeout_hours": action_config.get('timeout_hours', 48),
                    "can_delegate": action_config.get('can_delegate', False)
                }
            }
            
            # Find or create appropriate step group
            group_id = action_config.get('group_id', 'additional_approvals')
            group = next((g for g in config["step_groups"] if g.get('id') == group_id), None)
            
            if not group:
                group = {
                    "id": group_id,
                    "name": "Additional Approvals",
                    "steps": []
                }
                config["step_groups"].append(group)
            
            group["steps"].append(step)
        
        elif action_type == "set_sla":
            # Set overall SLA
            config["sla_hours"] = action_config["hours"]
        
        elif action_type == "notify":
            # Add notification
            config["notifications"].append({
                "recipients": action_config["recipients"],
                "template": action_config.get("template", "default"),
                "when": action_config.get("when", "on_submit")
            })
        
        elif action_type == "require_attachment":
            # Add required attachment
            config["required_attachments"].append({
                "type": action_config["type"],
                "description": action_config.get("description", "Required document")
            })
        
        elif action_type == "route_to":
            # Route to specific team/person
            routing_step = {
                "id": f"routing_{action_config['target']}",
                "name": f"Route to {action_config['target']}",
                "type": "assignment",
                "agent": "router",
                "config": {
                    "target": action_config['target'],
                    "reason": action_config.get('reason', 'Rule-based routing')
                }
            }
            
            # Add as first step
            if config["step_groups"]:
                config["step_groups"][0]["steps"].insert(0, routing_step)
    
    def _get_default_approval_steps(self, proposal_data: Dict[str, Any]) -> List[Dict]:
        """Get default approval steps when no rules match"""
        
        amount = proposal_data.get('amount', 0)
        
        # Basic approval matrix
        if amount < 10000:
            return [{
                "id": "manager_approval",
                "name": "Manager Approval",
                "steps": [{
                    "id": "manager_approval_step",
                    "name": "Manager Approval",
                    "type": "approval",
                    "agent": "human-in-loop",
                    "config": {
                        "assignee": {"role": "manager"},
                        "timeout_hours": 48
                    }
                }]
            }]
        elif amount < 50000:
            return [{
                "id": "dept_head_approval",
                "name": "Department Head Approval",
                "steps": [{
                    "id": "dept_head_approval_step",
                    "name": "Department Head Approval",
                    "type": "approval",
                    "agent": "human-in-loop",
                    "config": {
                        "assignee": {"role": "dept_head"},
                        "timeout_hours": 48
                    }
                }]
            }]
        else:
            return [{
                "id": "executive_approval",
                "name": "Executive Approval",
                "steps": [
                    {
                        "id": "cfo_approval_step",
                        "name": "CFO Approval",
                        "type": "approval",
                        "agent": "human-in-loop",
                        "config": {
                            "assignee": {"role": "cfo"},
                            "timeout_hours": 72
                        }
                    }
                ]
            }]
    
    async def generate_workflow_definition(
        self,
        template_id: UUID,
        proposal_data: Dict[str, Any],
        account_id: UUID,
        user_id: UUID
    ) -> WorkflowDefinition:
        """
        Generate a workflow definition from template and rules.
        
        Args:
            template_id: Base workflow template ID
            proposal_data: Proposal data for rule evaluation
            account_id: Account ID
            user_id: User creating the definition
            
        Returns:
            Generated WorkflowDefinition
        """
        # Load template
        template_query = select(WorkflowTemplate).where(
            WorkflowTemplate.id == template_id
        )
        result = await self.session.execute(template_query)
        template = result.scalar_one_or_none()
        
        if not template:
            raise ValueError(f"Template {template_id} not found")
        
        # Evaluate rules
        matched_rules, workflow_config = await self.evaluate_proposal(
            proposal_data, account_id
        )
        
        # Merge template with rule-generated config
        schema_json = {
            **template.template_schema,
            **workflow_config,
            "base_template": str(template_id),
            "generated_from_rules": True
        }
        
        # Create workflow definition
        definition = WorkflowDefinition(
            account_id=account_id,
            template_id=template_id,
            slug=f"{template.slug}-{proposal_data.get('proposal_number', 'generated')}",
            version="1.0.0",
            name=f"{template.name} for {proposal_data.get('proposal_number', 'Proposal')}",
            description=f"Generated from rules for proposal {proposal_data.get('proposal_number')}",
            domain=template.domain,
            category=template.category,
            schema_json=schema_json,
            agents=workflow_config.get("agents", {}),
            config={
                "sla_hours": workflow_config.get("sla_hours"),
                "notifications": workflow_config.get("notifications", [])
            },
            metadata={
                "rules_applied": [r.rule_code for r in matched_rules],
                "proposal_data": proposal_data,
                "generated_at": datetime.utcnow().isoformat()
            },
            created_by=user_id
        )
        
        self.session.add(definition)
        await self.session.flush()
        
        return definition