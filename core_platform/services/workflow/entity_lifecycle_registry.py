"""
Entity Lifecycle Handler Registry

Registry for entity-specific workflow lifecycle handlers.
Removes hardcoded entity type checks from Temporal activities.
"""

from typing import Dict, Optional, Any
from abc import ABC, abstractmethod
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.utils.logging import get_logger


logger = get_logger(__name__)


class EntityLifecycleHandler(ABC):
    """
    Base interface for entity-specific workflow lifecycle handlers.

    Implementations handle entity state updates when workflow events occur.
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    @property
    @abstractmethod
    def entity_type(self) -> str:
        """Entity type this handler supports (e.g., 'capex_proposal')."""
        pass

    async def on_workflow_started(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_name: str
    ) -> None:
        """
        Called when workflow starts (first step).

        Args:
            entity_id: Entity UUID
            workflow_run_id: Workflow run UUID
            step_name: Name of first step
        """
        pass

    async def on_workflow_held(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_id: str,
        reason: Optional[str] = None
    ) -> None:
        """
        Called when workflow is put on hold.

        Args:
            entity_id: Entity UUID
            workflow_run_id: Workflow run UUID
            step_id: Step ID where workflow was held
            reason: Reason for hold
        """
        pass

    async def on_workflow_released(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_id: str
    ) -> None:
        """
        Called when workflow is released from hold.

        Args:
            entity_id: Entity UUID
            workflow_run_id: Workflow run UUID
            step_id: Step ID from which workflow was released
        """
        pass

    async def on_workflow_completed(
        self,
        entity_id: UUID,
        workflow_run_id: UUID
    ) -> None:
        """
        Called when workflow completes successfully.

        Args:
            entity_id: Entity UUID
            workflow_run_id: Workflow run UUID
        """
        pass

    async def on_workflow_rejected(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_name: str
    ) -> None:
        """
        Called when workflow is rejected.

        Args:
            entity_id: Entity UUID
            workflow_run_id: Workflow run UUID
            step_name: Step where rejection occurred
        """
        pass


class EntityLifecycleHandlerRegistry:
    """
    Registry for entity lifecycle handlers.

    Maps entity_type -> handler instance.
    """

    def __init__(self):
        self._handlers: Dict[str, EntityLifecycleHandler] = {}

    def register(self, handler: EntityLifecycleHandler) -> None:
        """
        Register a lifecycle handler.

        Args:
            handler: EntityLifecycleHandler instance
        """
        if not isinstance(handler, EntityLifecycleHandler):
            raise TypeError(
                f"{handler} must be an instance of EntityLifecycleHandler"
            )

        self._handlers[handler.entity_type] = handler

    def get_handler(self, entity_type: str) -> Optional[EntityLifecycleHandler]:
        """
        Get handler for entity type.

        Args:
            entity_type: Entity type name

        Returns:
            Handler instance or None if not registered
        """
        return self._handlers.get(entity_type)

    def has_handler(self, entity_type: str) -> bool:
        """
        Check if handler exists for entity type.

        Args:
            entity_type: Entity type name

        Returns:
            True if handler registered
        """
        return entity_type in self._handlers


# Global singleton registry
_global_registry: EntityLifecycleHandlerRegistry = None


def get_lifecycle_handler_registry() -> EntityLifecycleHandlerRegistry:
    """
    Get global lifecycle handler registry singleton.

    Returns:
        Global EntityLifecycleHandlerRegistry instance
    """
    global _global_registry

    if _global_registry is None:
        _global_registry = EntityLifecycleHandlerRegistry()
        _register_default_handlers(_global_registry)

    return _global_registry


def _register_default_handlers(registry: EntityLifecycleHandlerRegistry) -> None:
    """
    Register default lifecycle handlers.

    Args:
        registry: Registry to register handlers in
    """
    # Import and register handlers here to avoid circular imports
    from core_platform.services.finance.capex.workflow.capex_lifecycle_handler_adapter import (
        CapExProposalLifecycleHandlerAdapter
    )

    # Note: We pass None for session here - handlers will be instantiated
    # with proper session when retrieved
    registry.register(CapExProposalLifecycleHandlerAdapter(session=None))


def get_lifecycle_handler(
    entity_type: str,
    session: AsyncSession
) -> Optional[EntityLifecycleHandler]:
    """
    Get lifecycle handler for entity type with session.

    Args:
        entity_type: Entity type name
        session: Database session

    Returns:
        Handler instance with session or None
    """
    registry = get_lifecycle_handler_registry()
    handler_template = registry.get_handler(entity_type)

    if not handler_template:
        logger.warning(
            f"⚠️ [LIFECYCLE-REGISTRY] No handler registered | entity_type={entity_type} | "
            f"available={list(registry._handlers.keys())}"
        )
        return None

    # Create new instance with session
    handler_class = handler_template.__class__
    handler = handler_class(session=session)
    logger.debug(
        f"✅ [LIFECYCLE-REGISTRY] Handler instantiated | entity_type={entity_type} | "
        f"handler={handler_class.__name__}"
    )
    return handler
