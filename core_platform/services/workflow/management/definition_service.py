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
        slug: str,
        description: str,
        domain: str,
        schema_json: Dict[str, Any],
        config: Dict[str, Any] = None,
        created_by: UUID = None,
        version: str = "1.0.0"
    ) -> ServiceResult[WorkflowDefinition]:
        """Create a new workflow definition from a template."""
        try:
            # Validate required fields
            if not name or not slug:
                return ServiceResult.error_result(
                    message="Workflow name and slug are required",
                    errors=["Missing required fields: name or slug"],
                    metadata={"validation_error": True}
                )
            
            workflow = WorkflowDefinition(
                id=uuid4(),
                template_id=template_id,
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                slug=slug,
                description=description,
                domain=domain,
                version=version,
                schema_json=schema_json,
                config=config or {},
                created_by=created_by,
                is_active=True
            )
            
            created_workflow = await self.repository.create(workflow)
            
            return ServiceResult.success_result(
                message=f"Workflow '{name}' created successfully",
                data=created_workflow,
                metadata={
                    "workflow_id": str(created_workflow.id),
                    "slug": slug,
                    "version": version,
                    "domain": domain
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
        domain: Optional[str] = None,
        is_active: bool = True
    ) -> ServiceResult[List[WorkflowDefinition]]:
        """List workflow definitions with optional filtering."""
        try:
            filters = {"account_id": account_id, "is_active": is_active}
            
            if workspace_id:
                filters["workspace_id"] = workspace_id
            if domain:
                filters["domain"] = domain
                
            definitions = await self.repository.find_by_filters(filters)
            
            return ServiceResult.success_result(
                message=f"Found {len(definitions)} workflow definitions",
                data=definitions,
                metadata={
                    "count": len(definitions),
                    "filters": filters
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
                    "threshold": {"amount": 50000, "currency": "USD"},
                    "timeout_hours": 72
                },
                {
                    "id": "finance_review",
                    "name": "Finance Review",
                    "type": "approval", 
                    "required": True,
                    "role_requirements": ["finance_manager"],
                    "threshold": {"amount": 100000, "currency": "USD"},
                    "timeout_hours": 48
                },
                {
                    "id": "cfo_approval",
                    "name": "CFO Final Approval",
                    "type": "approval",
                    "required": True, 
                    "role_requirements": ["cfo"],
                    "threshold": {"amount": 500000, "currency": "USD"},
                    "timeout_hours": 120
                }
            ]
        }
        
        definition = WorkflowDefinition(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace_id,
            name="Budgeted CapEx Approval",
            description="Standard approval workflow for budgeted capital expenditure projects",
            workflow_type="capex_approval",
            definition=schema,
            settings={
                "project_type": "budgeted",
                "requires_budget_validation": True,
                "allow_cross_utilization": True
            },
            created_by=created_by,
            is_active=True
        )
        
        return await self.repository.create(definition)
    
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
                    "timeout_hours": step.get("timeout_hours", 48),
                    "threshold_amount": threshold_amount,
                    "currency": threshold.get("currency", "USD"),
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
        workspace_id: UUID,
        amount: Decimal,
        is_budgeted: bool = True,
        has_allocated_budget: bool = False,
        allocated_budget: Optional[Decimal] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get the appropriate workflow definition based on proposal parameters.
        
        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            amount: Proposal amount
            is_budgeted: Whether the project is budgeted
            has_allocated_budget: Whether there's allocated budget
            allocated_budget: The allocated budget amount
            
        Returns:
            The most appropriate workflow definition or None
        """
        try:
            # Query for active workflow definitions in the workspace
            stmt = select(WorkflowDefinition).where(
                and_(
                    WorkflowDefinition.account_id == account_id,
                    WorkflowDefinition.workspace_id == workspace_id,
                    WorkflowDefinition.workflow_type == "capex_approval",
                    WorkflowDefinition.is_active == True
                )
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
                project_type = settings.get("project_type", "budgeted")
                
                # Match budgeted/unbudgeted projects
                if is_budgeted and project_type == "budgeted":
                    return workflow
                elif not is_budgeted and project_type == "unbudgeted":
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
        
        definition = WorkflowDefinition(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace_id,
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
        
        return await self.repository.create(definition)
    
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
                    "timeout_hours": step.get("timeout_hours", 48),
                    "threshold_amount": threshold_amount,
                    "currency": threshold.get("currency", "USD"),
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
        workspace_id: UUID,
        amount: Decimal,
        is_budgeted: bool = True,
        has_allocated_budget: bool = False,
        allocated_budget: Optional[Decimal] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get the appropriate workflow definition based on proposal parameters.
        
        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            amount: Proposal amount
            is_budgeted: Whether the project is budgeted
            has_allocated_budget: Whether there's allocated budget
            allocated_budget: The allocated budget amount
            
        Returns:
            The most appropriate workflow definition or None
        """
        try:
            # Query for active workflow definitions in the workspace
            stmt = select(WorkflowDefinition).where(
                and_(
                    WorkflowDefinition.account_id == account_id,
                    WorkflowDefinition.workspace_id == workspace_id,
                    WorkflowDefinition.workflow_type == "capex_approval",
                    WorkflowDefinition.is_active == True
                )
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
                project_type = settings.get("project_type", "budgeted")
                
                # Match budgeted/unbudgeted projects
                if is_budgeted and project_type == "budgeted":
                    return workflow
                elif not is_budgeted and project_type == "unbudgeted":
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