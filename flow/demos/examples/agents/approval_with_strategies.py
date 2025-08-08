"""
Approval agent with strategy pattern for different approval types.

This module provides approval agents that can handle:
- Automatic approvals based on rules and thresholds
- Manual approvals requiring human intervention
- Hybrid approvals that combine both approaches
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from abc import ABC, abstractmethod
from enum import Enum
import logging

from flow.agents.base import BaseStepAgent, StepConfig, StepResult, ExecutionContext, StepStatus
from flow.core.registry import register_agent

logger = logging.getLogger(__name__)


# ============================================================================
# Base Strategy Classes
# ============================================================================

class ApprovalType(Enum):
    """Types of approval strategies."""
    AUTO = "auto"
    MANUAL = "manual"
    HYBRID = "hybrid"


class ApprovalStrategy(ABC):
    """Abstract base class for approval strategies."""
    
    def __init__(self):
        self.logger = logger
    
    @abstractmethod
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """Execute the approval strategy."""
        pass
    
    @abstractmethod
    def can_handle(self, config: StepConfig) -> bool:
        """Check if this strategy can handle the given configuration."""
        pass
    
    def validate_config(self, config: StepConfig) -> Optional[str]:
        """Validate configuration for this strategy."""
        return None
    
    def _create_approval_context(
        self,
        amount: float,
        currency: str,
        **kwargs
    ) -> Dict[str, Any]:
        """Create standard approval context."""
        return {
            "amount": amount,
            "currency": currency,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **kwargs
        }


# ============================================================================
# Auto Approval Strategy
# ============================================================================

class AutoApprovalStrategy(ApprovalStrategy):
    """
    Handles automatic approvals based on configurable rules and thresholds.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """Execute auto-approval logic."""
        threshold = config.inputs.get("auto_threshold", float('inf'))
        rules = config.inputs.get("auto_rules", {})
        risk_threshold = config.inputs.get("risk_threshold", 1.0)
        
        # Check amount threshold
        if not self._check_amount_threshold(amount, threshold):
            self.logger.info(f"Amount {currency} {amount:,.2f} exceeds threshold {threshold}")
            return self._create_rejection_result(
                config.id, amount, currency,
                "Amount exceeds auto-approval threshold"
            )
        
        # Check category rules
        if not self._check_category_rules(context, rules):
            self.logger.info("Category rules not satisfied")
            return self._create_rejection_result(
                config.id, amount, currency,
                "Category rules not satisfied"
            )
        
        # Check risk score
        risk_score = await self._calculate_risk_score(context, amount)
        if risk_score > risk_threshold:
            self.logger.info(f"Risk score {risk_score:.2f} exceeds threshold {risk_threshold}")
            return self._create_rejection_result(
                config.id, amount, currency,
                f"Risk score too high: {risk_score:.2f}"
            )
        
        # Auto-approve
        self.logger.info(f"Auto-approving amount {currency} {amount:,.2f}")
        
        return StepResult.success(
            config.id,
            self._create_approval_context(
                amount=amount,
                currency=currency,
                approved=True,
                approver="system_auto",
                approval_type="automatic",
                reason=f"Auto-approved: within threshold ({amount/threshold*100:.1f}% of limit)",
                risk_score=risk_score
            )
        )
    
    def can_handle(self, config: StepConfig) -> bool:
        """Check if this strategy can handle auto-approval."""
        return (
            config.inputs.get("auto_approve", False) or
            config.inputs.get("auto_threshold") is not None or
            config.inputs.get("approval_type") == "auto"
        )
    
    def validate_config(self, config: StepConfig) -> Optional[str]:
        """Validate auto-approval configuration."""
        if config.inputs.get("auto_approve", False):
            threshold = config.inputs.get("auto_threshold")
            if threshold is None:
                return "auto_threshold must be specified when auto_approve is enabled"
            if not isinstance(threshold, (int, float)) or threshold <= 0:
                return "auto_threshold must be a positive number"
        return None
    
    def _check_amount_threshold(self, amount: float, threshold: float) -> bool:
        """Check if amount is within threshold."""
        return amount <= threshold
    
    def _check_category_rules(self, context: ExecutionContext, rules: Dict[str, Any]) -> bool:
        """Check category-based approval rules."""
        if not rules:
            return True
        
        # Check department
        allowed_departments = rules.get("allowed_departments", [])
        if allowed_departments:
            department = context.get("department")
            if department not in allowed_departments:
                return False
        
        # Check category
        allowed_categories = rules.get("allowed_categories", [])
        if allowed_categories:
            category = context.get("category")
            if category not in allowed_categories:
                return False
        
        # Check blocked vendors
        blocked_vendors = rules.get("blocked_vendors", [])
        if blocked_vendors:
            vendor = context.get("vendor")
            if vendor in blocked_vendors:
                return False
        
        # Check required fields
        if rules.get("require_budget_code") and not context.get("budget_code"):
            return False
        
        return True
    
    async def _calculate_risk_score(self, context: ExecutionContext, amount: float) -> float:
        """Calculate risk score (0-1)."""
        risk_score = 0.0
        
        # Amount-based risk
        if amount > 100000:
            risk_score += min(0.4, (amount - 100000) / 1000000 * 0.4)
        
        # New vendor risk
        if context.get("is_new_vendor"):
            risk_score += 0.2
        
        # Urgency risk
        if context.get("is_urgent"):
            risk_score += 0.1
        
        # Missing documentation
        if not context.get("has_documentation"):
            risk_score += 0.1
        
        return min(1.0, risk_score)
    
    def _create_rejection_result(
        self,
        step_id: str,
        amount: float,
        currency: str,
        reason: str
    ) -> StepResult:
        """Create a rejection result for failed auto-approval."""
        return StepResult(
            step_id=step_id,
            status=StepStatus.PENDING,
            outputs=self._create_approval_context(
                amount=amount,
                currency=currency,
                approved=False,
                approval_type="manual_required",
                auto_approval_failed=True,
                failure_reason=reason,
                message="Auto-approval criteria not met, manual approval required"
            )
        )


