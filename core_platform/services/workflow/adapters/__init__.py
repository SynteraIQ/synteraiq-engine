"""
Entity Adapters

Adapters for extracting approval matrix attributes from domain entities.
Keeps domain-specific logic out of the workflow engine.

Usage:
    from core_platform.services.workflow.adapters import get_adapter_registry

    registry = get_adapter_registry()
    adapter = registry.get_adapter('CapExProposal')
    entity = await adapter.load_entity(entity_id, session)
    attributes = adapter.extract_attributes(entity)
"""

from .base import EntityAdapter
from .registry import EntityAdapterRegistry, get_adapter_registry
from .capex_proposal_adapter import CapExProposalAdapter

__all__ = [
    "EntityAdapter",
    "EntityAdapterRegistry",
    "get_adapter_registry",
    "CapExProposalAdapter",
]
