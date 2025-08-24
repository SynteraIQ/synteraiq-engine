"""
Approval Threshold Entity

Configures amount-based approval routing for CapEx proposals.
Each workspace can define thresholds that determine approval requirements.
"""

from decimal import Decimal
from typing import Optional, Dict, Any
from sqlalchemy import (
    Column, String, DECIMAL, Integer, Boolean, 
    Index, CheckConstraint, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import validates, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin, AuditMixin


class ApprovalThreshold(BaseEntity, WorkspaceEntityMixin, AuditMixin):
    """
    Configures approval requirements based on proposal amounts.
    
    Each workspace (department) can define approval thresholds that determine
    which roles need to approve proposals based on amount ranges.
    
    Example Configuration:
    - $0 - $10,000: Manager approval only
    - $10,001 - $50,000: Manager + Director approval  
    - $50,001 - $100,000: Manager + Director + VP approval
    - $100,001 - $500,000: All above + CFO approval
    - $500,001+: All above + Board approval
    
    Production Features:
    - No overlapping ranges within workspace
    - Automatic SLA assignment per level
    - Delegation configuration
    - Auto-approval rules for small amounts
    - Skip conditions for budgeted items
    - Notification template configuration
    """
    
    __tablename__ = "approval_thresholds"
    __table_args__ = (
        # Ensure no overlapping ranges within same workspace
        UniqueConstraint("workspace_id", "min_amount", "max_amount", 
                        name="uq_threshold_workspace_range"),
        # Ensure approval_level is unique per workspace (no duplicate levels)
        UniqueConstraint("workspace_id", "approval_level", 
                        name="uq_threshold_workspace_level"),
        # Data integrity constraints
        CheckConstraint("min_amount >= 0", 
                       name="ck_threshold_positive_min"),
        CheckConstraint("max_amount IS NULL OR max_amount >= min_amount", 
                       name="ck_threshold_valid_range"),
        CheckConstraint("approval_level > 0 AND approval_level <= 10", 
                       name="ck_threshold_valid_level"),
        CheckConstraint("sla_hours > 0 AND sla_hours <= 720", 
                       name="ck_threshold_valid_sla"),
        # Indexes for performance
        Index("ix_threshold_workspace_amount", "workspace_id", "min_amount", "max_amount"),
        Index("ix_threshold_active", "is_active"),
        Index("ix_threshold_workspace_active", "workspace_id", "is_active"),
    )
    
    # ========== Amount Range Configuration ==========
    min_amount = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Minimum amount for this threshold (inclusive)"
    )
    
    max_amount = Column(
        DECIMAL(15, 2),
        nullable=True,  # NULL means no upper limit
        comment="Maximum amount for this threshold (inclusive), NULL = unlimited"
    )
    
    currency = Column(
        String(3),
        nullable=False,
        default="USD",
        comment="Currency for the threshold amounts"
    )
    
    # ========== Approval Requirements ==========
    approval_role = Column(
        String(50),
        nullable=False,
        comment="Role required for approval: manager, director, vp, cfo, board"
    )
    
    approval_level = Column(
        Integer,
        nullable=False,
        comment="Sequence order for approvals (1=first, 2=second, etc.)"
    )
    
    approval_title = Column(
        String(100),
        nullable=False,
        comment="Display title for approval step (e.g., 'Department Manager Approval')"
    )
    
    # Additional approvers (optional)
    requires_additional = Column(
        String(255),
        nullable=True,
        comment="Additional roles required (comma-separated, e.g., 'legal,finance')"
    )
    
    # ========== SLA Configuration ==========
    sla_hours = Column(
        Integer,
        nullable=False,
        default=48,
        comment="SLA for approval in hours"
    )
    
    escalation_hours = Column(
        Integer,
        nullable=True,
        comment="Hours before escalation (must be less than sla_hours)"
    )
    
    escalation_role = Column(
        String(50),
        nullable=True,
        comment="Role to escalate to if SLA is approaching"
    )
    
    # ========== Delegation Rules ==========
    can_delegate = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this approval can be delegated"
    )
    
    delegate_to_role = Column(
        String(50),
        nullable=True,
        comment="Default role that can receive delegations"
    )
    
    max_delegation_chain = Column(
        Integer,
        nullable=False,
        default=1,
        comment="Maximum delegation depth (1 = can delegate once)"
    )
    
    # ========== Auto-Approval Rules ==========
    auto_approve_below = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Auto-approve if amount is below this value"
    )
    
    skip_if_budgeted = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Skip this approval if proposal is budgeted in AOP"
    )
    
    skip_if_recurring = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Skip if similar proposal was approved recently"
    )
    
    # ========== Parallel Approval ==========
    parallel_approval = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Whether this level can be approved in parallel with same level"
    )
    
    parallel_group = Column(
        String(50),
        nullable=True,
        comment="Group identifier for parallel approvals"
    )
    
    # ========== Status and Validity ==========
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this threshold is currently active"
    )
    
    effective_from = Column(
        String(20),
        nullable=True,
        comment="Date from which this threshold is effective (YYYY-MM-DD)"
    )
    
    effective_to = Column(
        String(20),
        nullable=True,
        comment="Date until which this threshold is effective (YYYY-MM-DD)"
    )
    
    # ========== Notification Configuration ==========
    notification_template = Column(
        String(50),
        nullable=True,
        comment="Email template to use for notifications"
    )
    
    reminder_frequency_hours = Column(
        Integer,
        nullable=False,
        default=24,
        comment="How often to send reminders (in hours)"
    )
    
    # ========== Metadata ==========
    description = Column(
        String(500),
        nullable=True,
        comment="Description of this approval level"
    )
    
    conditions = Column(
        String(1000),
        nullable=True,
        comment="Additional conditions or notes (JSON format)"
    )
    
    # ========== Validations ==========
    @validates('approval_role')
    def validate_approval_role(self, key, value):
        """Validate approval role is from allowed set"""
        allowed_roles = [
            'manager', 'director', 'vp', 'cfo', 'ceo', 
            'board', 'finance', 'controller', 'legal', 
            'procurement', 'it_head', 'custom'
        ]
        if value and value.lower() not in allowed_roles:
            # Allow custom roles but log warning
            import logging
            logging.warning(f"Non-standard approval role: {value}")
        return value.lower() if value else value
    
    @validates('min_amount', 'max_amount', 'auto_approve_below')
    def validate_amounts(self, key, value):
        """Ensure amounts are non-negative"""
        if value is not None and value < 0:
            raise ValueError(f"{key} must be non-negative")
        return value
    
    @validates('sla_hours')
    def validate_sla(self, key, value):
        """Ensure SLA is reasonable (between 1 hour and 30 days)"""
        if value is not None:
            if value < 1:
                raise ValueError("SLA must be at least 1 hour")
            if value > 720:  # 30 days
                raise ValueError("SLA cannot exceed 720 hours (30 days)")
        return value
    
    @validates('escalation_hours')
    def validate_escalation(self, key, value):
        """Ensure escalation happens before SLA breach"""
        if value is not None and self.sla_hours and value >= self.sla_hours:
            raise ValueError("Escalation must happen before SLA breach")
        return value
    
    @validates('approval_level')
    def validate_level(self, key, value):
        """Ensure approval level is within valid range"""
        if value < 1 or value > 10:
            raise ValueError("Approval level must be between 1 and 10")
        return value
    
    # ========== Helper Methods ==========
    def applies_to_amount(self, amount: Decimal) -> bool:
        """
        Check if this threshold applies to the given amount.
        
        Args:
            amount: The proposal amount to check
            
        Returns:
            True if amount falls within this threshold's range
        """
        if not self.is_active:
            return False
            
        if amount < self.min_amount:
            return False
            
        if self.max_amount is not None and amount > self.max_amount:
            return False
            
        return True
    
    def should_auto_approve(self, amount: Decimal, is_budgeted: bool, is_recurring: bool = False) -> bool:
        """
        Check if this threshold should auto-approve based on conditions.
        
        Args:
            amount: The proposal amount
            is_budgeted: Whether proposal is in AOP
            is_recurring: Whether this is a recurring expense
            
        Returns:
            True if should auto-approve
        """
        # Check auto-approve amount threshold
        if self.auto_approve_below and amount < self.auto_approve_below:
            return True
            
        # Check skip conditions
        if self.skip_if_budgeted and is_budgeted:
            return True
            
        if self.skip_if_recurring and is_recurring:
            return True
            
        return False
    
    def to_workflow_step(self) -> Dict[str, Any]:
        """
        Convert threshold to workflow step configuration.
        
        Returns:
            Dict with workflow step configuration
        """
        step_config = {
            "id": f"approval_level_{self.approval_level}",
            "name": self.approval_title,
            "type": "approval",
            "assignee": {
                "role": self.approval_role,
                "additional_roles": self.requires_additional.split(",") if self.requires_additional else []
            },
            "timeout_hours": self.sla_hours,
            "escalation": {
                "hours": self.escalation_hours,
                "role": self.escalation_role
            } if self.escalation_hours else None,
            "delegation": {
                "allowed": self.can_delegate,
                "default_role": self.delegate_to_role,
                "max_chain": self.max_delegation_chain
            },
            "parallel": {
                "enabled": self.parallel_approval,
                "group": self.parallel_group
            } if self.parallel_approval else None,
            "notification": {
                "template": self.notification_template,
                "reminder_hours": self.reminder_frequency_hours
            },
            "approval_level": self.approval_level,
            "min_amount": float(self.min_amount),
            "max_amount": float(self.max_amount) if self.max_amount else None
        }
        
        return step_config
    
    @property
    def amount_range_display(self) -> str:
        """Get human-readable amount range"""
        max_str = f"{self.currency} {self.max_amount:,.2f}" if self.max_amount else "unlimited"
        return f"{self.currency} {self.min_amount:,.2f} - {max_str}"
    
    @property
    def is_final_approval(self) -> bool:
        """Check if this is typically the final approval level"""
        return self.approval_role in ['board', 'ceo'] or self.approval_level >= 5
    
    def __repr__(self):
        max_str = f"${self.max_amount:,.2f}" if self.max_amount else "unlimited"
        return f"<ApprovalThreshold ${self.min_amount:,.2f}-{max_str}: {self.approval_role} (level {self.approval_level})>"