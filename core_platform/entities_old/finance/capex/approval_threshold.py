"""
Approval Threshold Entity for MVP

Simple threshold-based approval routing for CapEx proposals.
Replaces complex rule engine with straightforward amount-based approvals.
"""

from decimal import Decimal
from sqlalchemy import Column, String, DECIMAL, Integer, Boolean, Index, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import validates

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import WorkspaceEntityMixin


class ApprovalThreshold(BaseEntity, WorkspaceEntityMixin):
    """
    Simple threshold-based approval configuration for CapEx proposals.
    
    Each workspace (department) can define approval thresholds that determine
    which roles need to approve proposals based on amount ranges.
    
    Example:
    - $0 - $10,000: Manager approval
    - $10,001 - $50,000: Director approval  
    - $50,001 - $100,000: VP approval
    - $100,001 - $500,000: CFO approval
    - $500,001+: Board approval
    """
    
    __tablename__ = "approval_thresholds"
    __table_args__ = (
        # Ensure no overlapping ranges within same workspace
        UniqueConstraint("workspace_id", "min_amount", "max_amount", name="uq_threshold_range"),
        # Ensure approval_level is unique per workspace (no duplicate levels)
        UniqueConstraint("workspace_id", "approval_level", name="uq_threshold_level"),
        # Ensure valid amount range
        CheckConstraint("min_amount <= max_amount", name="check_valid_range"),
        CheckConstraint("min_amount >= 0", name="check_positive_amounts"),
        CheckConstraint("approval_level > 0 AND approval_level <= 10", name="check_approval_level"),
        Index("ix_threshold_workspace_amount", "workspace_id", "min_amount", "max_amount"),
        Index("ix_threshold_active", "is_active"),
    )
    
    # Amount Range (in base currency)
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
    
    # Approval Configuration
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
    
    # SLA Configuration
    sla_hours = Column(
        Integer,
        nullable=False,
        default=48,
        comment="SLA for approval in hours"
    )
    
    # Delegation
    can_delegate = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this approval can be delegated"
    )
    
    # Skip Conditions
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
    
    # Status
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this threshold is currently active"
    )
    
    # Notification Template
    notification_template = Column(
        String(50),
        nullable=True,
        comment="Email template to use for notifications"
    )
    
    @validates('approval_role')
    def validate_approval_role(self, key, value):
        """Validate approval role is from allowed set"""
        allowed_roles = ['manager', 'director', 'vp', 'cfo', 'ceo', 'board', 'finance', 'controller']
        if value and value.lower() not in allowed_roles:
            raise ValueError(f"Invalid approval role: {value}. Must be one of {allowed_roles}")
        return value.lower() if value else value
    
    @validates('min_amount', 'max_amount')
    def validate_amounts(self, key, value):
        """Ensure amounts are non-negative"""
        if value is not None and value < 0:
            raise ValueError(f"{key} must be non-negative")
        return value
    
    @validates('sla_hours')
    def validate_sla(self, key, value):
        """Ensure SLA is reasonable"""
        if value is not None:
            if value < 1:
                raise ValueError("SLA must be at least 1 hour")
            if value > 720:  # 30 days
                raise ValueError("SLA cannot exceed 720 hours (30 days)")
        return value
    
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
    
    def should_auto_approve(self, amount: Decimal, is_budgeted: bool) -> bool:
        """
        Check if this threshold should auto-approve.
        
        Args:
            amount: The proposal amount
            is_budgeted: Whether proposal is in AOP
            
        Returns:
            True if should auto-approve
        """
        if self.auto_approve_below and amount < self.auto_approve_below:
            return True
            
        if self.skip_if_budgeted and is_budgeted:
            return True
            
        return False
    
    def to_workflow_step(self) -> dict:
        """
        Convert threshold to workflow step configuration.
        
        Returns:
            Dict with workflow step configuration
        """
        return {
            "id": f"approval_level_{self.approval_level}",
            "name": self.approval_title,
            "type": "approval",
            "assignee": {
                "role": self.approval_role
            },
            "timeout_hours": self.sla_hours,
            "can_delegate": self.can_delegate,
            "notification_template": self.notification_template,
            "approval_level": self.approval_level,
            "min_amount": float(self.min_amount),
            "max_amount": float(self.max_amount) if self.max_amount else None
        }
    
    def __repr__(self):
        max_str = f"${self.max_amount:,.2f}" if self.max_amount else "unlimited"
        return f"<ApprovalThreshold ${self.min_amount:,.2f}-{max_str}: {self.approval_role} (level {self.approval_level})>"