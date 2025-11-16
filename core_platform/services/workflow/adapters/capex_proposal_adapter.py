"""
CapEx Proposal Adapter

Extracts approval matrix attributes from CapExProposal entities.
Contains all CapEx-specific domain logic.
"""

from typing import Dict, Any
from uuid import UUID

from core_platform.services.workflow.adapters.base import EntityAdapter


class CapExProposalAdapter(EntityAdapter):
    """
    Adapter for extracting approval attributes from CapExProposal entities.

    Extracts:
    - amount: Proposal amount
    - is_budgeted: Whether proposal is budgeted
    - category: Proposal category (budgeted/unbudgeted/cross_utilization)
    - department_id: Requesting department ID

    Example:
        adapter = CapExProposalAdapter()
        entity = await adapter.load_entity(proposal_id, session)
        attributes = adapter.extract_attributes(entity)
        # Returns: {"amount": 15.5, "is_budgeted": True, "category": "budgeted", ...}
    """

    @property
    def entity_type(self) -> str:
        return "CapExProposal"

    async def load_entity(self, entity_id: UUID, session):
        """
        Load CapExProposal from database.

        Args:
            entity_id: Proposal UUID
            session: SQLAlchemy async session

        Returns:
            CapExProposal entity

        Raises:
            ValueError: If proposal not found
        """
        from core_platform.repositories.finance.capex import CapExProposalRepository

        repo = CapExProposalRepository(session)
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"CapExProposal {entity_id} not found")

        return entity

    def extract_attributes(self, entity) -> Dict[str, Any]:
        """
        Extract approval matrix matching attributes from CapExProposal.

        Args:
            entity: CapExProposal entity

        Returns:
            Dict with amount, is_budgeted, category, department_id

        Example return:
            {
                "amount": 15.5,
                "is_budgeted": True,
                "category": "budgeted",
                "department_id": "uuid-string"
            }
        """
        return {
            "amount": float(entity.amount),
            "is_budgeted": (entity.category == "budgeted"),
            "category": entity.category,
            "department_id": str(entity.department_id) if entity.department_id else None
        }

    def extract_workflow_type(self, entity) -> str:
        """
        Extract workflow type from CapExProposal.

        For CapEx:
        - cross_utilization proposals -> "cross_utilization"
        - budgeted proposals -> "budgeted"
        - unbudgeted proposals -> "unbudgeted"

        Args:
            entity: CapExProposal entity

        Returns:
            Workflow type for approval matrix matching
        """
        return entity.category
