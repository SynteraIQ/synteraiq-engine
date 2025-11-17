"""
Entity Adapter Interface

Adapters extract approval matrix attributes from domain entities.
This keeps domain-specific logic out of the workflow engine.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any
from uuid import UUID


class EntityAdapter(ABC):
    """
    Interface for extracting approval matrix attributes from entities.

    Each entity type (CapExProposal, PurchaseOrder, etc.) implements its own adapter
    to extract the attributes needed for approval matrix matching.

    This pattern keeps domain-specific logic out of the workflow engine.

    Example:
        class CapExProposalAdapter(EntityAdapter):
            def extract_attributes(self, entity) -> Dict[str, Any]:
                return {
                    "amount": float(entity.amount),
                    "is_budgeted": entity.category == "budgeted",
                    "category": entity.category,
                    "department_id": str(entity.department_id)
                }
    """

    @property
    @abstractmethod
    def entity_type(self) -> str:
        """
        Entity type name (e.g., 'CapExProposal', 'PurchaseOrder').

        Returns:
            Entity type identifier
        """
        pass

    @abstractmethod
    async def load_entity(self, entity_id: UUID, session) -> Any:
        """
        Load entity from database.

        Args:
            entity_id: Entity UUID
            session: SQLAlchemy async session

        Returns:
            Entity object

        Raises:
            ValueError: If entity not found
        """
        pass

    @abstractmethod
    def extract_attributes(self, entity) -> Dict[str, Any]:
        """
        Extract approval matrix matching attributes from entity.

        Args:
            entity: Entity object

        Returns:
            Dict of attributes for approval matrix matching
            (amount, is_budgeted, category, department_id, etc.)

        Example return:
            {
                "amount": 15.5,
                "is_budgeted": True,
                "category": "budgeted",
                "department_id": "uuid",
                "workflow_type": "budgeted"
            }
        """
        pass

    def extract_workflow_type(self, entity) -> str:
        """
        Extract workflow type from entity (used for approval matrix matching).

        Default implementation returns entity's category field.
        Override if different logic needed.

        Args:
            entity: Entity object

        Returns:
            Workflow type (e.g., 'budgeted', 'unbudgeted', 'cross_utilization')
        """
        if hasattr(entity, 'category'):
            return entity.category
        return "default"

    def get_workflow_url(self, entity_id: UUID, workflow_run_id: UUID, step_id: str = None) -> str:
        """
        Get workflow URL for this entity type.

        Used by approval agents and notifications to generate action URLs.

        Args:
            entity_id: Entity UUID
            workflow_run_id: Workflow run UUID
            step_id: Optional step ID

        Returns:
            Full URL path for workflow page

        Example:
            "/finance/capex/workflow/?workflow_run_id=123&step_id=abc"
        """
        from core_platform.services.workflow.entity_config_registry import get_entity_config_registry

        registry = get_entity_config_registry()
        config = registry.get_config(self.entity_type)
        return config.get_workflow_url(str(workflow_run_id), step_id)
