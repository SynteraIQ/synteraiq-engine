"""
Approval Chain Strategies

Strategy pattern for expanding approval_chain composite steps into concrete approval steps.

Supported strategies:
- ApprovalMatrixStrategy: Entity-aware approval chain based on approval matrix configuration
  Supports resolver types: requesting_department, donor_departments, account
  Supports parallel execution, conditional approvals, and multi-entity approvals
"""

from .base import ApprovalChainStrategy, StrategyContext
from .approval_matrix_strategy import ApprovalMatrixStrategy
from .resolver import ApprovalChainStrategyResolver, get_strategy_resolver

__all__ = [
    "ApprovalChainStrategy",
    "StrategyContext",
    "ApprovalMatrixStrategy",
    "ApprovalChainStrategyResolver",
    "get_strategy_resolver",
]
