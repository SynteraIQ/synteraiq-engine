"""
Entity Configuration Registry

Centralized registry for entity-specific workflow configurations.
Replaces hardcoded entity-specific logic with configuration-based approach.
"""

from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, field


@dataclass
class EntityConfig:
    """
    Configuration for a workflow entity type.

    Contains all entity-specific settings needed by the workflow engine.
    """

    entity_type: str
    """Entity type identifier (e.g., 'capex_proposal', 'purchase_order')"""

    workflow_url_template: str
    """URL template for workflow page (e.g., '/finance/capex/workflow/?workflow_run_id={workflow_run_id}&step_id={step_id}')"""

    temporal_workflow_id_prefix: str
    """Prefix for Temporal workflow IDs (e.g., 'capex', 'po')"""

    status_field: str = "status"
    """Name of the status field on the entity"""

    workflow_type_field: str = "category"
    """Name of the field that determines workflow_type"""

    default_workflow_type: str = "standard"
    """Default workflow type if field is not set"""

    condition_evaluators: Dict[str, Callable] = field(default_factory=dict)
    """Custom condition evaluators for this entity type"""

    metadata_fields: list = field(default_factory=list)
    """List of entity fields to include in workflow metadata"""

    def get_workflow_url(self, workflow_run_id: str, step_id: Optional[str] = None) -> str:
        """
        Generate workflow URL from template.

        Args:
            workflow_run_id: Workflow run ID
            step_id: Optional step ID

        Returns:
            Formatted URL
        """
        return self.workflow_url_template.format(
            workflow_run_id=workflow_run_id,
            step_id=step_id or ""
        )

    def evaluate_condition(self, condition: str, context: Dict[str, Any]) -> bool:
        """
        Evaluate entity-specific condition.

        Args:
            condition: Condition name
            context: Workflow context

        Returns:
            True if condition is met

        Raises:
            ValueError: If condition not registered
        """
        if condition not in self.condition_evaluators:
            raise ValueError(
                f"Condition '{condition}' not registered for entity type '{self.entity_type}'. "
                f"Available conditions: {list(self.condition_evaluators.keys())}"
            )

        evaluator = self.condition_evaluators[condition]
        return evaluator(context)


class EntityConfigRegistry:
    """
    Registry for entity-specific workflow configurations.

    Replaces hardcoded entity logic with configuration-based approach.

    Example:
        registry = get_entity_config_registry()

        # Register CapEx configuration
        registry.register(EntityConfig(
            entity_type="capex_proposal",
            workflow_url_template="/finance/capex/workflow/?workflow_run_id={workflow_run_id}&step_id={step_id}",
            temporal_workflow_id_prefix="capex",
            workflow_type_field="category",
            condition_evaluators={
                "shortfall_exists": lambda ctx: ctx.get("remaining_shortfall", 0) > 0.01
            }
        ))

        # Use configuration
        config = registry.get_config("capex_proposal")
        url = config.get_workflow_url(workflow_run_id, step_id)
    """

    def __init__(self):
        """Initialize empty registry."""
        self._configs: Dict[str, EntityConfig] = {}

    def register(self, config: EntityConfig) -> None:
        """
        Register entity configuration.

        Args:
            config: EntityConfig instance

        Raises:
            TypeError: If config is not EntityConfig
        """
        if not isinstance(config, EntityConfig):
            raise TypeError(
                f"{config} must be an instance of EntityConfig"
            )

        self._configs[config.entity_type] = config

    def get_config(self, entity_type: str) -> EntityConfig:
        """
        Get configuration for entity type.

        Args:
            entity_type: Entity type identifier

        Returns:
            EntityConfig instance

        Raises:
            ValueError: If entity type not registered
        """
        if entity_type not in self._configs:
            raise ValueError(
                f"No configuration registered for entity type: '{entity_type}'. "
                f"Registered types: {list(self._configs.keys())}"
            )

        return self._configs[entity_type]

    def is_registered(self, entity_type: str) -> bool:
        """
        Check if entity type is registered.

        Args:
            entity_type: Entity type identifier

        Returns:
            True if registered
        """
        return entity_type in self._configs

    def get_registered_types(self) -> list:
        """
        Get list of registered entity types.

        Returns:
            List of entity type identifiers
        """
        return list(self._configs.keys())


# Global singleton registry
_global_registry: Optional[EntityConfigRegistry] = None


def _normalize_entity_type_key(entity_type: str) -> str:
    """Lowercase alphanumerics only so e.g. CapExProposal and capex_proposal match."""
    return "".join(c for c in (entity_type or "").lower() if c.isalnum())


def entity_type_uses_temporal_workflow(entity_type: str) -> bool:
    """
    True only for CapEx proposal workflow runs.

    DefinitionExecutorWorkflow, worker activities, and step signals are scoped to
    CapEx in this codebase. Other entity types must not start or signal Temporal.
    """
    return _normalize_entity_type_key(entity_type) == "capexproposal"


def get_entity_config_registry() -> EntityConfigRegistry:
    """
    Get global entity configuration registry singleton.

    Returns:
        Global EntityConfigRegistry instance

    Example:
        from core_platform.services.workflow.entity_config_registry import get_entity_config_registry

        registry = get_entity_config_registry()
        config = registry.get_config('capex_proposal')
        url = config.get_workflow_url(workflow_run_id, step_id)
    """
    global _global_registry

    if _global_registry is None:
        _global_registry = EntityConfigRegistry()
        _register_default_configs(_global_registry)

    return _global_registry


def _register_default_configs(registry: EntityConfigRegistry) -> None:
    """
    Register default entity configurations.

    Args:
        registry: EntityConfigRegistry to register configs in
    """
    # Register CapEx Proposal configuration
    registry.register(EntityConfig(
        entity_type="capex_proposal",
        workflow_url_template="/finance/capex/workflow/?workflow_run_id={workflow_run_id}&step_id={step_id}",
        temporal_workflow_id_prefix="capex",
        status_field="status",
        workflow_type_field="category",
        default_workflow_type="budgeted",
        condition_evaluators={
            # Generic shortfall check - not tied to specific step type
            # Fallback to cross_util_requested_amount if remaining_shortfall not set yet
            "shortfall_exists": lambda ctx: ctx.get("remaining_shortfall", ctx.get("cross_util_requested_amount", 0)) > 0.01,
            "no_shortfall": lambda ctx: (
                "remaining_shortfall" in ctx and abs(ctx.get("remaining_shortfall", 0)) <= 0.01
            ),
        },
        metadata_fields=["amount", "department_id", "fiscal_year", "proposal_no"]
    ))

    # Future entity types registered here
    # registry.register(EntityConfig(
    #     entity_type="purchase_order",
    #     workflow_url_template="/procurement/po/workflow/?workflow_run_id={workflow_run_id}",
    #     temporal_workflow_id_prefix="po",
    #     ...
    # ))