# ============================================================================
# Manual Approval Strategy
# ============================================================================

class ManualApprovalStrategy(ApprovalStrategy):
    """
    Handles manual approvals that require human intervention.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """Execute manual approval logic."""
        approver = config.inputs.get("approver", "manager")
        approvers = config.inputs.get("approvers", [approver])
        timeout_hours = config.inputs.get("timeout_hours", 24)
        escalation_path = config.inputs.get("escalation_path", [])
        
        # Check for existing approval
        existing_approval_id = context.get("approval_request_id")
        if existing_approval_id:
            return await self._check_existing_approval(
                config, existing_approval_id, amount, currency
            )
        
        # Create approval request
        approval_request_id = str(uuid4())
        
        self.logger.info(
            f"Created manual approval request {approval_request_id}",
            extra={
                "step_id": config.id,
                "approver": approver,
                "amount": amount,
                "currency": currency
            }
        )
        
        # Return PENDING status to pause workflow
        return StepResult(
            step_id=config.id,
            status=StepStatus.PENDING,
            outputs=self._create_approval_context(
                amount=amount,
                currency=currency,
                approval_request_id=approval_request_id,
                approver=approver,
                approvers=approvers,
                approval_type="manual",
                status="pending_approval",
                timeout_at=(datetime.now(timezone.utc) + timedelta(hours=timeout_hours)).isoformat(),
                escalation_path=escalation_path,
                message=f"Awaiting approval from {approver}"
            )
        )
    
    def can_handle(self, config: StepConfig) -> bool:
        """Check if this strategy can handle manual approval."""
        return (
            not config.inputs.get("auto_approve", False) or
            config.inputs.get("approver") is not None or
            config.inputs.get("approval_type") == "manual"
        )
    
    def validate_config(self, config: StepConfig) -> Optional[str]:
        """Validate manual approval configuration."""
        if not config.inputs.get("approver") and not config.inputs.get("approvers"):
            return "Either 'approver' or 'approvers' must be specified for manual approval"
        return None
    
    async def _check_existing_approval(
        self,
        config: StepConfig,
        approval_request_id: str,
        amount: float,
        currency: str
    ) -> StepResult:
        """Check status of existing approval request."""
        # In MVP, return pending status
        # In production, this would check database
        return StepResult(
            step_id=config.id,
            status=StepStatus.PENDING,
            outputs={
                "approval_request_id": approval_request_id,
                "status": "still_pending",
                "message": "Awaiting approval decision"
            }
        )


# ============================================================================
# Hybrid Approval Strategy
# ============================================================================

class HybridApprovalStrategy(ApprovalStrategy):
    """
    Hybrid approval that tries auto-approval first, then falls back to manual.
    """
    
    def __init__(self):
        super().__init__()
        self.auto_strategy = AutoApprovalStrategy()
        self.manual_strategy = ManualApprovalStrategy()
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """Execute hybrid approval logic."""
        # Try auto-approval first
        if self._should_try_auto(config, amount):
            result = await self.auto_strategy.execute(config, context, amount, currency)
            
            # If auto-approval succeeded, return it
            if result.status == StepStatus.SUCCESS:
                return result
            
            # Fallback to manual if configured
            if config.inputs.get("fallback_to_manual", True):
                self.logger.info("Auto-approval failed, falling back to manual")
                return await self.manual_strategy.execute(config, context, amount, currency)
            
            return result
        
        # Direct to manual approval
        return await self.manual_strategy.execute(config, context, amount, currency)
    
    def can_handle(self, config: StepConfig) -> bool:
        """Hybrid can handle any approval configuration."""
        return (
            config.inputs.get("approval_type") == "hybrid" or
            (config.inputs.get("auto_approve") and config.inputs.get("approver"))
        )
    
    def _should_try_auto(self, config: StepConfig, amount: float) -> bool:
        """Determine if auto-approval should be attempted."""
        if not config.inputs.get("auto_approve", False):
            return False
        
        max_auto = config.inputs.get("max_auto_amount", float('inf'))
        return amount <= max_auto


# ============================================================================
# Main Approval Agent
# ============================================================================

@register_agent("approval")
class ApprovalAgent(BaseStepAgent):
    """
    Main approval agent that delegates to appropriate approval strategies.
    
    Supports three modes:
    - Auto: Automatic approval based on rules
    - Manual: Requires human approval
    - Hybrid: Tries auto first, falls back to manual
    """
    
    def __init__(self, name: str = None):
        super().__init__(name)
        self._strategies = {
            ApprovalType.AUTO: AutoApprovalStrategy(),
            ApprovalType.MANUAL: ManualApprovalStrategy(),
            ApprovalType.HYBRID: HybridApprovalStrategy()
        }
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """Execute approval logic by delegating to appropriate strategy."""
        # Extract amount and currency
        amount = self._get_amount(context)
        currency = context.get("currency", "INR")
        
        # Validate inputs
        validation_error = await self.validate_inputs(config, context)
        if validation_error:
            return StepResult.error(config.id, validation_error)
        
        # Determine approval type
        approval_type = self._determine_approval_type(config, amount)
        
        self.logger.info(
            f"Processing approval using {approval_type.value} strategy",
            extra={
                "step_id": config.id,
                "amount": amount,
                "currency": currency
            }
        )
        
        # Execute strategy
        strategy = self._strategies.get(approval_type)
        if not strategy:
            return StepResult.error(
                config.id,
                f"No strategy available for approval type: {approval_type.value}"
            )
        
        try:
            return await strategy.execute(config, context, amount, currency)
        except Exception as e:
            self.logger.error(f"Error executing approval strategy: {str(e)}")
            return StepResult.error(config.id, f"Approval processing failed: {str(e)}")
    
    async def validate_inputs(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> Optional[str]:
        """Validate approval inputs."""
        amount = self._get_amount(context)
        if amount is None:
            return "No amount found in context for approval"
        if amount < 0:
            return "Amount cannot be negative"
        
        # Validate strategy config
        approval_type = self._determine_approval_type(config, amount)
        strategy = self._strategies.get(approval_type)
        if strategy:
            return strategy.validate_config(config)
        
        return None
    
    def _determine_approval_type(self, config: StepConfig, amount: float) -> ApprovalType:
        """Determine which approval type to use."""
        # Check for explicit type
        explicit_type = config.inputs.get("approval_type")
        if explicit_type:
            try:
                return ApprovalType(explicit_type)
            except ValueError:
                pass
        
        # Check configuration
        has_auto = config.inputs.get("auto_approve", False) or config.inputs.get("auto_threshold")
        has_manual = config.inputs.get("approver") or config.inputs.get("approvers")
        
        if has_auto and has_manual:
            return ApprovalType.HYBRID
        elif has_auto:
            return ApprovalType.AUTO
        else:
            return ApprovalType.MANUAL
    
    def _get_amount(self, context: ExecutionContext) -> Optional[float]:
        """Extract amount from context."""
        for field in ["amount", "budget_requested", "total_amount", "cost"]:
            amount = context.get(field)
            if amount is not None:
                try:
                    return float(amount)
                except (TypeError, ValueError):
                    continue
        return None