"""
Refactored approval agent that delegates to specific approval strategies.

This is the main entry point that determines which approval strategy to use.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone

from flow.agents.base import BaseStepAgent, StepConfig, StepResult, ExecutionContext, StepStatus
from flow.agents.approval_strategy import ApprovalStrategy, ApprovalType
from flow.agents.auto_approval_agent import AutoApprovalAgent
from flow.agents.manual_approval_agent import ManualApprovalAgent
from flow.core.registry import register_agent


class HybridApprovalAgent(ApprovalStrategy):
    """
    Hybrid approval agent that can switch between auto and manual based on conditions.
    
    This allows for complex approval logic where some requests can be auto-approved
    while others require manual approval.
    """
    
    def __init__(self, auto_agent: AutoApprovalAgent, manual_agent: ManualApprovalAgent):
        super().__init__()
        self.auto_agent = auto_agent
        self.manual_agent = manual_agent
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """
        Execute hybrid approval logic.
        
        First attempts auto-approval, falls back to manual if criteria not met.
        """
        # Try auto-approval first if enabled
        if self._should_try_auto(config, amount):
            result = await self.auto_agent.execute(config, context, amount, currency)
            
            # If auto-approval succeeded, return it
            if result.status == StepStatus.SUCCESS:
                return result
            
            # If auto-approval failed but we should fallback to manual
            if config.inputs.get("fallback_to_manual", True):
                self.logger.info(
                    "Auto-approval criteria not met, falling back to manual approval"
                )
                return await self.manual_agent.execute(config, context, amount, currency)
            
            # No fallback, return the auto-approval failure
            return result
        
        # Direct to manual approval
        return await self.manual_agent.execute(config, context, amount, currency)
    
    def can_handle(self, config: StepConfig) -> bool:
        """Hybrid can handle any approval configuration."""
        return (
            config.inputs.get("approval_type") == "hybrid" or
            (config.inputs.get("auto_approve") and config.inputs.get("approver"))
        )
    
    def _should_try_auto(self, config: StepConfig, amount: float) -> bool:
        """Determine if auto-approval should be attempted."""
        # Check if auto-approval is enabled
        if not config.inputs.get("auto_approve", False):
            return False
        
        # Check if amount is within auto-approval range
        max_auto = config.inputs.get("max_auto_amount", float('inf'))
        if amount > max_auto:
            return False
        
        return True


@register_agent("approval_v2")
class ApprovalAgentV2(BaseStepAgent):
    """
    Main approval agent that delegates to appropriate approval strategies.
    
    This agent:
    1. Analyzes the configuration to determine approval type
    2. Selects the appropriate strategy (auto, manual, or hybrid)
    3. Delegates execution to the selected strategy
    4. Handles validation and error cases
    """
    
    def __init__(self, name: str = None):
        super().__init__(name)
        self._strategies: Dict[ApprovalType, ApprovalStrategy] = {}
        self._initialize_strategies()
    
    def _initialize_strategies(self):
        """Initialize available approval strategies."""
        # Create strategy instances
        auto_agent = AutoApprovalAgent()
        manual_agent = ManualApprovalAgent()
        hybrid_agent = HybridApprovalAgent(auto_agent, manual_agent)
        
        # Register strategies
        self._strategies[ApprovalType.AUTO] = auto_agent
        self._strategies[ApprovalType.MANUAL] = manual_agent
        self._strategies[ApprovalType.HYBRID] = hybrid_agent
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute approval logic by delegating to appropriate strategy.
        """
        # Extract amount and currency from context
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
                "currency": currency,
                "approval_type": approval_type.value
            }
        )
        
        # Get and execute appropriate strategy
        strategy = self._strategies.get(approval_type)
        if not strategy:
            return StepResult.error(
                config.id,
                f"No strategy available for approval type: {approval_type.value}"
            )
        
        try:
            return await strategy.execute(config, context, amount, currency)
        except Exception as e:
            self.logger.error(
                f"Error executing approval strategy: {str(e)}",
                extra={"step_id": config.id, "approval_type": approval_type.value}
            )
            return StepResult.error(
                config.id,
                f"Approval processing failed: {str(e)}"
            )
    
    async def validate_inputs(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> Optional[str]:
        """
        Validate approval inputs.
        """
        # Check for amount in context
        amount = self._get_amount(context)
        if amount is None:
            return "No amount found in context for approval"
        
        if amount < 0:
            return "Amount cannot be negative"
        
        # Determine which strategy will be used and validate its config
        approval_type = self._determine_approval_type(config, amount)
        strategy = self._strategies.get(approval_type)
        
        if strategy:
            return strategy.validate_config(config)
        
        return None
    
    def _determine_approval_type(self, config: StepConfig, amount: float) -> ApprovalType:
        """
        Determine which approval type to use based on configuration.
        
        Priority order:
        1. Explicit approval_type in config
        2. Hybrid if both auto and manual are configured
        3. Auto if auto_approve is true and threshold is met
        4. Manual as default
        """
        # Check for explicit type
        explicit_type = config.inputs.get("approval_type")
        if explicit_type:
            try:
                return ApprovalType(explicit_type)
            except ValueError:
                self.logger.warning(f"Invalid approval_type: {explicit_type}, falling back to detection")
        
        # Check for hybrid conditions
        has_auto = (
            config.inputs.get("auto_approve", False) or
            config.inputs.get("auto_threshold") is not None
        )
        has_manual = (
            config.inputs.get("approver") is not None or
            config.inputs.get("approvers") is not None
        )
        
        if has_auto and has_manual:
            return ApprovalType.HYBRID
        elif has_auto:
            return ApprovalType.AUTO
        else:
            return ApprovalType.MANUAL
    
    def _get_amount(self, context: ExecutionContext) -> Optional[float]:
        """Extract amount from context."""
        # Try multiple possible field names
        amount_fields = ["amount", "budget_requested", "total_amount", "cost"]
        
        for field in amount_fields:
            amount = context.get(field)
            if amount is not None:
                try:
                    return float(amount)
                except (TypeError, ValueError):
                    continue
        
        return None


class ApprovalStrategyFactory:
    """
    Factory for creating approval strategies based on configuration.
    
    This allows for dynamic strategy creation and customization.
    """
    
    @staticmethod
    def create_strategy(
        approval_type: ApprovalType,
        config: Optional[Dict[str, Any]] = None
    ) -> ApprovalStrategy:
        """
        Create an approval strategy instance.
        
        Args:
            approval_type: Type of approval strategy
            config: Optional configuration for the strategy
            
        Returns:
            ApprovalStrategy instance
        """
        if approval_type == ApprovalType.AUTO:
            return AutoApprovalAgent()
        elif approval_type == ApprovalType.MANUAL:
            # Could pass repository or other dependencies
            return ManualApprovalAgent()
        elif approval_type == ApprovalType.HYBRID:
            auto = AutoApprovalAgent()
            manual = ManualApprovalAgent()
            return HybridApprovalAgent(auto, manual)
        else:
            raise ValueError(f"Unknown approval type: {approval_type}")
    
    @staticmethod
    def create_from_config(config: StepConfig) -> ApprovalStrategy:
        """
        Create an approval strategy from step configuration.
        
        Args:
            config: Step configuration
            
        Returns:
            ApprovalStrategy instance
        """
        # Determine type from config
        approval_type_str = config.inputs.get("approval_type", "manual")
        try:
            approval_type = ApprovalType(approval_type_str)
        except ValueError:
            # Default to manual for unknown types
            approval_type = ApprovalType.MANUAL
        
        return ApprovalStrategyFactory.create_strategy(approval_type, config.inputs)