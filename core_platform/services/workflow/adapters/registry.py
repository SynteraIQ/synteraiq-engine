"""
Entity Adapter Registry

Factory for resolving entity adapters by entity type.
"""

from typing import Dict
from .base import EntityAdapter


class EntityAdapterRegistry:
    """
    Registry for entity adapters.

    Maintains mapping of entity_type -> adapter instance.
    Provides factory method to resolve adapters by entity type.

    Example:
        registry = get_adapter_registry()
        adapter = registry.get_adapter('CapExProposal')
        attributes = adapter.extract_attributes(entity)
    """

    def __init__(self):
        """Initialize registry with empty adapter map."""
        self._adapters: Dict[str, EntityAdapter] = {}

    def register(self, adapter: EntityAdapter) -> None:
        """
        Register an entity adapter.

        Args:
            adapter: EntityAdapter instance

        Raises:
            TypeError: If adapter doesn't inherit from EntityAdapter
        """
        if not isinstance(adapter, EntityAdapter):
            raise TypeError(
                f"{adapter} must be an instance of EntityAdapter"
            )

        self._adapters[adapter.entity_type] = adapter

    def get_adapter(self, entity_type: str) -> EntityAdapter:
        """
        Get adapter for entity type.

        Args:
            entity_type: Entity type name (e.g., 'CapExProposal')

        Returns:
            Registered adapter for entity type

        Raises:
            ValueError: If no adapter registered for entity type
        """
        if entity_type not in self._adapters:
            raise ValueError(
                f"No adapter registered for entity type: '{entity_type}'. "
                f"Available adapters: {list(self._adapters.keys())}"
            )

        return self._adapters[entity_type]

    def is_registered(self, entity_type: str) -> bool:
        """
        Check if adapter is registered for entity type.

        Args:
            entity_type: Entity type name

        Returns:
            True if adapter registered
        """
        return entity_type in self._adapters

    def get_registered_types(self) -> list:
        """
        Get list of registered entity types.

        Returns:
            List of entity type names
        """
        return list(self._adapters.keys())


# Global singleton registry
_global_registry: EntityAdapterRegistry = None


def get_adapter_registry() -> EntityAdapterRegistry:
    """
    Get global entity adapter registry singleton.

    Returns:
        Global EntityAdapterRegistry instance

    Example:
        from core_platform.services.workflow.adapters import get_adapter_registry

        registry = get_adapter_registry()
        adapter = registry.get_adapter('CapExProposal')
    """
    global _global_registry

    if _global_registry is None:
        _global_registry = EntityAdapterRegistry()
        _register_default_adapters(_global_registry)

    return _global_registry


def _register_default_adapters(registry: EntityAdapterRegistry) -> None:
    """
    Register default adapters on initialization.

    Args:
        registry: EntityAdapterRegistry to register adapters in
    """
    # Import and register adapters here to avoid circular imports
    from .capex_proposal_adapter import CapExProposalAdapter

    registry.register(CapExProposalAdapter())
