"""
Auto-approval agent for handling automatic approvals based on rules.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from decimal import Decimal

from flow.agents.base import StepConfig, StepResult, ExecutionContext, StepStatus
from flow.agents.approval_strategy import ApprovalStrategy


class AutoApprovalAgent(ApprovalStrategy):
    """
    Handles automatic approvals based on configurable rules and thresholds.
    
    Features:
    - Amount-based thresholds
    - Department/category-based rules
    - Time-based approvals
    - Risk scoring
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """
        Execute auto-approval logic.
        
        Checks various rules and thresholds to determine if automatic
        approval is possible.
        """
        # Get auto-approval configuration
        threshold = config.inputs.get("auto_threshold", float('inf'))
        rules = config.inputs.get("auto_rules", {})
        risk_threshold = config.inputs.get("risk_threshold", 1.0)
        
        # Check if amount is within threshold
        if not self._check_amount_threshold(amount, threshold):
            self.logger.info(
                f"Amount {currency} {amount:,.2f} exceeds auto-approval threshold {threshold}"
            )
            return self._create_rejection_result(
                config.id,
                amount,
                currency,
                "Amount exceeds auto-approval threshold"
            )
        
        # Check department/category rules
        if not self._check_category_rules(context, rules):
            self.logger.info("Category rules not satisfied for auto-approval")
            return self._create_rejection_result(
                config.id,
                amount,
                currency,
                "Category rules not satisfied"
            )
        
        # Check risk score if applicable
        risk_score = await self._calculate_risk_score(context, amount)
        if risk_score > risk_threshold:
            self.logger.info(f"Risk score {risk_score:.2f} exceeds threshold {risk_threshold}")
            return self._create_rejection_result(
                config.id,
                amount,
                currency,
                f"Risk score too high: {risk_score:.2f}"
            )
        
        # Check time-based rules
        if not self._check_time_rules(config.inputs.get("time_rules", {})):
            self.logger.info("Time-based rules not satisfied")
            return self._create_rejection_result(
                config.id,
                amount,
                currency,
                "Outside approval time window"
            )
        
        # All checks passed - auto-approve
        self.logger.info(
            f"Auto-approving amount {currency} {amount:,.2f}",
            extra={
                "step_id": config.id,
                "risk_score": risk_score,
                "threshold": threshold
            }
        )
        
        return StepResult.success(
            config.id,
            self._create_approval_context(
                amount=amount,
                currency=currency,
                approved=True,
                approver="system_auto",
                approval_type="automatic",
                reason=self._generate_approval_reason(amount, threshold, risk_score),
                risk_score=risk_score,
                checks_passed={
                    "amount_threshold": True,
                    "category_rules": True,
                    "risk_assessment": True,
                    "time_rules": True
                }
            )
        )
    
    def can_handle(self, config: StepConfig) -> bool:
        """
        Check if this strategy can handle auto-approval.
        
        Returns True if:
        - auto_approve is explicitly True
        - auto_threshold is defined
        - approval_type is "auto"
        """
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
        
        # Validate risk threshold if specified
        risk_threshold = config.inputs.get("risk_threshold")
        if risk_threshold is not None:
            if not isinstance(risk_threshold, (int, float)) or not 0 <= risk_threshold <= 1:
                return "risk_threshold must be between 0 and 1"
        
        return None
    
    def _check_amount_threshold(self, amount: float, threshold: float) -> bool:
        """Check if amount is within auto-approval threshold."""
        return amount <= threshold
    
    def _check_category_rules(self, context: ExecutionContext, rules: Dict[str, Any]) -> bool:
        """
        Check category-based approval rules.
        
        Example rules:
        {
            "allowed_departments": ["IT", "HR"],
            "allowed_categories": ["software", "office_supplies"],
            "blocked_vendors": ["vendor_x"],
            "require_budget_code": true
        }
        """
        if not rules:
            return True  # No rules means everything is allowed
        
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
        if rules.get("require_budget_code"):
            if not context.get("budget_code"):
                return False
        
        return True
    
    def _check_time_rules(self, time_rules: Dict[str, Any]) -> bool:
        """
        Check time-based approval rules.
        
        Example rules:
        {
            "allowed_hours": [9, 17],  # 9 AM to 5 PM
            "allowed_days": [1, 2, 3, 4, 5],  # Monday to Friday
            "blocked_dates": ["2024-12-25", "2024-01-01"]
        }
        """
        if not time_rules:
            return True
        
        now = datetime.now(timezone.utc)
        
        # Check allowed hours
        allowed_hours = time_rules.get("allowed_hours")
        if allowed_hours and len(allowed_hours) == 2:
            current_hour = now.hour
            if not (allowed_hours[0] <= current_hour < allowed_hours[1]):
                return False
        
        # Check allowed days (1 = Monday, 7 = Sunday)
        allowed_days = time_rules.get("allowed_days", [])
        if allowed_days:
            current_day = now.isoweekday()
            if current_day not in allowed_days:
                return False
        
        # Check blocked dates
        blocked_dates = time_rules.get("blocked_dates", [])
        if blocked_dates:
            current_date = now.date().isoformat()
            if current_date in blocked_dates:
                return False
        
        return True
    
    async def _calculate_risk_score(self, context: ExecutionContext, amount: float) -> float:
        """
        Calculate risk score for the approval request.
        
        Returns a score between 0 (low risk) and 1 (high risk).
        """
        risk_score = 0.0
        factors = []
        
        # Amount-based risk (logarithmic scale)
        if amount > 100000:
            amount_risk = min(1.0, (amount - 100000) / 1000000)
            risk_score += amount_risk * 0.4
            factors.append(f"amount_risk={amount_risk:.2f}")
        
        # New vendor risk
        if context.get("is_new_vendor"):
            risk_score += 0.2
            factors.append("new_vendor=0.2")
        
        # Urgency risk
        if context.get("is_urgent"):
            risk_score += 0.1
            factors.append("urgency=0.1")
        
        # Department history risk (would check historical data in production)
        department = context.get("department")
        high_risk_departments = ["External", "Contractors"]
        if department in high_risk_departments:
            risk_score += 0.2
            factors.append(f"department_risk=0.2")
        
        # Missing documentation risk
        if not context.get("has_documentation"):
            risk_score += 0.1
            factors.append("no_docs=0.1")
        
        # Cap at 1.0
        risk_score = min(1.0, risk_score)
        
        self.logger.debug(f"Risk score calculation: {risk_score:.2f} (factors: {', '.join(factors)})")
        return risk_score
    
    def _generate_approval_reason(self, amount: float, threshold: float, risk_score: float) -> str:
        """Generate a descriptive approval reason."""
        reasons = []
        
        # Amount reason
        percent_of_threshold = (amount / threshold * 100) if threshold > 0 else 0
        reasons.append(f"Amount within threshold ({percent_of_threshold:.1f}% of limit)")
        
        # Risk reason
        if risk_score < 0.3:
            reasons.append("Low risk profile")
        elif risk_score < 0.6:
            reasons.append("Moderate risk acceptable")
        else:
            reasons.append("Risk within acceptable range")
        
        # Compliance reason
        reasons.append("All auto-approval rules satisfied")
        
        return "; ".join(reasons)
    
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
            status=StepStatus.PENDING,  # Falls back to manual approval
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