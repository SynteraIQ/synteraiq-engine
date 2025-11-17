"""
Workflow Entity Base Class

Base interface for all entities that participate in workflows.
Provides generic methods needed by the workflow engine.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from uuid import UUID


class WorkflowEntity(ABC):
    """
    Base class for entities that participate in workflows.

    All entities that can trigger workflows (CapExProposal, PurchaseOrder, etc.)
    should inherit from this class and implement the required methods.

    This allows the workflow engine to be completely generic and not know
    about specific entity types.

    Example:
        class CapExProposal(WorkflowEntity, BaseEntity):
            def get_entity_type(self) -> str:
                return "capex_proposal"

            def get_workflow_url(self, workflow_run_id, step_id) -> str:
                return f"/finance/capex/workflow/?workflow_run_id={workflow_run_id}&step_id={step_id}"

            def get_workflow_type(self) -> str:
                return self.category  # "budgeted", "unbudgeted", "cross_utilization"

            def get_temporal_workflow_id_prefix(self) -> str:
                return "capex"
    """

    @abstractmethod
    def get_entity_type(self) -> str:
        """
        Get entity type identifier for workflow engine.

        Returns:
            Entity type string (e.g., "capex_proposal", "purchase_order")

        Example:
            "capex_proposal"
        """
        pass

    @abstractmethod
    def get_workflow_url(self, workflow_run_id: UUID, step_id: Optional[str] = None) -> str:
        """
        Get the workflow URL for this entity.

        Used by approval agents and notifications to generate action URLs.

        Args:
            workflow_run_id: Workflow run UUID
            step_id: Optional step ID

        Returns:
            Full URL path for workflow page

        Example:
            "/finance/capex/workflow/?workflow_run_id=123&step_id=abc"
        """
        pass

    @abstractmethod
    def get_workflow_type(self) -> str:
        """
        Get workflow type for approval matrix matching.

        Returns:
            Workflow type string (e.g., "budgeted", "unbudgeted", "cross_utilization")

        Example:
            "budgeted"
        """
        pass

    @abstractmethod
    def get_temporal_workflow_id_prefix(self) -> str:
        """
        Get prefix for Temporal workflow ID generation.

        Temporal workflow IDs are formatted as: {prefix}-{identifier}-{workflow_run_id}

        Returns:
            Prefix string (e.g., "capex", "po", "contract")

        Example:
            "capex" → generates "capex-PR-2024-001-uuid"
        """
        pass

    def get_workflow_metadata(self) -> Dict[str, Any]:
        """
        Get additional workflow metadata for this entity.

        Override this method to provide entity-specific metadata
        that should be included in workflow context.

        Returns:
            Dict of metadata

        Example:
            {
                "amount": 150000,
                "department_id": "uuid",
                "fiscal_year": "FY2024"
            }
        """
        return {}

    def get_display_name(self) -> str:
        """
        Get human-readable display name for this entity.

        Used in notifications and UI.

        Returns:
            Display name

        Example:
            "Proposal PR-2024-001"
        """
        return f"{self.get_entity_type()} {self.id}"
