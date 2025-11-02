"""
Workflow Definition Service

Comprehensive service for managing workflow definitions.
Merges functionality from WorkflowService and WorkflowDefinitionService.
"""

from typing import List, Dict, Any, Optional
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime
import logging
import json

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core_platform.entities.workflow import WorkflowDefinition, WorkflowTemplate
from core_platform.repositories import WorkflowDefinitionRepository
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.exceptions.workflow_exceptions import (
    WorkflowNotFoundException,
    WorkflowAlreadyExistsException,
    WorkflowValidationException,
    WorkflowTemplateException
)
from core_platform.utils.logging import get_logger, log_timing
from core_platform.exceptions.business import ValidationException, BusinessException

# Constants
WORKFLOW_TYPE_CAPEX = "capex_approval"
BUDGETED_PROJECT_TYPE = "budgeted"
UNBUDGETED_PROJECT_TYPE = "unbudgeted"
DEFAULT_TIMEOUT_HOURS = 48
DEFAULT_CURRENCY_USD = "USD"

logger = get_logger(__name__)


class WorkflowDefinitionService:
    """
    Service for managing workflow definitions.

    Handles:
    - Creating workflow definitions from templates
    - Managing predefined business approval flows
    - CRUD operations for workflow definitions
    - Version management
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = WorkflowDefinitionRepository(session)

    async def create_workflow(
        self,
        template_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        name: str,
        description: str = None,
        workflow_type: str = "general",
        definition: Dict[str, Any] = None,
        settings: Dict[str, Any] = None,
        created_by: UUID = None
    ) -> ServiceResult[WorkflowDefinition]:
        """Create a new workflow definition from a template."""
        try:
            # Validate required fields
            if not name:
                return ServiceResult.error_result(
                    message="Workflow name is required",
                    errors=["Missing required field: name"],
                    metadata={"validation_error": True}
                )

            workflow = WorkflowDefinition(
                template_id=template_id,
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                description=description,
                workflow_type=workflow_type,
                definition=definition or {},
                settings=settings or {},
                is_active=True
            )

            created_workflow = await self.repository.create_entity(workflow)

            return ServiceResult.success_result(
                message=f"Workflow '{name}' created successfully",
                data=created_workflow,
                metadata={
                    "workflow_id": str(created_workflow.id),
                    "workflow_type": workflow_type,
                    "account_id": str(account_id),
                    "workspace_id": str(workspace_id)
                }
            )

        except ValidationException as e:
            logger.error(f"Validation error creating workflow: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Validation error: {str(e)}"],
                metadata={"validation_error": True}
            )
        except Exception as e:
            logger.error(f"Error creating workflow: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create workflow",
                errors=[f"System error: {str(e)}"],
                metadata={"system_error": True}
            )

    @transactional()
    async def create_default_definitions(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID = None
    ) -> ServiceResult[List[WorkflowDefinition]]:
        """
        Create default CapEx workflow definitions for an account/workspace.

        Creates:
        1. Budgeted CapEx Approval - Standard approval flow for budgeted projects
        2. Unbudgeted CapEx Approval - Enhanced approval flow for unbudgeted projects
        """
        try:
            logger.info(f"Creating default workflow definitions for account {account_id}")

            definitions = []

            # 1. Budgeted CapEx Workflow
            budgeted_workflow = await self._create_budgeted_capex_definition(
                account_id, workspace_id, created_by
            )
            definitions.append(budgeted_workflow)

            # 2. Unbudgeted CapEx Workflow
            unbudgeted_workflow = await self._create_unbudgeted_capex_definition(
                account_id, workspace_id, created_by
            )
            definitions.append(unbudgeted_workflow)

            logger.info(f"Created {len(definitions)} default workflow definitions")

            return ServiceResult.success_result(
                message=f"Created {len(definitions)} default workflow definitions",
                data=definitions,
                metadata={
                    "account_id": str(account_id),
                    "workspace_id": str(workspace_id),
                    "definitions_created": len(definitions)
                }
            )

        except Exception as e:
            logger.error(f"Failed to create default definitions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create default workflow definitions",
                errors=[str(e)],
                metadata={"account_id": str(account_id)}
            )

    async def get_definition(
        self,
        definition_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[WorkflowDefinition]]:
        """Get a workflow definition by ID."""
        try:
            definition = await self.repository.get_by_id(definition_id)

            if not definition or definition.account_id != account_id:
                return ServiceResult.error_result(
                    message="Workflow definition not found",
                    errors=["Definition not found or access denied"],
                    metadata={"definition_id": str(definition_id)}
                )

            return ServiceResult.success_result(
                message="Workflow definition retrieved",
                data=definition
            )

        except Exception as e:
            logger.error(f"Error retrieving definition {definition_id}: {e}")
            return ServiceResult.error_result(
                message="Failed to retrieve workflow definition",
                errors=[str(e)]
            )

    async def list_definitions(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Filters
        domain: Optional[str] = None,
        is_active: Optional[bool] = None,
        workflow_type: Optional[str] = None,
        # Search
        search_term: Optional[str] = None,
        # Sorting
        sort_by: str = "updated_at",
        sort_order: str = "desc",
        # Pagination
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List/Search workflow definitions with filtering, search, and pagination.

        Single method for both listing and searching definitions.
        """
        from sqlalchemy import select, func, and_, or_

        try:
            # Build query filters
            filters = [
                WorkflowDefinition.account_id == account_id,
                WorkflowDefinition.deleted_at.is_(None)
            ]

            if workspace_id:
                filters.append(WorkflowDefinition.workspace_id == workspace_id)

            if domain:
                filters.append(WorkflowDefinition.domain == domain)

            if is_active is not None:
                filters.append(WorkflowDefinition.is_active == is_active)

            if workflow_type:
                filters.append(WorkflowDefinition.workflow_type == workflow_type)

            # Text search
            if search_term:
                filters.append(
                    or_(
                        WorkflowDefinition.name.ilike(f"%{search_term}%"),
                        WorkflowDefinition.slug.ilike(f"%{search_term}%"),
                        WorkflowDefinition.description.ilike(f"%{search_term}%") if hasattr(WorkflowDefinition, 'description') else False
                    )
                )

            # Count total
            count_query = select(func.count()).select_from(WorkflowDefinition).where(and_(*filters))
            total_result = await self.session.execute(count_query)
            total = total_result.scalar() or 0

            # Get paginated results with sorting
            query = select(WorkflowDefinition).where(and_(*filters))

            # Dynamic sorting
            if hasattr(WorkflowDefinition, sort_by):
                sort_column = getattr(WorkflowDefinition, sort_by)
                if sort_order.lower() == "asc":
                    query = query.order_by(sort_column.asc())
                else:
                    query = query.order_by(sort_column.desc())
            else:
                # Default sorting
                query = query.order_by(WorkflowDefinition.updated_at.desc())

            query = query.limit(limit).offset(offset)

            result = await self.session.execute(query)
            definitions = result.scalars().all()

            return ServiceResult.success_result(
                message=f"Found {len(definitions)} workflow definitions",
                data={
                    'items': definitions,
                    'total': total
                }
            )

        except Exception as e:
            logger.error(f"Error listing definitions: {e}")
            return ServiceResult.error_result(
                message="Failed to list workflow definitions",
                errors=[str(e)]
            )

    async def _create_budgeted_capex_definition(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID = None
    ) -> WorkflowDefinition:
        """Create budgeted CapEx workflow definition."""

        schema = {
            "name": "Budgeted CapEx Approval",
            "description": "Standard approval flow for budgeted capital expenditure projects",
            "steps": [
                {
                    "id": "dept_manager_approval",
                    "name": "Department Manager Approval",
                    "type": "approval",
                    "required": True,
                    "role_requirements": ["dept_manager"],
                    "threshold": {"amount": 0, "currency": "INR"},
                    "timeout_hours": 72
                },
                {
                    "id": "finance_review",
                    "name": "Finance Review",
                    "type": "approval",
                    "required": True,
                    "role_requirements": ["finance_manager"],
                    "threshold": {"amount": 10, "currency": "INR"},
                    "timeout_hours": 48
                },
                {
                    "id": "cfo_approval",
                    "name": "CFO Final Approval",
                    "type": "approval",
                    "required": True,
                    "role_requirements": ["cfo"],
                    "threshold": {"amount": 50, "currency": "INR"},
                    "timeout_hours": 120
                }
            ]
        }

        # Find the corresponding workflow template
        template_query = select(WorkflowTemplate).where(
            and_(
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.name == "WF_CAPEX_BUDGETED"
            )
        )
        template_result = await self.session.execute(template_query)
        template = template_result.scalar_one_or_none()

        logger.info(
            f"🔗 Looking for budgeted template: WF_CAPEX_BUDGETED",
            extra={
                "account_id": str(account_id),
                "template_found": template is not None,
                "template_id": str(template.id) if template else None
            }
        )

        definition = WorkflowDefinition(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace_id,
            template_id=template.id if template else None,  # Link to template
            name="Budgeted CapEx Approval",
            description="Standard approval workflow for budgeted capital expenditure projects",
            workflow_type=WORKFLOW_TYPE_CAPEX,
            definition=schema,
            settings={
                "project_type": "budgeted",
                "requires_budget_validation": True,
                "allow_cross_utilization": True
            },
            created_by=created_by,
            is_active=True
        )

        return await self.repository.create_entity(definition)

    def extract_approval_levels(self, workflow_def: WorkflowDefinition, amount: Decimal) -> List[Dict[str, Any]]:
        """
        Extract approval levels from workflow definition based on amount thresholds.

        Args:
            workflow_def: The workflow definition containing approval steps
            amount: The proposal amount to filter approval levels

        Returns:
            List of approval levels that apply to the given amount
        """
        if not workflow_def or not workflow_def.definition:
            return []

        steps = workflow_def.definition.get("steps", [])
        approval_levels = []

        for step in steps:
            # Skip non-approval steps
            if step.get("type") != "approval":
                continue

            # Check threshold - include step if amount meets or exceeds threshold
            threshold = step.get("threshold", {})
            threshold_amount = threshold.get("amount", 0)

            if amount >= Decimal(str(threshold_amount)):
                approval_level = {
                    "role": step.get("role_requirements", ["unknown"])[0] if step.get("role_requirements") else "unknown",
                    "name": step.get("name", "Unknown Approval"),
                    "id": step.get("id", "unknown"),
                    "timeout_hours": step.get("timeout_hours", DEFAULT_TIMEOUT_HOURS),
                    "threshold_amount": threshold_amount,
                    "currency": threshold.get("currency", DEFAULT_CURRENCY_USD),
                    "required": step.get("required", True)
                }
                approval_levels.append(approval_level)

        # Sort by threshold amount to ensure proper order
        approval_levels.sort(key=lambda x: x["threshold_amount"])

        logger.info(
            f"Extracted {len(approval_levels)} approval levels for amount {amount}",
            extra={
                "workflow_id": str(workflow_def.id),
                "workflow_name": workflow_def.name,
                "amount": float(amount),
                "levels": [level["name"] for level in approval_levels]
            }
        )

        return approval_levels

    async def get_appropriate_workflow(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        amount: Decimal,
        is_budgeted: bool = True,
        has_allocated_budget: bool = False,
        allocated_budget: Optional[Decimal] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get the appropriate workflow definition based on proposal parameters.

        Args:
            account_id: Account ID
            workspace_id: Workspace ID (None = account-level workflows)
            amount: Proposal amount
            is_budgeted: Whether the project is budgeted
            has_allocated_budget: Whether there's allocated budget
            allocated_budget: The allocated budget amount

        Returns:
            The most appropriate workflow definition or None
        """
        try:
            # Build filter conditions
            filter_conditions = [
                WorkflowDefinition.account_id == account_id,
                WorkflowDefinition.workflow_type == WORKFLOW_TYPE_CAPEX,
                WorkflowDefinition.is_active == True
            ]

            # Only filter by workspace if provided
            if workspace_id is not None:
                filter_conditions.append(WorkflowDefinition.workspace_id == workspace_id)

            # Query for active workflow definitions
            stmt = select(WorkflowDefinition).where(
                and_(*filter_conditions)
            ).order_by(WorkflowDefinition.created_at.desc())

            result = await self.session.execute(stmt)
            workflows = result.scalars().all()

            if not workflows:
                logger.warning(
                    "No workflow definitions found",
                    extra={
                        "account_id": str(account_id),
                        "workspace_id": str(workspace_id)
                    }
                )
                return None

            # Find the most appropriate workflow based on project type
            for workflow in workflows:
                settings = workflow.settings or {}
                project_type = settings.get("project_type", BUDGETED_PROJECT_TYPE)

                # Match budgeted/unbudgeted projects
                if is_budgeted and project_type == BUDGETED_PROJECT_TYPE:
                    return workflow
                elif not is_budgeted and project_type == UNBUDGETED_PROJECT_TYPE:
                    return workflow

            # Fallback to first available workflow
            return workflows[0]

        except Exception as e:
            logger.error(
                f"Error finding appropriate workflow: {e}",
                extra={
                    "account_id": str(account_id),
                    "workspace_id": str(workspace_id),
                    "amount": float(amount),
                    "is_budgeted": is_budgeted
                },
                exc_info=True
            )
            return None

    async def _create_unbudgeted_capex_definition(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID = None
    ) -> WorkflowDefinition:
        """Create unbudgeted CapEx workflow definition."""

        schema = {
            "name": "Unbudgeted CapEx Approval",
            "description": "Enhanced approval flow for unbudgeted capital expenditure projects",
            "steps": [
                {
                    "id": "dept_manager_approval",
                    "name": "Department Manager Approval",
                    "type": "approval",
                    "required": True,
                    "role_requirements": ["dept_manager"],
                    "threshold": {"amount": 25000, "currency": "USD"},
                    "timeout_hours": 48
                },
                {
                    "id": "finance_review",
                    "name": "Finance Review & Budget Impact",
                    "type": "approval",
                    "required": True,
                    "role_requirements": ["finance_manager"],
                    "threshold": {"amount": 50000, "currency": "USD"},
                    "timeout_hours": 72
                },
                {
                    "id": "executive_committee",
                    "name": "Executive Committee Review",
                    "type": "approval",
                    "required": True,
                    "role_requirements": ["exec_committee_member"],
                    "threshold": {"amount": 100000, "currency": "USD"},
                    "timeout_hours": 168  # 1 week
                },
                {
                    "id": "ceo_final_approval",
                    "name": "CEO Final Approval",
                    "type": "approval",
                    "required": True,
                    "role_requirements": ["ceo"],
                    "threshold": {"amount": 250000, "currency": "USD"},
                    "timeout_hours": 120
                }
            ]
        }

        # Find the corresponding workflow template
        template_query = select(WorkflowTemplate).where(
            and_(
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.name == "WF_CAPEX_UNBUDGETED"
            )
        )
        template_result = await self.session.execute(template_query)
        template = template_result.scalar_one_or_none()

        logger.info(
            f"🔗 Looking for unbudgeted template: WF_CAPEX_UNBUDGETED",
            extra={
                "account_id": str(account_id),
                "template_found": template is not None,
                "template_id": str(template.id) if template else None
            }
        )

        definition = WorkflowDefinition(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace_id,
            template_id=template.id if template else None,  # Link to template
            name="Unbudgeted CapEx Approval",
            description="Enhanced approval workflow for unbudgeted capital expenditure projects",
            workflow_type="capex_approval",
            definition=schema,
            settings={
                "project_type": "unbudgeted",
                "requires_budget_validation": False,
                "requires_justification": True,
                "enhanced_approvals": True
            },
            created_by=created_by,
            is_active=True
        )

        return await self.repository.create_entity(definition)
