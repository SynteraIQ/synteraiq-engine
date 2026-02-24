"""
CapEx Proposal Lifecycle Handler Adapter

Adapter to wrap CapExProposalWorkflowLifecycleHandler for the generic entity lifecycle registry.
"""

from uuid import UUID
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.workflow.entity_lifecycle_registry import EntityLifecycleHandler
from .capex_workflow_lifecycle_handler import CapExProposalWorkflowLifecycleHandler


class CapExProposalLifecycleHandlerAdapter(EntityLifecycleHandler):
    """
    Adapter for CapExProposalWorkflowLifecycleHandler.

    Wraps the existing CapEx-specific lifecycle handler to work with
    the generic entity lifecycle registry.
    """

    def __init__(self, session: Optional[AsyncSession] = None):
        """
        Initialize adapter.

        Args:
            session: Database session (can be None for registry template)
        """
        if session:
            super().__init__(session)
            self._handler = CapExProposalWorkflowLifecycleHandler(session)
        else:
            # Template instance for registry
            self._handler = None

    @property
    def entity_type(self) -> str:
        return "capex_proposal"

    async def on_workflow_started(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_name: str
    ) -> None:
        """Delegate to CapEx handler."""
        await self._handler.on_workflow_started(
            proposal_id=entity_id,
            workflow_run_id=workflow_run_id,
            step_name=step_name
        )

    async def on_workflow_held(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_id: str,
        reason: Optional[str] = None
    ) -> None:
        """Delegate to CapEx handler."""
        await self._handler.on_workflow_held(
            proposal_id=entity_id,
            workflow_run_id=workflow_run_id,
            step_id=step_id,
            reason=reason
        )

    async def on_workflow_released(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_id: str
    ) -> None:
        """Delegate to CapEx handler."""
        await self._handler.on_workflow_released(
            proposal_id=entity_id,
            workflow_run_id=workflow_run_id,
            step_id=step_id
        )

    async def on_workflow_completed(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        final_status: str = 'completed',
        approved_amount: Optional[float] = None
    ) -> None:
        """Delegate to CapEx handler."""
        await self._handler.on_workflow_completed(
            proposal_id=entity_id,
            workflow_run_id=workflow_run_id,
            final_status=final_status,
            approved_amount=approved_amount
        )

    async def on_workflow_rejected(
        self,
        entity_id: UUID,
        workflow_run_id: UUID,
        step_name: str
    ) -> None:
        """Delegate to CapEx handler."""
        await self._handler.on_workflow_rejected(
            proposal_id=entity_id,
            workflow_run_id=workflow_run_id,
            step_name=step_name
        )
