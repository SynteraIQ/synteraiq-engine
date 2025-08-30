"""
Workflow Definition Service

Creates and manages workflow definitions based on business rules.
Handles budgeted vs unbudgeted approval flows.
"""

from typing import List, Dict, Any, Optional
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime
import logging
import json
import time

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core_platform.entities.workflow import WorkflowDefinition
from core_platform.utils.transaction import transactional
from core_platform.exceptions.workflow_exceptions import (
    WorkflowNotFoundException,
    WorkflowAlreadyExistsException,
    WorkflowValidationException,
    WorkflowTemplateException
)
from core_platform.utils.logging import get_logger, log_timing

logger = get_logger(__name__)


class WorkflowDefinitionService:
    """
    Service for managing workflow definitions.
    
    Creates predefined workflow definitions based on standard approval matrices:
    - Budgeted projects (with cross-utilization option)
    - Unbudgeted projects (with higher approval requirements)
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    @transactional()
    async def create_default_definitions(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID
    ) -> List[WorkflowDefinition]:
        """
        Create default workflow definitions for an account.
        
        Creates:
        1. Budgeted CapEx Approval Workflow
        2. Unbudgeted CapEx Approval Workflow
        3. Cross-Utilization Approval Workflow
        
        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            created_by: User creating the definitions
            
        Returns:
            List of created workflow definitions
        """
        definitions = []
        
        # 1. Budgeted CapEx Approval Workflow
        budgeted_def = await self.create_budgeted_workflow(
            account_id=account_id,
            workspace_id=workspace_id,
            created_by=created_by
        )
        definitions.append(budgeted_def)
        
        # 2. Unbudgeted CapEx Approval Workflow
        unbudgeted_def = await self.create_unbudgeted_workflow(
            account_id=account_id,
            workspace_id=workspace_id,
            created_by=created_by
        )
        definitions.append(unbudgeted_def)
        
        # 3. Cross-Utilization Workflow
        cross_util_def = await self.create_cross_utilization_workflow(
            account_id=account_id,
            workspace_id=workspace_id,
            created_by=created_by
        )
        definitions.append(cross_util_def)
        
        return definitions
    
    async def create_budgeted_workflow(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID
    ) -> WorkflowDefinition:
        """
        Create workflow definition for budgeted projects.
        
        Approval Matrix:
        - ≤ 5 Lacs: GM only
        - > 5 & ≤ 10 Lacs: GM → VP
        - > 10 & ≤ 15 Lacs: GM → VP → EVP
        - > 15 & ≤ 20 Lacs: GM → VP → EVP → Dy.CEO
        - > 20 Lacs: GM → VP → EVP → Dy.CEO → CEO
        """
        # Check if already exists
        existing = await self.get_workflow_by_slug(
            slug="budgeted-capex-approval",
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        if existing:
            logger.info(f"Budgeted workflow already exists for account {account_id}")
            return existing
        
        # Define the workflow schema
        schema_json = {
            "name": "Budgeted CapEx Approval",
            "description": "Approval workflow for budgeted capital expenditure proposals",
            "type": "capex_approval",
            "category": "budgeted",
            "version": "1.0.0",
            
            # Approval thresholds (in Lacs)
            "approval_matrix": [
                {
                    "min_amount": 0,
                    "max_amount": 5,
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48}
                    ]
                },
                {
                    "min_amount": 5,
                    "max_amount": 10,
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 72}
                    ]
                },
                {
                    "min_amount": 10,
                    "max_amount": 15,
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 72},
                        {"role": "EVP", "name": "Executive VP", "level": 3, "timeout_hours": 96}
                    ]
                },
                {
                    "min_amount": 15,
                    "max_amount": 20,
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 72},
                        {"role": "EVP", "name": "Executive VP", "level": 3, "timeout_hours": 96},
                        {"role": "DCEO", "name": "Deputy CEO", "level": 4, "timeout_hours": 120}
                    ]
                },
                {
                    "min_amount": 20,
                    "max_amount": None,  # No upper limit
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 72},
                        {"role": "EVP", "name": "Executive VP", "level": 3, "timeout_hours": 96},
                        {"role": "DCEO", "name": "Deputy CEO", "level": 4, "timeout_hours": 120},
                        {"role": "CEO", "name": "Chief Executive Officer", "level": 5, "timeout_hours": 168}
                    ]
                }
            ],
            
            # Budget validation rules
            "budget_rules": {
                "check_allocated_budget": True,
                "allow_cross_utilization": True,
                "cross_utilization_phases": [
                    {
                        "phase": 1,
                        "type": "intra_department",
                        "description": "Cross-utilization within same department",
                        "max_projects": 5,
                        "requires_hod_approval": True
                    },
                    {
                        "phase": 2,
                        "type": "inter_department",
                        "description": "Cross-utilization from another department",
                        "triggers_workflow": "cross-utilization-approval"
                    }
                ]
            },
            
            # Steps template (will be generated dynamically based on amount)
            "step_template": {
                "type": "approval",
                "required_approvers": 1,
                "allow_delegation": True,
                "allow_escalation": True,
                "escalation_percentage": 0.8,  # Escalate at 80% of timeout
                "parallel_approvals": []  # Can add Finance review as parallel
            },
            
            # Workflow settings
            "settings": {
                "auto_approve_below": 1,  # Auto-approve below 1 Lac if submitter is GM+
                "require_justification": True,
                "require_attachments": False,
                "allow_amount_modification": True,
                "max_amount_increase_percentage": 10,
                "notify_all_approvers": True,
                "show_in_ui": True
            }
        }
        
        # Create the workflow definition
        workflow_def = WorkflowDefinition(
            id=uuid4(),
            template_id=None,  # Will link to template later
            account_id=account_id,  # Required for tenant scoping
            workspace_id=workspace_id,
            name="Budgeted CapEx Approval",
            description="Standard approval workflow for budgeted capital expenditure proposals",
            workflow_type="capex_approval",
            is_active=True,
            definition=schema_json,  # Use 'definition' field for schema
            settings={
                "currency": "INR",
                "amount_unit": "lacs",
                "fiscal_year_start": 4,  # April
                "fiscal_year_end": 3,  # March
                "version": "1.0.0",
                "budgeted": True
            },
            created_by=created_by
        )
        
        self.session.add(workflow_def)
        # Don't commit here - let transaction handler manage it
        
        logger.info(f"Created budgeted workflow definition: {workflow_def.id}")
        return workflow_def
    
    async def create_unbudgeted_workflow(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID
    ) -> WorkflowDefinition:
        """
        Create workflow definition for unbudgeted projects.
        
        Approval Matrix (Higher thresholds):
        - ≤ 20 Lacs: GM → VP → EVP → Dy.CEO
        - > 20 & ≤ 50 Lacs: GM → VP → EVP → Dy.CEO → CEO
        - > 50 Lacs: GM → VP → EVP → Dy.CEO → CEO → MD/Committee
        """
        # Check if already exists
        existing = await self.get_workflow_by_slug(
            slug="unbudgeted-capex-approval",
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        if existing:
            logger.info(f"Unbudgeted workflow already exists for account {account_id}")
            return existing
        
        # Define the workflow schema for unbudgeted projects
        schema_json = {
            "name": "Unbudgeted CapEx Approval",
            "description": "Approval workflow for unbudgeted capital expenditure proposals (stricter requirements)",
            "type": "capex_approval",
            "category": "unbudgeted",
            "version": "1.0.0",
            
            # Stricter approval matrix for unbudgeted projects
            "approval_matrix": [
                {
                    "min_amount": 0,
                    "max_amount": 20,
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 72},
                        {"role": "EVP", "name": "Executive VP", "level": 3, "timeout_hours": 96},
                        {"role": "DCEO", "name": "Deputy CEO", "level": 4, "timeout_hours": 120}
                    ]
                },
                {
                    "min_amount": 20,
                    "max_amount": 50,
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 72},
                        {"role": "EVP", "name": "Executive VP", "level": 3, "timeout_hours": 96},
                        {"role": "DCEO", "name": "Deputy CEO", "level": 4, "timeout_hours": 120},
                        {"role": "CEO", "name": "Chief Executive Officer", "level": 5, "timeout_hours": 168}
                    ]
                },
                {
                    "min_amount": 50,
                    "max_amount": None,  # No upper limit
                    "levels": [
                        {"role": "GM", "name": "General Manager", "level": 1, "timeout_hours": 48},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 72},
                        {"role": "EVP", "name": "Executive VP", "level": 3, "timeout_hours": 96},
                        {"role": "DCEO", "name": "Deputy CEO", "level": 4, "timeout_hours": 120},
                        {"role": "CEO", "name": "Chief Executive Officer", "level": 5, "timeout_hours": 168},
                        {"role": "MD_COMMITTEE", "name": "MD/Investment Committee", "level": 6, "timeout_hours": 240}
                    ]
                }
            ],
            
            # No budget rules for unbudgeted projects
            "budget_rules": {
                "check_allocated_budget": False,  # No budget to check
                "require_strong_justification": True,
                "require_roi_analysis": True,
                "require_finance_review": True  # Mandatory finance review
            },
            
            # Steps template with additional validations
            "step_template": {
                "type": "approval",
                "required_approvers": 1,
                "allow_delegation": True,
                "allow_escalation": True,
                "escalation_percentage": 0.8,
                "parallel_approvals": [
                    {
                        "trigger_at_level": 2,  # Add Finance review at VP level
                        "role": "CFO",
                        "name": "Finance Review",
                        "type": "advisory",  # Non-blocking
                        "timeout_hours": 48
                    }
                ]
            },
            
            # Stricter workflow settings for unbudgeted
            "settings": {
                "auto_approve_below": 0,  # No auto-approval for unbudgeted
                "require_justification": True,
                "require_attachments": True,  # Mandatory attachments
                "require_business_case": True,
                "allow_amount_modification": False,  # Cannot change amount
                "notify_all_approvers": True,
                "send_reminders": True,
                "reminder_frequency_hours": 24,
                "show_in_ui": True,
                "highlight_as_unbudgeted": True  # Visual indicator
            }
        }
        
        # Create the workflow definition
        workflow_def = WorkflowDefinition(
            id=uuid4(),
            template_id=None,
            account_id=account_id,  # Required for tenant scoping
            workspace_id=workspace_id,
            name="Unbudgeted CapEx Approval",
            description="Stricter approval workflow for unbudgeted capital expenditure proposals",
            workflow_type="capex_approval",  # Same type, different category in definition
            is_active=True,
            definition=schema_json,  # Use 'definition' field for schema
            settings={
                "currency": "INR",
                "amount_unit": "lacs",
                "fiscal_year_start": 4,
                "fiscal_year_end": 3,
                "unbudgeted_flag": True,
                "version": "1.0.0"
            },
            created_by=created_by
        )
        
        self.session.add(workflow_def)
        # Don't commit here - let transaction handler manage it
        
        logger.info(f"Created unbudgeted workflow definition: {workflow_def.id}")
        return workflow_def
    
    async def create_cross_utilization_workflow(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID
    ) -> WorkflowDefinition:
        """
        Create workflow definition for cross-utilization approvals.
        
        Triggered when:
        - Intra-department reallocation needs HoD approval
        - Inter-department reallocation needs both HoDs + higher approval
        """
        # Check if already exists
        existing = await self.get_workflow_by_slug(
            slug="cross-utilization-approval",
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        if existing:
            logger.info(f"Cross-utilization workflow already exists for account {account_id}")
            return existing
        
        schema_json = {
            "name": "Cross-Utilization Approval",
            "description": "Approval workflow for budget reallocation between projects/departments",
            "type": "budget_reallocation",
            "category": "cross_utilization",
            "version": "1.0.0",
            
            "reallocation_types": [
                {
                    "type": "intra_department",
                    "name": "Within Department Reallocation",
                    "levels": [
                        {"role": "HOD", "name": "Head of Department", "level": 1, "timeout_hours": 24},
                        {"role": "VP", "name": "Vice President", "level": 2, "timeout_hours": 48}
                    ]
                },
                {
                    "type": "inter_department",
                    "name": "Cross-Department Reallocation",
                    "levels": [
                        {"role": "HOD_SOURCE", "name": "Source Dept HoD", "level": 1, "timeout_hours": 24},
                        {"role": "HOD_TARGET", "name": "Target Dept HoD", "level": 2, "timeout_hours": 24},
                        {"role": "CFO", "name": "Chief Financial Officer", "level": 3, "timeout_hours": 48},
                        {"role": "CEO", "name": "Chief Executive Officer", "level": 4, "timeout_hours": 72}
                    ]
                }
            ],
            
            "validation_rules": {
                "max_reallocation_percentage": 50,  # Max 50% of project budget
                "max_donor_projects": 5,  # Max 5 projects can donate
                "require_justification": True,
                "require_impact_analysis": True,
                "validate_project_criticality": True,
                "prevent_critical_project_donation": True
            },
            
            "settings": {
                "show_budget_impact": True,
                "show_timeline_impact": True,
                "require_compensatory_plan": True,
                "notify_project_managers": True,
                "audit_trail": True
            }
        }
        
        workflow_def = WorkflowDefinition(
            id=uuid4(),
            template_id=None,
            account_id=account_id,  # Required for tenant scoping
            workspace_id=workspace_id,
            name="Cross-Utilization Approval",
            description="Workflow for approving budget reallocation between projects and departments",
            workflow_type="capex_approval",  # Same type, different category in definition
            is_active=True,
            definition=schema_json,  # Use 'definition' field for schema
            settings={
                "currency": "INR",
                "amount_unit": "lacs",
                "version": "1.0.0"
            },
            created_by=created_by
        )
        
        self.session.add(workflow_def)
        # Don't commit here - let transaction handler manage it
        
        logger.info(f"Created cross-utilization workflow definition: {workflow_def.id}")
        return workflow_def
    
    async def get_workflow_by_slug(
        self,
        slug: str,
        account_id: UUID,
        workspace_id: UUID
    ) -> Optional[WorkflowDefinition]:
        """Get workflow definition by name (acting as slug)."""
        # WorkflowDefinition doesn't have slug, so we use name
        # Convert slug format to name format (e.g., "budgeted-capex-approval" -> "Budgeted CapEx Approval")
        name_mapping = {
            "budgeted-capex-approval": "Budgeted CapEx Approval",
            "unbudgeted-capex-approval": "Unbudgeted CapEx Approval",
            "cross-utilization-approval": "Cross-Utilization Approval"
        }
        
        name = name_mapping.get(slug, slug.replace("-", " ").title())
        
        stmt = select(WorkflowDefinition).where(
            and_(
                WorkflowDefinition.name == name,
                WorkflowDefinition.workspace_id == workspace_id,
                WorkflowDefinition.is_active == True
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_appropriate_workflow(
        self,
        account_id: UUID,
        workspace_id: UUID,
        amount: Decimal,
        is_budgeted: bool,
        has_allocated_budget: bool = False,
        allocated_budget: Optional[Decimal] = None
    ) -> WorkflowDefinition:
        """
        Determine which workflow to use based on proposal characteristics.
        
        Logic:
        1. If unbudgeted → Use unbudgeted workflow
        2. If budgeted and requested ≤ allocated → Use budgeted workflow
        3. If budgeted but requested > allocated → Use budgeted + trigger cross-utilization
        
        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            amount: Requested amount
            is_budgeted: Whether project is in AOP
            has_allocated_budget: Whether budget is allocated
            allocated_budget: Allocated budget amount
            
        Returns:
            Appropriate workflow definition
        """
        # Determine which workflow to use
        if not is_budgeted:
            # Unbudgeted project - use stricter workflow
            workflow_slug = "unbudgeted-capex-approval"
            logger.info(f"Using unbudgeted workflow for amount {amount}")
        else:
            # Budgeted project - check if within allocation
            if has_allocated_budget and allocated_budget:
                if amount <= allocated_budget:
                    # Within budget - normal workflow
                    workflow_slug = "budgeted-capex-approval"
                    logger.info(f"Using budgeted workflow for amount {amount} (within allocation {allocated_budget})")
                else:
                    # Over budget - will need cross-utilization
                    workflow_slug = "budgeted-capex-approval"
                    logger.warning(f"Amount {amount} exceeds allocation {allocated_budget}, will trigger cross-utilization")
            else:
                # Budgeted but no allocation info - use normal workflow
                workflow_slug = "budgeted-capex-approval"
                logger.info(f"Using budgeted workflow for amount {amount} (no allocation info)")
        
        # Get the workflow definition
        workflow = await self.get_workflow_by_slug(
            slug=workflow_slug,
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        if not workflow:
            # Create default if not exists
            logger.info(f"Workflow {workflow_slug} not found, creating defaults")
            definitions = await self.create_default_definitions(
                account_id=account_id,
                workspace_id=workspace_id,
                created_by=account_id  # System creation
            )
            
            # Find the one we need (WorkflowDefinition doesn't have slug, use name)
            for def_item in definitions:
                # Check if name matches the slug pattern (e.g., "Budgeted CapEx Approval" for "budgeted-capex")
                if workflow_slug == "budgeted-capex" and "Budgeted" in def_item.name:
                    workflow = def_item
                    break
                elif workflow_slug == "unbudgeted-capex" and "Unbudgeted" in def_item.name:
                    workflow = def_item
                    break
                elif workflow_slug == "cross-utilization" and "Cross-Utilization" in def_item.name:
                    workflow = def_item
                    break
        
        return workflow
    
    def extract_approval_levels(
        self,
        workflow_def: WorkflowDefinition,
        amount: Decimal
    ) -> List[Dict[str, Any]]:
        """
        Extract approval levels from workflow definition based on amount.
        
        FIXED: Now properly returns only the approval levels needed for the specific amount,
        not all levels defined in the range.
        
        Args:
            workflow_def: Workflow definition
            amount: Proposal amount in base currency
            
        Returns:
            List of approval levels to execute
        """
        # Amount is already stored in Lacs in the database
        amount_in_lacs = float(amount)
        
        # Get approval matrix from definition field (fixed from schema_json)
        approval_matrix = workflow_def.definition.get("approval_matrix", [])
        
        # Find the matching threshold range
        for threshold in approval_matrix:
            min_amt = threshold.get("min_amount", 0)
            max_amt = threshold.get("max_amount")
            
            # Check if amount falls within this specific range
            if min_amt <= amount_in_lacs:
                if max_amt is None or amount_in_lacs <= max_amt:
                    # Return levels for THIS specific range only
                    return threshold.get("levels", [])
        
        # Fallback to highest threshold if no match
        if approval_matrix:
            return approval_matrix[-1].get("levels", [])
        
        return []
    
    async def needs_cross_utilization(
        self,
        amount: Decimal,
        allocated_budget: Optional[Decimal],
        available_budget: Optional[Decimal]
    ) -> bool:
        """
        Check if cross-utilization workflow should be triggered.
        
        Args:
            amount: Requested amount
            allocated_budget: Budget allocated to project
            available_budget: Currently available budget
            
        Returns:
            True if cross-utilization needed
        """
        if not allocated_budget:
            return False
        
        # Use available budget if provided, else use allocated
        budget_to_check = available_budget if available_budget is not None else allocated_budget
        
        return amount > budget_to_check
    
    async def get_workspace_definitions(
        self,
        workspace_id: UUID,
        only_active: bool = True
    ) -> List[WorkflowDefinition]:
        """
        Get all workflow definitions for a workspace.
        
        Args:
            workspace_id: Workspace ID
            only_active: Only return active workflows
            
        Returns:
            List of workflow definitions
        """
        from sqlalchemy import select
        
        stmt = select(WorkflowDefinition).where(
            WorkflowDefinition.workspace_id == workspace_id
        )
        
        if only_active:
            stmt = stmt.where(WorkflowDefinition.is_active == True)
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def create_from_template(
        self,
        template: Any,  # WorkflowTemplate type
        workspace_id: UUID,
        created_by: UUID,
        config_overrides: Optional[Dict[str, Any]] = None
    ) -> WorkflowDefinition:
        """
        Create a workflow definition from a template.
        
        Args:
            template: Workflow template
            workspace_id: Workspace to create definition in
            created_by: User creating the definition
            config_overrides: Optional config overrides
            
        Returns:
            Created workflow definition
        """
        from uuid import uuid4
        
        # Check if already exists by name (since WorkflowDefinition doesn't have slug)
        from sqlalchemy import select
        stmt = select(WorkflowDefinition).where(
            WorkflowDefinition.workspace_id == workspace_id,
            WorkflowDefinition.name == template.name
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if existing:
            logger.info(f"Workflow definition from template {template.slug} already exists")
            return existing
        
        # Merge configurations
        config = template.default_config or {}
        if config_overrides:
            config.update(config_overrides)
        
        # Create definition from template
        definition = WorkflowDefinition(
            id=uuid4(),
            template_id=template.id,
            account_id=template.account_id,  # Must set account_id from template
            workspace_id=workspace_id,
            name=template.name,
            description=template.description,
            workflow_type="capex_approval" if template.category == "capex" else "custom",
            is_active=True,
            definition={
                "template_id": str(template.id),
                "template_version": template.version,
                "schema": template.template_schema
            },
            settings=config,
            created_by=created_by
        )
        
        self.session.add(definition)
        # Don't commit here - let transaction handler manage it
        
        # Track usage
        if hasattr(template, 'increment_usage'):
            template.increment_usage()
        
        logger.info(f"Created workflow definition from template: {definition.id}")
        return definition
    
    async def update_from_template(
        self,
        definition_id: UUID,
        template: Any,  # WorkflowTemplate type
        updated_by: UUID
    ) -> WorkflowDefinition:
        """
        Update a workflow definition from its template.
        
        Args:
            definition_id: Definition to update
            template: Updated template
            updated_by: User performing update
            
        Returns:
            Updated workflow definition
        """
        from sqlalchemy import select
        
        stmt = select(WorkflowDefinition).where(WorkflowDefinition.id == definition_id)
        result = await self.session.execute(stmt)
        definition = result.scalar_one_or_none()
        
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        # Update definition from template
        definition.definition = {
            "template_id": str(template.id),
            "template_version": template.version,
            "schema": template.template_schema
        }
        # Version is now an integer from VersionedEntityMixin
        definition.version = template.version if isinstance(template.version, int) else 1
        definition.updated_by = updated_by
        
        # Don't commit here - let transaction handler manage it
        
        logger.info(f"Updated workflow definition {definition_id} from template")
        return definition