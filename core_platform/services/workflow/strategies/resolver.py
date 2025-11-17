"""
Approval Chain Strategy Resolver

Factory for resolving and instantiating approval chain strategies.
Follows Factory pattern for strategy instantiation.
"""

from typing import Dict, Type

from .base import ApprovalChainStrategy
from .approval_matrix_strategy import ApprovalMatrixStrategy


class ApprovalChainStrategyResolver:
    """
    Factory for resolving approval chain strategies by name.

    Maintains registry of available strategies and instantiates them on demand.

    Example:
        resolver = ApprovalChainStrategyResolver()

        # Resolve strategy by name
        strategy = resolver.resolve('approval_matrix')
        # Returns: ApprovalMatrixStrategy instance

        # Register custom strategy
        resolver.register('custom_approval', CustomApprovalStrategy)
    """

    def __init__(self):
        """Initialize resolver with built-in strategies."""
        self._registry: Dict[str, Type[ApprovalChainStrategy]] = {}

        # Register built-in strategies
        self.register('approval_matrix', ApprovalMatrixStrategy)

    def register(
        self,
        strategy_name: str,
        strategy_class: Type[ApprovalChainStrategy]
    ) -> None:
        """
        Register a strategy class.

        Args:
            strategy_name: Strategy identifier (must match step config 'strategy' field)
            strategy_class: Strategy class (must inherit from ApprovalChainStrategy)

        Raises:
            TypeError: If strategy_class doesn't inherit from ApprovalChainStrategy
        """
        if not issubclass(strategy_class, ApprovalChainStrategy):
            raise TypeError(
                f"{strategy_class} must inherit from ApprovalChainStrategy"
            )

        self._registry[strategy_name] = strategy_class

    def resolve(self, strategy_name: str) -> ApprovalChainStrategy:
        """
        Resolve and instantiate strategy by name.

        Args:
            strategy_name: Strategy identifier (e.g., 'dop_matrix', 'multi_hod')

        Returns:
            Instantiated strategy

        Raises:
            ValueError: If strategy not found in registry
        """
        if strategy_name not in self._registry:
            raise ValueError(
                f"Unknown approval chain strategy: '{strategy_name}'. "
                f"Available strategies: {list(self._registry.keys())}"
            )

        strategy_class = self._registry[strategy_name]
        return strategy_class()

    def get_available_strategies(self) -> list:
        """
        Get list of registered strategy names.

        Returns:
            List of strategy names
        """
        return list(self._registry.keys())

    def is_registered(self, strategy_name: str) -> bool:
        """
        Check if a strategy is registered.

        Args:
            strategy_name: Strategy identifier

        Returns:
            True if strategy is registered
        """
        return strategy_name in self._registry


# Global singleton instance
_global_resolver: ApprovalChainStrategyResolver = None


def get_strategy_resolver() -> ApprovalChainStrategyResolver:
    """
    Get the global strategy resolver instance.

    Returns:
        Global ApprovalChainStrategyResolver singleton

    Example:
        from core_platform.services.workflow.strategies import get_strategy_resolver

        resolver = get_strategy_resolver()
        strategy = resolver.resolve('approval_matrix')
    """
    global _global_resolver

    if _global_resolver is None:
        _global_resolver = ApprovalChainStrategyResolver()

    return _global_resolver
