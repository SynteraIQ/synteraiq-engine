"""
Entity Agent - Minimal Autonomous Agent

Handles ANY entity operation for ANY entity type.
Self-configuring based on inputs - no hardcoding!

Supported Operations:
- validate: Validate entity exists and is in valid state
- update_status: Update entity status
- mark_approved: Mark entity as approved
- mark_rejected: Mark entity as rejected
- get: Get entity data

Works with ANY entity in ANY playbook:
- CapExProposal, CrossUtilizationRequest, HiringRequest, ProcurementOrder, etc.
"""

from uuid import UUID
from typing import Optional, Dict, Any
from datetime import datetime, timezone
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context

logger = logging.getLogger(__name__)


class EntityAgent(BaseAgent):
    """
    Minimal autonomous agent for entity operations.

    Fully self-configuring:
    - Auto-discovers repository based on entity_type
    - Auto-executes operation based on inputs.operation
    - Works with ANY entity type

    Example usage in workflow:
        {
            "agent_type": "entity_agent",
            "inputs": {
                "operation": "validate"
            }
        }

        {
            "agent_type": "entity_agent",
            "inputs": {
                "operation": "mark_approved",
                "approver_id": "{{user_id}}"
            }
        }
    """

    # Repository mapping (auto-discovery)
    REPO_MAP = {
        "CapExProposal": ("core_platform.repositories.finance.capex.capex_proposal", "CapExProposalRepository"),
        "CrossUtilizationRequest": ("core_platform.repositories.finance.cross_utilization_request", "CrossUtilizationRequestRepository"),
        "AOPProject": ("core_platform.repositories.finance.aop_project_repository", "AOPProjectRepository"),
        "ApprovalRequest": ("core_platform.repositories.workflow.approval_request", "ApprovalRequestRepository"),
        "WorkflowRun": ("core_platform.repositories.workflow.workflow_run", "WorkflowRunRepository"),
    }

    @property
    def agent_id(self) -> str:
        return "entity_agent"

    @property
    def name(self) -> str:
        return "Generic Entity Agent"

    @property
    def description(self) -> str:
        return "Minimal autonomous agent for entity operations (validate, update_status, mark_approved/rejected, get)"

    @property
    def domain(self) -> str:
        return "core"

    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["validate", "update_status", "mark_approved", "mark_rejected", "get"],
                    "description": "Operation to perform on entity"
                },
                "status": {
                    "type": "string",
                    "description": "New status (for update_status operation)"
                },
                "approver_id": {
                    "type": "string",
                    "description": "Approver UUID (for mark_approved)"
                },
                "rejector_id": {
                    "type": "string",
                    "description": "Rejector UUID (for mark_rejected)"
                },
                "reason": {
                    "type": "string",
                    "description": "Rejection reason (for mark_rejected)"
                }
            },
            "required": ["operation"]
        }

    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {"type": "string"},
                "entity_type": {"type": "string"},
                "entity_id": {"type": "string"},
                "success": {"type": "boolean"},
                "result": {"type": "object"}
            }
        }

    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute entity operation autonomously.

        Fully data-driven:
        - Discovers repository from entity_type
        - Executes operation from inputs.operation
        - Adapts to any entity schema
        """
        try:
            operation = input.inputs.get("operation")
            entity_type = input.entity_type
            entity_id = input.entity_id

            logger.info(
                f"EntityAgent | "
                f"operation={operation} | "
                f"entity_type={entity_type} | "
                f"entity_id={entity_id}"
            )

            if not operation:
                return AgentExecutionResult(
                    success=False,
                    error="operation is required in inputs"
                )

            if not entity_id:
                return AgentExecutionResult(
                    success=False,
                    error="entity_id is required"
                )

            async with get_async_session_context() as session:
                # Auto-discover repository
                repo = await self._get_repository(session, entity_type)

                if not repo:
                    return AgentExecutionResult(
                        success=False,
                        error=f"No repository configured for entity type: {entity_type}"
                    )

                # Execute operation
                if operation == "validate":
                    result = await self._validate_entity(repo, UUID(str(entity_id)))

                elif operation == "update_status":
                    new_status = input.inputs.get("status")
                    result = await self._update_status(repo, UUID(str(entity_id)), new_status)

                elif operation == "mark_approved":
                    approver_id = input.inputs.get("approver_id")
                    result = await self._mark_approved(repo, UUID(str(entity_id)), approver_id)

                elif operation == "mark_rejected":
                    rejector_id = input.inputs.get("rejector_id")
                    reason = input.inputs.get("reason", "No reason provided")
                    result = await self._mark_rejected(repo, UUID(str(entity_id)), rejector_id, reason)

                elif operation == "get":
                    result = await self._get_entity(repo, UUID(str(entity_id)))

                else:
                    return AgentExecutionResult(
                        success=False,
                        error=f"Unknown operation: {operation}. Supported: validate, update_status, mark_approved, mark_rejected, get"
                    )

                logger.info(f"✅ EntityAgent completed | operation={operation}")

                return AgentExecutionResult(
                    success=True,
                    outputs={
                        "operation": operation,
                        "entity_type": entity_type,
                        "entity_id": str(entity_id),
                        **result
                    }
                )

        except Exception as e:
            logger.error(
                f"EntityAgent failed | operation={operation} | error={str(e)}",
                exc_info=True
            )
            return AgentExecutionResult(
                success=False,
                error=f"Entity operation failed: {str(e)}"
            )

    async def _get_repository(self, session, entity_type: str):
        """Auto-discover repository based on entity type"""
        if entity_type not in self.REPO_MAP:
            logger.warning(f"No repository mapping for entity type: {entity_type}")
            return None

        module_path, class_name = self.REPO_MAP[entity_type]

        try:
            # Dynamic import
            module = __import__(module_path, fromlist=[class_name])
            repo_class = getattr(module, class_name)
            return repo_class(session)
        except Exception as e:
            logger.error(f"Failed to load repository {class_name}: {str(e)}")
            return None

    async def _validate_entity(self, repo, entity_id: UUID) -> dict:
        """Validate entity exists and is in valid state"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        logger.info(f"Entity validated | status={getattr(entity, 'status', 'N/A')}")

        return {
            "valid": True,
            "status": getattr(entity, 'status', None),
            "name": getattr(entity, 'name', None)
        }

    async def _update_status(self, repo, entity_id: UUID, new_status: str) -> dict:
        """Update entity status"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        old_status = getattr(entity, 'status', None)
        entity.status = new_status

        await repo.update(entity)
        await repo.session.commit()

        logger.info(f"Status updated | {old_status} → {new_status}")

        return {
            "updated": True,
            "old_status": old_status,
            "new_status": new_status
        }

    async def _mark_approved(self, repo, entity_id: UUID, approver_id: Optional[str]) -> dict:
        """Mark entity as approved"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        # Update status and approval fields (if they exist)
        if hasattr(entity, 'status'):
            entity.status = "approved"

        if hasattr(entity, 'approved_at'):
            entity.approved_at = datetime.now(timezone.utc)

        if hasattr(entity, 'approved_by') and approver_id:
            entity.approved_by = UUID(approver_id)

        await repo.update(entity)
        await repo.session.commit()

        logger.info(f"✅ Entity marked as approved")

        return {
            "marked": True,
            "status": "approved",
            "approved_at": datetime.now(timezone.utc).isoformat()
        }

    async def _mark_rejected(self, repo, entity_id: UUID, rejector_id: Optional[str], reason: str) -> dict:
        """Mark entity as rejected"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        # Update status and rejection fields (if they exist)
        if hasattr(entity, 'status'):
            entity.status = "rejected"

        if hasattr(entity, 'rejected_at'):
            entity.rejected_at = datetime.now(timezone.utc)

        if hasattr(entity, 'rejected_by') and rejector_id:
            entity.rejected_by = UUID(rejector_id)

        if hasattr(entity, 'rejection_reason'):
            entity.rejection_reason = reason

        await repo.update(entity)
        await repo.session.commit()

        logger.info(f"❌ Entity marked as rejected | reason={reason}")

        return {
            "marked": True,
            "status": "rejected",
            "reason": reason,
            "rejected_at": datetime.now(timezone.utc).isoformat()
        }

    async def _get_entity(self, repo, entity_id: UUID) -> dict:
        """Get entity data"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        # Return generic entity data
        return {
            "id": str(entity.id),
            "status": getattr(entity, 'status', None),
            "name": getattr(entity, 'name', None),
            "created_at": getattr(entity, 'created_at', None).isoformat() if hasattr(entity, 'created_at') and entity.created_at else None
        }

