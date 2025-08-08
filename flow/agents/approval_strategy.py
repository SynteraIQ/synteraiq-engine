"""
Base approval strategy interface and implementations.

This module defines the strategy pattern for different approval types.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from enum import Enum
import logging

from flow.agents.base import StepConfig, StepResult, ExecutionContext, StepStatus

logger = logging.getLogger(__name__)


class ApprovalType(Enum):
    """Types of approval strategies."""
    AUTO = "auto"
    MANUAL = "manual"
    HYBRID = "hybrid"  # Can be auto or manual based on conditions
    SCHEDULED = "scheduled"  # Approves at scheduled time
    MULTI_LEVEL = "multi_level"  # Requires multiple approvals


class ApprovalStrategy(ABC):
    """
    Abstract base class for approval strategies.
    
    Each strategy implements its own logic for handling approvals.
    """
    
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
        """
        Execute the approval strategy.
        
        Args:
            config: Step configuration
            context: Execution context
            amount: Amount requiring approval
            currency: Currency of the amount
            
        Returns:
            StepResult with approval decision or pending status
        """
        pass
    
    @abstractmethod
    def can_handle(self, config: StepConfig) -> bool:
        """
        Check if this strategy can handle the given configuration.
        
        Args:
            config: Step configuration
            
        Returns:
            True if this strategy can handle the config
        """
        pass
    
    def validate_config(self, config: StepConfig) -> Optional[str]:
        """
        Validate configuration for this strategy.
        
        Args:
            config: Step configuration
            
        Returns:
            Error message if validation fails, None otherwise
        """
        return None
    
    def _create_approval_context(
        self,
        amount: float,
        currency: str,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Create standard approval context.
        
        Args:
            amount: Approved amount
            currency: Currency
            **kwargs: Additional context fields
            
        Returns:
            Approval context dictionary
        """
        return {
            "amount": amount,
            "currency": currency,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **kwargs
        }