"""
Workflow Template Service

Manages versioned, reusable workflow templates.
Templates define the structure, definitions use them with specific configurations.
"""

from typing import Any, Dict, List, Optional, Type
from uuid import UUID, uuid4
from datetime import datetime
import logging
import json

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.entities.workflow import WorkflowTemplate
from core_platform.utils.transaction import transactional

logger = logging.getLogger(__name__)


class WorkflowTemplateService:
    """
    Service for managing workflow templates.
    
    Templates are versioned, reusable workflow blueprints:
    - WF_CAPEX_BUDGETED: Budgeted project approval with cross-utilization
    - WF_CAPEX_UNBUDGETED: Unbudgeted project approval (stricter)
    - ACT_XUTIL: Reusable cross-utilization activity
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    @transactional()
    async def create_core_templates(
        self,
        account_id: UUID,
        created_by: UUID,
        session: Optional[AsyncSession] = None
    ) -> List[WorkflowTemplate]:
        """
        Create core workflow templates for CapEx approvals.
        
        Returns:
            List of created templates
        """
        templates = []
        
        # 1. Create budgeted CapEx template
        budgeted = await self.create_budgeted_capex_template(
            account_id=account_id,
            created_by=created_by
        )
        templates.append(budgeted)
        
        # 2. Create unbudgeted CapEx template
        unbudgeted = await self.create_unbudgeted_capex_template(
            account_id=account_id,
            created_by=created_by
        )
        templates.append(unbudgeted)
        
        # 3. Create cross-utilization activity template
        xutil = await self.create_cross_utilization_activity(
            account_id=account_id,
            created_by=created_by
        )
        templates.append(xutil)
        
        return templates
    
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
            "version": "1.0.0",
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
        
        self.session.add(template)
        # Commit handled by transaction decorator
        
        logger.info(f"Created WF_CAPEX_BUDGETED template: {template.slug}")
        return template
    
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
            "version": "1.0.0",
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
                            {"field": "justification", "required": True, "min_length": 500},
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
                "max_revisions": 2,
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
        
        self.session.add(template)
        # Commit handled by transaction decorator
        
        logger.info(f"Created WF_CAPEX_UNBUDGETED template: {template.slug}")
        return template
    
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
            "version": "1.0.0",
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
                            "max_projects": 5,
                            "department_filter": "same_as_requester",
                            "exclude_critical": True,
                            "show_available_budget": True,
                            "max_donation_percentage": 50
                        },
                        "timeout": 48,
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
                            "max_projects": 5,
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
        
        self.session.add(template)
        # Commit handled by transaction decorator
        
        logger.info(f"Created ACT_XUTIL activity template: {template.slug}")
        return template
    
    async def get_template_by_code(
        self,
        template_code: str,
        account_id: UUID,
        version: Optional[str] = None
    ) -> Optional[WorkflowTemplate]:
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
        
        result = await self.session.execute(stmt.limit(1))
        return result.scalar_one_or_none()
    
    async def create_new_version(
        self,
        template_id: UUID,
        changes: Dict[str, Any],
        created_by: UUID,
        version_type: str = "minor"  # major, minor, patch
    ) -> WorkflowTemplate:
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
        # Get existing template
        stmt = select(WorkflowTemplate).where(WorkflowTemplate.id == template_id)
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if not existing:
            raise ValueError(f"Template {template_id} not found")
        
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
        
        self.session.add(new_template)
        # Commit handled by caller
        
        logger.info(f"Created new version {new_version} of template {existing.name}")
        return new_template
    
    async def get_published_templates(
        self,
        account_id: UUID
    ) -> List[WorkflowTemplate]:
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
        
        result = await self.session.execute(stmt)
        return result.scalars().all()