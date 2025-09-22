"""
Workflow Template Service

Manages versioned, reusable workflow templates.
Templates define the structure, definitions use them with specific configurations.
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4
from datetime import datetime
import logging
import json

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.entities.workflow import WorkflowTemplate
from core_platform.repositories import WorkflowTemplateRepository
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

# Configuration constants
DEFAULT_TEMPLATE_VERSION = "1.0.0"
MAX_TEMPLATE_NAME_LENGTH = 100
MAX_TEMPLATE_DESCRIPTION_LENGTH = 500
VALID_VERSION_TYPES = ["major", "minor", "patch"]
VALID_TEMPLATE_CATEGORIES = ["finance/capex", "finance/budget", "hr/approval", "legal/contract"]
MAX_APPROVAL_TIMEOUT_HOURS = 240  # 10 days
DEFAULT_APPROVAL_TIMEOUT_HOURS = 48
MAX_REALLOCATION_PROJECTS = 5
MAX_DONATION_PERCENTAGE = 50
MAX_REVISIONS_ALLOWED = 2
JUSTIFICATION_MIN_LENGTH = 500


class WorkflowTemplateService(BaseService):
    """
    Service for managing workflow templates.
    
    Templates are versioned, reusable workflow blueprints:
    - WF_CAPEX_BUDGETED: Budgeted project approval with cross-utilization
    - WF_CAPEX_UNBUDGETED: Unbudgeted project approval (stricter)
    - ACT_XUTIL: Reusable cross-utilization activity
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._repository = WorkflowTemplateRepository(session)
    
    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowTemplateService"
    
    @transactional()
    async def create_core_templates(
        self,
        account_id: UUID,
        created_by: UUID
    ) -> ServiceResult[List[WorkflowTemplate]]:
        """
        Create core workflow templates for CapEx approvals.

        Returns:
            List of created templates
        """
        templates = []

        # Check if templates already exist for this account
        from sqlalchemy import select, and_
        from core_platform.entities.workflow.workflow_template import WorkflowTemplate

        # 1. Create budgeted CapEx template if it doesn't exist
        existing_budgeted = await self.session.execute(
            select(WorkflowTemplate).where(
                and_(
                    WorkflowTemplate.account_id == account_id,
                    WorkflowTemplate.slug == "wf-capex-budgeted"
                )
            )
        )
        if not existing_budgeted.scalar_one_or_none():
            budgeted = await self.create_budgeted_capex_template(
                account_id=account_id,
                created_by=created_by
            )
            templates.append(budgeted)
        else:
            logger.info(f"Budgeted CapEx template already exists for account {account_id}")

        # 2. Create unbudgeted CapEx template if it doesn't exist
        existing_unbudgeted = await self.session.execute(
            select(WorkflowTemplate).where(
                and_(
                    WorkflowTemplate.account_id == account_id,
                    WorkflowTemplate.slug == "wf-capex-unbudgeted"
                )
            )
        )
        if not existing_unbudgeted.scalar_one_or_none():
            unbudgeted = await self.create_unbudgeted_capex_template(
                account_id=account_id,
                created_by=created_by
            )
            templates.append(unbudgeted)
        else:
            logger.info(f"Unbudgeted CapEx template already exists for account {account_id}")

        # 3. Create cross-utilization activity template if it doesn't exist
        existing_xutil = await self.session.execute(
            select(WorkflowTemplate).where(
                and_(
                    WorkflowTemplate.account_id == account_id,
                    WorkflowTemplate.slug == "act-xutil"
                )
            )
        )
        if not existing_xutil.scalar_one_or_none():
            xutil = await self.create_cross_utilization_activity(
                account_id=account_id,
                created_by=created_by
            )
            templates.append(xutil)
        else:
            logger.info(f"Cross-utilization activity template already exists for account {account_id}")

        return ServiceResult.success_result(
            message=f"Created {len(templates)} core workflow templates",
            data=templates,
            metadata={
                "account_id": str(account_id),
                "templates_created": len(templates),
                "template_types": ["budgeted_capex", "unbudgeted_capex", "cross_utilization"]
            }
        )
    
    async def create_budgeted_capex_template(
        self,
        account_id: UUID,
        created_by: UUID
    ) -> WorkflowTemplate:
        """
        Create WF_CAPEX_BUDGETED template.
        
        Features:
        - Standard approval matrix based on amount
        - Budget validation against allocated budget
        - Automatic cross-utilization trigger if over budget
        - Phase 1: Same department reallocation
        - Phase 2: Cross-department if shortfall remains
        """
        template_schema = {
            "template_code": "WF_CAPEX_BUDGETED",
            "name": "Budgeted CapEx Approval Workflow",
            "description": "Approval workflow for budgeted projects with automatic cross-utilization",
            "version": DEFAULT_TEMPLATE_VERSION,
            "category": "finance/capex",
            
            # Workflow structure
            "workflow": {
                "start": "check_budget",
                
                "activities": [
                    {
                        "id": "check_budget",
                        "type": "decision",
                        "name": "Check Budget Availability",
                        "description": "Validate if requested amount is within allocated budget",
                        "decision_rule": {
                            "condition": "requested_amount <= allocated_budget",
                            "true_branch": "approval_matrix",
                            "false_branch": "trigger_cross_util"
                        }
                    },
                    
                    {
                        "id": "trigger_cross_util",
                        "type": "subprocess",
                        "name": "Trigger Cross-Utilization",
                        "description": "Initiate budget reallocation process",
                        "subprocess": "ACT_XUTIL",
                        "params": {
                            "shortfall": "requested_amount - allocated_budget",
                            "department_id": "proposal.department_id",
                            "project_id": "proposal.aop_project_id"
                        },
                        "on_success": "approval_matrix",
                        "on_failure": "reject_insufficient_budget"
                    },
                    
                    {
                        "id": "approval_matrix",
                        "type": "dynamic_sequence",
                        "name": "Execute Approval Matrix",
                        "description": "Generate and execute approval steps based on amount",
                        "generator": "generate_approval_steps_from_matrix",
                        "matrix": [
                            {
                                "range": [0, 5],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48}
                                ]
                            },
                            {
                                "range": [5, 10],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48},
                                    {"level": 2, "role": "VP", "name": "Vice President", "timeout": 72}
                                ]
                            },
                            {
                                "range": [10, 15],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48},
                                    {"level": 2, "role": "VP", "name": "Vice President", "timeout": 72},
                                    {"level": 3, "role": "EVP", "name": "Executive VP", "timeout": 96}
                                ]
                            },
                            {
                                "range": [15, 20],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48},
                                    {"level": 2, "role": "VP", "name": "Vice President", "timeout": 72},
                                    {"level": 3, "role": "EVP", "name": "Executive VP", "timeout": 96},
                                    {"level": 4, "role": "DCEO", "name": "Deputy CEO", "timeout": 120}
                                ]
                            },
                            {
                                "range": [20, None],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48},
                                    {"level": 2, "role": "VP", "name": "Vice President", "timeout": 72},
                                    {"level": 3, "role": "EVP", "name": "Executive VP", "timeout": 96},
                                    {"level": 4, "role": "DCEO", "name": "Deputy CEO", "timeout": 120},
                                    {"level": 5, "role": "CEO", "name": "Chief Executive Officer", "timeout": 168}
                                ]
                            }
                        ],
                        "on_approve": "complete_approval",
                        "on_reject": "reject_proposal"
                    },
                    
                    {
                        "id": "complete_approval",
                        "type": "end",
                        "name": "Approval Complete",
                        "status": "approved",
                        "update_proposal": {
                            "status": "approved",
                            "approved_at": "current_timestamp",
                            "approved_by": "last_approver"
                        }
                    },
                    
                    {
                        "id": "reject_proposal",
                        "type": "end",
                        "name": "Proposal Rejected",
                        "status": "rejected",
                        "update_proposal": {
                            "status": "rejected",
                            "rejected_at": "current_timestamp",
                            "rejected_by": "rejector"
                        }
                    },
                    
                    {
                        "id": "reject_insufficient_budget",
                        "type": "end",
                        "name": "Insufficient Budget",
                        "status": "rejected",
                        "reason": "Unable to secure sufficient budget through reallocation"
                    }
                ]
            },
            
            # Configuration
            "config": {
                "allow_parallel_approvals": False,
                "allow_delegation": True,
                "allow_escalation": True,
                "track_sla": True,
                "send_notifications": True,
                "audit_trail": True
            },
            
            # Input requirements
            "inputs": [
                {"name": "proposal_id", "type": "uuid", "required": True},
                {"name": "requested_amount", "type": "decimal", "required": True},
                {"name": "allocated_budget", "type": "decimal", "required": True},
                {"name": "department_id", "type": "uuid", "required": True},
                {"name": "aop_project_id", "type": "uuid", "required": True}
            ],
            
            # Output schema
            "outputs": [
                {"name": "approval_status", "type": "string"},
                {"name": "final_approved_amount", "type": "decimal"},
                {"name": "cross_util_applied", "type": "boolean"},
                {"name": "reallocation_details", "type": "object"}
            ]
        }
        
        template = WorkflowTemplate(
            account_id=account_id,
            slug="wf-capex-budgeted",
            name="WF_CAPEX_BUDGETED",
            description="Budgeted CapEx approval with cross-utilization support",
            domain="finance",
            category="capex",
            template_schema=template_schema,
            created_by=created_by,
            is_published=True  # Mark as published so it can be found
        )
        
        created_template = await self._repository.create(
            account_id=template.account_id,
            slug=template.slug,
            name=template.name,
            description=template.description,
            domain=template.domain,
            category=template.category,
            template_schema=template.template_schema,
            version=template.version,
            created_by=template.created_by,
            is_published=template.is_published
        )
        
        logger.info(
            "Created WF_CAPEX_BUDGETED template",
            extra={
                "template_id": str(created_template.id),
                "template_slug": created_template.slug,
                "account_id": str(account_id)
            }
        )
        return created_template
    
    async def create_unbudgeted_capex_template(
        self,
        account_id: UUID,
        created_by: UUID
    ) -> WorkflowTemplate:
        """
        Create WF_CAPEX_UNBUDGETED template.
        
        Features:
        - Stricter approval requirements
        - Six-level approval matrix
        - MD/Committee for >50L
        - Mandatory finance review
        - No cross-utilization (no budget to reallocate)
        """
        template_schema = {
            "template_code": "WF_CAPEX_UNBUDGETED",
            "name": "Unbudgeted CapEx Approval Workflow",
            "description": "Stricter approval workflow for unbudgeted projects",
            "version": DEFAULT_TEMPLATE_VERSION,
            "category": "finance/capex",
            
            "workflow": {
                "start": "validate_justification",
                
                "activities": [
                    {
                        "id": "validate_justification",
                        "type": "validation",
                        "name": "Validate Business Justification",
                        "description": "Ensure strong justification for unbudgeted expense",
                        "validations": [
                            {"field": "justification", "required": True, "min_length": JUSTIFICATION_MIN_LENGTH},
                            {"field": "roi_analysis", "required": True},
                            {"field": "attachments", "required": True, "min_count": 1}
                        ],
                        "on_valid": "approval_matrix",
                        "on_invalid": "reject_incomplete"
                    },
                    
                    {
                        "id": "approval_matrix",
                        "type": "dynamic_sequence",
                        "name": "Execute Strict Approval Matrix",
                        "description": "Six-level approval for unbudgeted projects",
                        "generator": "generate_approval_steps_from_matrix",
                        "matrix": [
                            {
                                "range": [0, 20],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48},
                                    {"level": 2, "role": "VP", "name": "Vice President", "timeout": 72},
                                    {"level": 3, "role": "EVP", "name": "Executive VP", "timeout": 96},
                                    {"level": 4, "role": "DCEO", "name": "Deputy CEO", "timeout": 120}
                                ]
                            },
                            {
                                "range": [20, 50],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48},
                                    {"level": 2, "role": "VP", "name": "Vice President", "timeout": 72},
                                    {"level": 3, "role": "EVP", "name": "Executive VP", "timeout": 96},
                                    {"level": 4, "role": "DCEO", "name": "Deputy CEO", "timeout": 120},
                                    {"level": 5, "role": "CEO", "name": "Chief Executive Officer", "timeout": 168}
                                ]
                            },
                            {
                                "range": [50, None],
                                "steps": [
                                    {"level": 1, "role": "GM", "name": "General Manager", "timeout": 48},
                                    {"level": 2, "role": "VP", "name": "Vice President", "timeout": 72},
                                    {"level": 3, "role": "EVP", "name": "Executive VP", "timeout": 96},
                                    {"level": 4, "role": "DCEO", "name": "Deputy CEO", "timeout": 120},
                                    {"level": 5, "role": "CEO", "name": "Chief Executive Officer", "timeout": 168},
                                    {"level": 6, "role": "MD_COMMITTEE", "name": "MD/Investment Committee", "timeout": 240}
                                ]
                            }
                        ],
                        "parallel_activities": [
                            {
                                "trigger_at_level": 2,
                                "activity": {
                                    "id": "finance_review",
                                    "type": "approval",
                                    "role": "CFO",
                                    "name": "Finance Review",
                                    "is_advisory": True,
                                    "timeout": 48
                                }
                            }
                        ],
                        "on_approve": "complete_approval",
                        "on_reject": "reject_proposal"
                    },
                    
                    {
                        "id": "complete_approval",
                        "type": "end",
                        "name": "Approval Complete",
                        "status": "approved"
                    },
                    
                    {
                        "id": "reject_proposal",
                        "type": "end",
                        "name": "Proposal Rejected",
                        "status": "rejected"
                    },
                    
                    {
                        "id": "reject_incomplete",
                        "type": "end",
                        "name": "Incomplete Submission",
                        "status": "rejected",
                        "reason": "Missing required justification/documentation"
                    }
                ]
            },
            
            "config": {
                "strict_mode": True,
                "require_unanimous": False,
                "allow_revision": True,
                "max_revisions": MAX_REVISIONS_ALLOWED,
                "highlight_unbudgeted": True,
                "escalate_on_timeout": True
            },
            
            "inputs": [
                {"name": "proposal_id", "type": "uuid", "required": True},
                {"name": "requested_amount", "type": "decimal", "required": True},
                {"name": "justification", "type": "text", "required": True},
                {"name": "roi_analysis", "type": "object", "required": True},
                {"name": "attachments", "type": "array", "required": True}
            ]
        }
        
        template = WorkflowTemplate(
            account_id=account_id,
            slug="wf-capex-unbudgeted",
            name="WF_CAPEX_UNBUDGETED",
            description="Unbudgeted CapEx approval with strict requirements",
            domain="finance",
            category="capex",
            template_schema=template_schema,
            created_by=created_by,
            is_published=True  # Mark as published so it can be found
        )
        
        created_template = await self._repository.create(
            account_id=template.account_id,
            slug=template.slug,
            name=template.name,
            description=template.description,
            domain=template.domain,
            category=template.category,
            template_schema=template.template_schema,
            version=template.version,
            created_by=template.created_by,
            is_published=template.is_published
        )
        
        logger.info(
            "Created WF_CAPEX_UNBUDGETED template",
            extra={
                "template_id": str(created_template.id),
                "template_slug": created_template.slug,
                "account_id": str(account_id)
            }
        )
        return created_template
    
    async def create_cross_utilization_activity(
        self,
        account_id: UUID,
        created_by: UUID
    ) -> WorkflowTemplate:
        """
        Create ACT_XUTIL - Reusable cross-utilization activity.
        
        This is a subprocess that can be embedded in other workflows.
        
        Features:
        - Phase 1: Same department reallocation (max 5 projects)
        - Phase 2: Cross-department if shortfall persists
        - Budget impact calculation
        - Approval routing based on reallocation type
        """
        template_schema = {
            "template_code": "ACT_XUTIL",
            "name": "Cross-Utilization Activity",
            "description": "Reusable activity for budget reallocation",
            "version": DEFAULT_TEMPLATE_VERSION,
            "category": "finance/budget",
            "type": "subprocess",  # This is a subprocess, not a full workflow
            
            "activity": {
                "start": "calculate_shortfall",
                
                "steps": [
                    {
                        "id": "calculate_shortfall",
                        "type": "calculation",
                        "name": "Calculate Budget Shortfall",
                        "description": "Determine how much additional budget is needed",
                        "formula": "shortfall = requested_amount - available_budget",
                        "next": "phase1_selection"
                    },
                    
                    {
                        "id": "phase1_selection",
                        "type": "user_task",
                        "name": "Select Donor Projects (Same Dept)",
                        "description": "HoD selects up to 5 projects for reallocation",
                        "assignee": "department_hod",
                        "ui_component": "ProjectReallocationSelector",
                        "constraints": {
                            "max_projects": MAX_REALLOCATION_PROJECTS,
                            "department_filter": "same_as_requester",
                            "exclude_critical": True,
                            "show_available_budget": True,
                            "max_donation_percentage": MAX_DONATION_PERCENTAGE
                        },
                        "timeout": DEFAULT_APPROVAL_TIMEOUT_HOURS,
                        "on_complete": "validate_phase1",
                        "on_timeout": "escalate_to_phase2"
                    },
                    
                    {
                        "id": "validate_phase1",
                        "type": "validation",
                        "name": "Validate Phase 1 Reallocation",
                        "description": "Check if sufficient budget secured",
                        "validations": [
                            {
                                "rule": "total_reallocated >= shortfall",
                                "on_true": "phase1_approval",
                                "on_false": "phase2_decision"
                            }
                        ]
                    },
                    
                    {
                        "id": "phase1_approval",
                        "type": "approval",
                        "name": "Approve Same-Dept Reallocation",
                        "description": "HoD approves the reallocation",
                        "approvers": [
                            {"role": "HOD", "department": "source_department"},
                            {"role": "VP", "department": "source_department"}
                        ],
                        "on_approve": "execute_reallocation",
                        "on_reject": "cancel_reallocation"
                    },
                    
                    {
                        "id": "phase2_decision",
                        "type": "decision",
                        "name": "Proceed to Cross-Department?",
                        "description": "Decide whether to request from other departments",
                        "assignee": "department_vp",
                        "options": [
                            {"label": "Request from other departments", "value": "proceed", "next": "phase2_selection"},
                            {"label": "Cancel request", "value": "cancel", "next": "cancel_reallocation"}
                        ],
                        "timeout": 24
                    },
                    
                    {
                        "id": "phase2_selection",
                        "type": "user_task",
                        "name": "Select Donor Projects (Cross-Dept)",
                        "description": "Select projects from other departments",
                        "assignee": "finance_controller",
                        "ui_component": "CrossDepartmentReallocationSelector",
                        "constraints": {
                            "max_projects": MAX_REALLOCATION_PROJECTS,
                            "department_filter": "different_from_requester",
                            "require_justification": True,
                            "show_department_impact": True
                        },
                        "timeout": 72,
                        "on_complete": "phase2_approval",
                        "on_timeout": "cancel_reallocation"
                    },
                    
                    {
                        "id": "phase2_approval",
                        "type": "parallel_approval",
                        "name": "Cross-Department Approval",
                        "description": "Multiple approvals for cross-department reallocation",
                        "approvers": [
                            {"role": "HOD", "department": "source_department", "name": "Requesting HoD"},
                            {"role": "HOD", "department": "donor_department", "name": "Donor HoD"},
                            {"role": "CFO", "name": "Chief Financial Officer"},
                            {"role": "CEO", "name": "Chief Executive Officer", "if_amount_above": 20}
                        ],
                        "require_all": True,
                        "on_approve": "execute_reallocation",
                        "on_reject": "cancel_reallocation"
                    },
                    
                    {
                        "id": "execute_reallocation",
                        "type": "system_task",
                        "name": "Execute Budget Reallocation",
                        "description": "Update budget allocations in system",
                        "actions": [
                            "reduce_donor_budgets",
                            "increase_recipient_budget",
                            "create_audit_trail",
                            "notify_affected_projects"
                        ],
                        "next": "complete_success"
                    },
                    
                    {
                        "id": "complete_success",
                        "type": "end",
                        "name": "Reallocation Successful",
                        "status": "success",
                        "outputs": {
                            "reallocation_completed": True,
                            "final_budget": "original_budget + reallocated_amount",
                            "donor_projects": "list_of_donor_projects",
                            "reallocation_type": "same_dept|cross_dept"
                        }
                    },
                    
                    {
                        "id": "cancel_reallocation",
                        "type": "end",
                        "name": "Reallocation Cancelled",
                        "status": "cancelled",
                        "outputs": {
                            "reallocation_completed": False,
                            "reason": "cancelled_by_user|timeout|rejected"
                        }
                    },
                    
                    {
                        "id": "escalate_to_phase2",
                        "type": "system_task",
                        "name": "Auto-escalate to Phase 2",
                        "description": "Timeout in Phase 1, escalate to cross-department",
                        "next": "phase2_selection"
                    }
                ]
            },
            
            "config": {
                "reusable": True,
                "can_embed": True,
                "track_impact": True,
                "maintain_audit_trail": True,
                "notify_stakeholders": True
            },
            
            "inputs": [
                {"name": "shortfall", "type": "decimal", "required": True},
                {"name": "department_id", "type": "uuid", "required": True},
                {"name": "project_id", "type": "uuid", "required": True},
                {"name": "requester_id", "type": "uuid", "required": True}
            ],
            
            "outputs": [
                {"name": "reallocation_completed", "type": "boolean"},
                {"name": "reallocated_amount", "type": "decimal"},
                {"name": "donor_projects", "type": "array"},
                {"name": "reallocation_type", "type": "string"}
            ]
        }
        
        template = WorkflowTemplate(
            account_id=account_id,
            slug="act-xutil",
            name="ACT_XUTIL",
            description="Cross-utilization subprocess for budget reallocation",
            domain="finance",
            category="budget",
            template_schema=template_schema,
            created_by=created_by,
            is_published=True  # Mark as published so it can be found
        )
        
        created_template = await self._repository.create(
            account_id=template.account_id,
            slug=template.slug,
            name=template.name,
            description=template.description,
            domain=template.domain,
            category=template.category,
            template_schema=template.template_schema,
            version=template.version,
            created_by=template.created_by,
            is_published=template.is_published
        )
        
        logger.info(
            "Created ACT_XUTIL activity template",
            extra={
                "template_id": str(created_template.id),
                "template_slug": created_template.slug,
                "account_id": str(account_id)
            }
        )
        return created_template
    
    async def get_template_by_code(
        self,
        template_code: str,
        account_id: UUID,
        version: Optional[str] = None
    ) -> ServiceResult[Optional[WorkflowTemplate]]:
        """Get workflow template by code and optional version."""
        stmt = select(WorkflowTemplate).where(
            and_(
                WorkflowTemplate.name == template_code,
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.is_active == True
            )
        )
        
        if version:
            stmt = stmt.where(WorkflowTemplate.version == version)
        else:
            # Get latest version
            stmt = stmt.order_by(WorkflowTemplate.created_at.desc())
        
        try:
            result = await self.session.execute(stmt.limit(1))
            template = result.scalar_one_or_none()
            
            if template:
                return ServiceResult.success_result(
                    message="Template found",
                    data=template,
                    metadata={"template_code": template_code, "version": version or "latest"}
                )
            else:
                return ServiceResult.error_result(
                    message="Template not found",
                    errors=[f"No template found with code '{template_code}'"],
                    metadata={"template_code": template_code, "account_id": str(account_id)}
                )
        except Exception as e:
            logger.error(
                "Error retrieving template by code",
                extra={"template_code": template_code, "account_id": str(account_id), "error": str(e)},
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to retrieve template",
                errors=[str(e)],
                metadata={"template_code": template_code}
            )
    
    @transactional()
    async def create_new_version(
        self,
        template_id: UUID,
        changes: Dict[str, Any],
        created_by: UUID,
        version_type: str = "minor"
    ) -> ServiceResult[WorkflowTemplate]:
        """
        Create a new version of an existing template.
        
        Args:
            template_id: ID of template to version
            changes: Changes to apply to new version
            created_by: User creating new version
            version_type: Type[Any]of version bump
            
        Returns:
            New template version
        """
        try:
            # Validate version type
            if version_type not in VALID_VERSION_TYPES:
                return ServiceResult.error_result(
                    message="Invalid version type",
                    errors=[f"Version type must be one of: {VALID_VERSION_TYPES}"],
                    metadata={"provided_version_type": version_type}
                )
            
            # Get existing template
            existing = await self._repository.get_by_id(template_id)
            if not existing:
                return ServiceResult.error_result(
                    message="Template not found",
                    errors=[f"Template {template_id} not found"],
                    metadata={"template_id": str(template_id)}
                )
            
            # Parse and increment version
            version_parts = existing.version.split('.')
            major = int(version_parts[0])
            minor = int(version_parts[1]) if len(version_parts) > 1 else 0
            patch = int(version_parts[2]) if len(version_parts) > 2 else 0
            
            if version_type == "major":
                major += 1
                minor = 0
                patch = 0
            elif version_type == "minor":
                minor += 1
                patch = 0
            else:  # patch
                patch += 1
            
            new_version = f"{major}.{minor}.{patch}"
            
            # Create new template version
            new_template = WorkflowTemplate(
                id=uuid4(),
                account_id=existing.account_id,
                slug=existing.slug,
                name=existing.name,
                description=changes.get('description', existing.description),
                domain=existing.domain,
                category=existing.category,
                template_schema={**existing.template_schema, **changes.get('schema_changes', {})},
                version=new_version,
                created_by=created_by,
                is_published=False  # New versions start as draft
            )
        
            created_template = await self._repository.create(
                account_id=new_template.account_id,
                slug=new_template.slug,
                name=new_template.name,
                description=new_template.description,
                domain=new_template.domain,
                category=new_template.category,
                template_schema=new_template.template_schema,
                version=new_template.version,
                created_by=new_template.created_by,
                is_published=new_template.is_published
            )
            
            logger.info(
                "Created new template version",
                extra={
                    "original_template_id": str(template_id),
                    "new_template_id": str(created_template.id),
                    "old_version": existing.version,
                    "new_version": new_version,
                    "version_type": version_type
                }
            )
            
            return ServiceResult.success_result(
                message=f"Created new version {new_version} of template {existing.name}",
                data=created_template,
                metadata={
                    "original_version": existing.version,
                    "new_version": new_version,
                    "version_type": version_type,
                    "changes_applied": len(changes)
                }
            )
            
        except Exception as e:
            logger.error(
                "Error creating template version",
                extra={"template_id": str(template_id), "version_type": version_type, "error": str(e)},
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to create new template version",
                errors=[str(e)],
                metadata={"template_id": str(template_id)}
            )
    
    async def get_published_templates(
        self,
        account_id: UUID
    ) -> ServiceResult[List[WorkflowTemplate]]:
        """
        Get all published templates for an account.
        
        Args:
            account_id: Account ID
            
        Returns:
            List of published templates
        """
        stmt = select(WorkflowTemplate).where(
            and_(
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.is_published == True,
                WorkflowTemplate.deleted_at.is_(None)
            )
        )
        
        try:
            result = await self.session.execute(stmt)
            templates = result.scalars().all()
            
            return ServiceResult.success_result(
                message=f"Found {len(templates)} published templates",
                data=templates,
                metadata={
                    "account_id": str(account_id),
                    "template_count": len(templates)
                }
            )
            
        except Exception as e:
            logger.error(
                "Error retrieving published templates",
                extra={"account_id": str(account_id), "error": str(e)},
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to retrieve published templates",
                errors=[str(e)],
                metadata={"account_id": str(account_id)}
            )