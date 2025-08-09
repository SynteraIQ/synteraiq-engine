"""
CapEx Approval Rules Entity

Defines business rules for dynamic workflow generation based on:
- Amount thresholds
- Department
- Category
- Geographic region
- Risk level
"""

import enum
from typing import Optional, List, Dict, Any
from decimal import Decimal
from sqlalchemy import (
    Column, String, Text, Boolean, ForeignKey, 
    DECIMAL, Integer, Index, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship, validates

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, VersionedEntityMixin


class RuleOperator(str, enum.Enum):
    """Comparison operators for rules"""
    EQUALS = "="
    NOT_EQUALS = "!="
    GREATER_THAN = ">"
    GREATER_THAN_OR_EQUAL = ">="
    LESS_THAN = "<"
    LESS_THAN_OR_EQUAL = "<="
    IN = "in"
    NOT_IN = "not_in"
    BETWEEN = "between"
    CONTAINS = "contains"


class RuleAction(str, enum.Enum):
    """Actions to take when rule matches"""
    ADD_APPROVER = "add_approver"
    ADD_STEP = "add_step"
    SET_SLA = "set_sla"
    REQUIRE_ATTACHMENT = "require_attachment"
    NOTIFY = "notify"
    ESCALATE = "escalate"
    ROUTE_TO = "route_to"
    SKIP_STEP = "skip_step"


class CapexApprovalRule(BaseEntity, TenantScopedMixin, VersionedEntityMixin):
    """
    Business rules for CapEx approval workflows.
    
    Rules are evaluated to dynamically generate workflow definitions
    based on proposal characteristics.
    
    Example rules:
    - If amount > 100000 AND department = "IT" → Add CTO approval
    - If amount > 500000 → Add board approval
    - If category = "emergency" → Set SLA to 24 hours
    - If region = "APAC" → Route to APAC finance team
    """
    
    __tablename__ = "capex_approval_rules"
    __version_unique_with__ = ['rule_code']
    __table_args_orig__ = (
        Index('ix_capex_rules_priority', 'priority'),
        Index('ix_capex_rules_active', 'is_active'),
        CheckConstraint('priority >= 0 AND priority <= 1000', name='check_priority_range'),
    )
    
    # ========== Rule Identity ==========
    rule_code = Column(String(50), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    
    # ========== Rule Configuration ==========
    priority = Column(Integer, nullable=False, default=100)  # Lower number = higher priority
    is_active = Column(Boolean, nullable=False, default=True)
    
    # ========== Conditions (All must match) ==========
    conditions = Column(JSONB, nullable=False, default=[])
    """
    Example conditions:
    [
        {
            "field": "amount",
            "operator": ">",
            "value": 100000
        },
        {
            "field": "department",
            "operator": "in",
            "value": ["IT", "Engineering"]
        },
        {
            "field": "category",
            "operator": "=",
            "value": "software"
        }
    ]
    """
    
    # ========== Actions (Applied when conditions match) ==========
    actions = Column(JSONB, nullable=False, default=[])
    """
    Example actions:
    [
        {
            "type": "add_approver",
            "config": {
                "role": "cto",
                "step_name": "CTO Approval",
                "timeout_hours": 48,
                "can_delegate": true
            }
        },
        {
            "type": "set_sla",
            "config": {
                "hours": 24
            }
        },
        {
            "type": "notify",
            "config": {
                "recipients": ["finance-team@company.com"],
                "template": "high_value_capex"
            }
        }
    ]
    """
    
    # ========== Workflow Configuration ==========
    step_group_template = Column(JSONB, nullable=True)
    """
    Template for step group to add when rule matches:
    {
        "id": "executive_approval",
        "name": "Executive Approval",
        "steps": [
            {
                "id": "cfo_approval",
                "name": "CFO Approval",
                "type": "approval",
                "assignee": {"role": "cfo"},
                "timeout_hours": 48
            }
        ]
    }
    """
    
    # ========== Scope ==========
    applicable_departments = Column(ARRAY(String), nullable=True)  # NULL = all departments
    applicable_categories = Column(ARRAY(String), nullable=True)  # NULL = all categories
    applicable_regions = Column(ARRAY(String), nullable=True)  # NULL = all regions
    
    # ========== Amount Thresholds ==========
    min_amount = Column(DECIMAL(15, 2), nullable=True)
    max_amount = Column(DECIMAL(15, 2), nullable=True)
    currency = Column(String(3), nullable=False, default='USD')
    
    # ========== Metadata ==========
    tags = Column(JSONB, nullable=False, default=[])
    metadata = Column(JSONB, nullable=False, default={})
    
    # ========== Relationships ==========
    created_by_user = relationship("User", foreign_keys=[BaseEntity.created_by])
    
    @validates('conditions')
    def validate_conditions(self, key, conditions):
        """Validate condition structure"""
        if not isinstance(conditions, list):
            raise ValueError("Conditions must be a list")
        
        for condition in conditions:
            if not all(k in condition for k in ['field', 'operator', 'value']):
                raise ValueError("Each condition must have field, operator, and value")
            
            if condition['operator'] not in [op.value for op in RuleOperator]:
                raise ValueError(f"Invalid operator: {condition['operator']}")
        
        return conditions
    
    @validates('actions')
    def validate_actions(self, key, actions):
        """Validate action structure"""
        if not isinstance(actions, list):
            raise ValueError("Actions must be a list")
        
        for action in actions:
            if 'type' not in action or 'config' not in action:
                raise ValueError("Each action must have type and config")
            
            if action['type'] not in [a.value for a in RuleAction]:
                raise ValueError(f"Invalid action type: {action['type']}")
        
        return actions
    
    def evaluate(self, proposal_data: Dict[str, Any]) -> bool:
        """
        Evaluate if this rule applies to the given proposal.
        
        Args:
            proposal_data: Dictionary containing proposal fields
            
        Returns:
            True if all conditions match, False otherwise
        """
        # Check amount thresholds
        if self.min_amount and proposal_data.get('amount', 0) < self.min_amount:
            return False
        if self.max_amount and proposal_data.get('amount', 0) > self.max_amount:
            return False
        
        # Check department scope
        if self.applicable_departments:
            if proposal_data.get('department') not in self.applicable_departments:
                return False
        
        # Check category scope
        if self.applicable_categories:
            if proposal_data.get('category') not in self.applicable_categories:
                return False
        
        # Evaluate conditions
        for condition in self.conditions:
            field = condition['field']
            operator = condition['operator']
            expected_value = condition['value']
            actual_value = proposal_data.get(field)
            
            if not self._evaluate_condition(actual_value, operator, expected_value):
                return False
        
        return True
    
    def _evaluate_condition(self, actual, operator: str, expected) -> bool:
        """Evaluate a single condition"""
        if operator == "=":
            return actual == expected
        elif operator == "!=":
            return actual != expected
        elif operator == ">":
            return actual > expected
        elif operator == ">=":
            return actual >= expected
        elif operator == "<":
            return actual < expected
        elif operator == "<=":
            return actual <= expected
        elif operator == "in":
            return actual in expected
        elif operator == "not_in":
            return actual not in expected
        elif operator == "between":
            return expected[0] <= actual <= expected[1]
        elif operator == "contains":
            return expected in str(actual)
        return False
    
    def __repr__(self):
        return f"<CapexApprovalRule {self.rule_code} (priority: {self.priority})>"


class RuleSet(BaseEntity, TenantScopedMixin):
    """
    Collection of rules that work together.
    Allows grouping and organizing rules.
    """
    
    __tablename__ = "capex_rule_sets"
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, nullable=False, default=True)
    
    # Rules in this set (stored as array of rule IDs)
    rule_ids = Column(ARRAY(UUID), nullable=False, default=[])
    
    # Evaluation strategy
    evaluation_mode = Column(String(20), nullable=False, default="all")  # all, any, sequential
    
    # Default workflow template to use
    workflow_template_id = Column(UUID(as_uuid=True), ForeignKey("workflow_templates.id"))
    
    workflow_template = relationship("WorkflowTemplate")
    
    def __repr__(self):
        return f"<RuleSet {self.name}>"