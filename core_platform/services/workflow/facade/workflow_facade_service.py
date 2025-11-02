"""
Workflow Facade Service - Unified entry point for workflow operations.

This service provides a clean, simple interface for workflow submission
by coordinating between entity-specific resolvers and generic execution services.

Architecture:
- Single Responsibility: Coordinate workflow submission
- Delegates to entity-specific resolvers for domain logic
- Delegates to WorkflowExecutionService for generic execution
- No duplication - all logic lives in specialized services
"""

import logging
from typing import Dict, Any, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.services.audit.decorators import audit_event

logger = logging.getLogger(__name__)


class WorkflowFacadeService(BaseService):
    """
    Facade for workflow operations.

    Provides a unified interface for submitting entities to workflows.
    Delegates to specialized services for entity-specific and generic logic.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        # Lazy load services to avoid circular imports
        self._execution_service = None
        self._resolvers = {}

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkflowFacadeService"

    @audit_event(
        event_type="entity.workflow_submitted",
        entity_type="workflow_run"
    )
    async def submit_to_workflow(
        self,
        entity_type: str,
        entity_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        submitted_by: UUID,
        playbook_id: Optional[UUID] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> ServiceResult:
        """
        Submit any entity to workflow.

        This is the single entry point for all workflow submissions.

        Process:
        1. Get entity-specific resolver for the entity type
        2. Resolve workflow definition (domain-specific logic)
        3. Resolve approvers (domain-specific logic)
        4. Start workflow execution (generic logic)

        Args:
            entity_type: Type of entity (e.g., "capex_proposal", "budget_request")
            entity_id: ID of entity to submit
            account_id: Account ID
            workspace_id: Workspace ID
            submitted_by: User ID who is submitting
            playbook_id: Optional playbook ID
            context: Optional additional context

        Returns:
            ServiceResult with workflow run information
        """
        logger.info(
            f"🚀 Workflow submission via Facade | "
            f"entity_type={entity_type} | "
            f"entity_id={entity_id} | "
            f"submitted_by={submitted_by}"
        )

        try:
            # Get entity-specific resolver
            resolver = self._get_resolver_for_entity_type(entity_type)

            # Step 1: Resolve workflow definition (entity-specific)
            logger.info(f"📋 Resolving workflow definition for {entity_type}...")
            workflow_def = await resolver.resolve_definition(
                entity_id=entity_id,
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id
            )
            logger.info(f"✅ Resolved workflow: {workflow_def.get('workflow_name', 'Unknown')}")

            # Step 2: Resolve approvers (entity-specific)
            logger.info(f"👥 Resolving approvers for {entity_type}...")
            approvers_map = await resolver.resolve_approvers(
                entity_id=entity_id,
                workflow_definition=workflow_def,
                account_id=account_id,
                workspace_id=workspace_id
            )
            logger.info(f"✅ Resolved {len(approvers_map)} approval levels")

            # Step 3: Start workflow execution (generic)
            logger.info(f"⚙️  Starting workflow execution...")
            execution_service = self._get_execution_service()

            result = await execution_service.submit_entity_to_workflow(
                entity_type=entity_type,
                entity_id=entity_id,
                workflow_definition=workflow_def,
                approvers_map=approvers_map,
                account_id=account_id,
                workspace_id=workspace_id,
                submitted_by=submitted_by,
                context=context or {}
            )

            logger.info(f"✅ Workflow submission complete via Facade")
            return result

        except ValueError as e:
            # No resolver for entity type
            logger.error(f"❌ No resolver for entity type: {entity_type}")
            return ServiceResult.error_result(
                message=f"Unsupported entity type for workflow: {entity_type}",
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"❌ Workflow submission failed: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to submit entity to workflow",
                errors=[str(e)]
            )

    def _get_resolver_for_entity_type(self, entity_type: str):
        """
        Factory method to get entity-specific resolver.

        Args:
            entity_type: Type of entity

        Returns:
            Entity-specific workflow resolver

        Raises:
            ValueError: If no resolver exists for entity type
        """
        # Check cache first
        if entity_type in self._resolvers:
            return self._resolvers[entity_type]

        # Import and create resolver based on entity type
        if entity_type == "capex_proposal":
            from core_platform.services.finance.capex.workflow.resolvers import CapExWorkflowResolver
            resolver = CapExWorkflowResolver(self.session)
            self._resolvers[entity_type] = resolver
            return resolver

        # Add more entity types here as needed:
        # elif entity_type == "budget_request":
        #     from core_platform.services.finance.budget.resolvers import BudgetWorkflowResolver
        #     resolver = BudgetWorkflowResolver(self.session)
        #     self._resolvers[entity_type] = resolver
        #     return resolver

        else:
            raise ValueError(f"No workflow resolver configured for entity type: {entity_type}")

    def _get_execution_service(self):
        """Get or create WorkflowExecutionService (lazy load)."""
        if self._execution_service is None:
            from core_platform.services.workflow.execution.execution_service import WorkflowExecutionService
            self._execution_service = WorkflowExecutionService(self.session)
        return self._execution_service
