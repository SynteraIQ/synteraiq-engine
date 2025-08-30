"""
CapEx Proposal Entity to Response Mapper

Handles conversion between CapExProposal entity and response models.
Ensures ALL computed properties are included.
"""

from typing import List, Optional, Dict, Any
from decimal import Decimal

from core_platform.entities.finance.capex import CapExProposal
from api_gateway.contracts.v1.finance.capex.proposal import ProposalResponse, ProposalListItemResponse
from api_gateway.mappers.base import BaseMapper


class CapExProposalMapper(BaseMapper):
    """
    Mapper for CapExProposal entities to response models.
    
    IMPORTANT: This mapper ensures all computed properties from the entity
    are included in the response:
    - is_current (whether this is the current version)
    - is_draft (whether this version is in draft state)
    - can_edit (whether this version can be edited)
    - total_approved_amount (sum of approved amounts)
    - pending_approval_amount (amount pending approval)
    """
    
    @staticmethod
    def to_response(proposal: CapExProposal) -> ProposalResponse:
        """
        Convert CapExProposal entity to ProposalResponse.
        
        Args:
            proposal: CapExProposal entity
            
        Returns:
            ProposalResponse instance with all fields and computed properties
        """
        # Extract base fields
        proposal_dict = {
            'id': proposal.id,
            'account_id': proposal.account_id,
            'proposal_no': proposal.proposal_no,
            'proposal_type': proposal.proposal_type,
            'aop_project_id': proposal.aop_project_id,
            'aop_project_no': proposal.aop_project_no,
            
            # Basic information
            'name': proposal.name,
            'description': proposal.description,
            'justification': proposal.justification,
            'category': proposal.category,
            'priority': proposal.priority,
            'status': proposal.status,
            
            # Dates
            'submission_date': proposal.submission_date,
            'required_by_date': proposal.required_by_date,
            
            # Department
            'department_id': proposal.department_id,
            'department_name': proposal.department_name,
            
            # Financial details
            'amount': float(proposal.amount) if proposal.amount else 0.0,
            'currency': proposal.currency or 'INR',
            'exchange_rate': float(proposal.exchange_rate) if proposal.exchange_rate else 1.0,
            'amount_inr': float(proposal.amount_inr) if proposal.amount_inr else 0.0,
            
            # ROI and payback
            'payback_period_months': proposal.payback_period_months,
            'payback_roi': proposal.payback_roi,
            
            # Cost details
            'cost_category': proposal.cost_category,
            'cost_subcategory': proposal.cost_subcategory,
            
            # Vendor information
            'vendor_name': proposal.vendor_name,
            'vendor_justification': proposal.vendor_justification,
            
            # Terms
            'payment_terms': proposal.payment_terms,
            'warranty_terms': proposal.warranty_terms,
            'delivery_terms': proposal.delivery_terms,
            
            # Implementation details
            'location_site': proposal.location_site,
            'implementation_timeline': proposal.implementation_timeline,
            'it_system_impact': proposal.it_system_impact,
            'manpower_requirements': proposal.manpower_requirements,
            'training_requirements': proposal.training_requirements,
            
            # Version information (if versioned entity)
            'version': proposal.version if hasattr(proposal, 'version') else None,
            'version_number': proposal.version_number if hasattr(proposal, 'version_number') else None,
            'version_tag': proposal.version_tag if hasattr(proposal, 'version_tag') else None,
            'version_type': proposal.version_type if hasattr(proposal, 'version_type') else None,
            'parent_version_id': proposal.parent_version_id if hasattr(proposal, 'parent_version_id') else None,
            
            # Timestamps
            'created_at': proposal.created_at,
            'updated_at': proposal.updated_at,
            'deleted_at': proposal.deleted_at
        }
        
        # CRITICAL: Add ALL computed properties from the entity
        # These are @property methods that calculate values dynamically
        
        # Version-related computed properties
        if hasattr(proposal, 'is_current'):
            proposal_dict['is_current'] = proposal.is_current
            
        if hasattr(proposal, 'is_draft'):
            proposal_dict['is_draft'] = proposal.is_draft
            
        if hasattr(proposal, 'can_edit'):
            proposal_dict['can_edit'] = proposal.can_edit
        
        # Financial computed properties
        if hasattr(proposal, 'total_approved_amount'):
            proposal_dict['total_approved_amount'] = float(proposal.total_approved_amount)
            
        if hasattr(proposal, 'pending_approval_amount'):
            proposal_dict['pending_approval_amount'] = float(proposal.pending_approval_amount)
        
        # Budget totals (if relationship with approvals is loaded)
        if hasattr(proposal, 'total_budget_requested'):
            proposal_dict['total_budget_requested'] = float(proposal.total_budget_requested)
            
        if hasattr(proposal, 'total_budget_approved'):
            proposal_dict['total_budget_approved'] = float(proposal.total_budget_approved)
            
        if hasattr(proposal, 'total_budget_pending'):
            proposal_dict['total_budget_pending'] = float(proposal.total_budget_pending)
        
        # Add approval history if loaded
        if hasattr(proposal, 'approvals') and proposal.approvals:
            proposal_dict['approvals'] = [
                {
                    'id': approval.id,
                    'level': approval.level,
                    'approver_id': approval.approver_id,
                    'approver_name': approval.approver_name,
                    'status': approval.status,
                    'comments': approval.comments,
                    'approved_amount': float(approval.approved_amount) if approval.approved_amount else None,
                    'approved_at': approval.approved_at.isoformat() if approval.approved_at else None
                }
                for approval in proposal.approvals
            ]
        else:
            proposal_dict['approvals'] = []
        
        return ProposalResponse.model_validate(proposal_dict)
    
    @staticmethod
    def to_list_response(proposals: List[CapExProposal]) -> List[ProposalResponse]:
        """
        Convert list of CapExProposal entities to response models.
        
        Args:
            proposals: List of CapExProposal entities
            
        Returns:
            List of ProposalResponse instances
        """
        return [CapExProposalMapper.to_response(proposal) for proposal in proposals]
    
    @staticmethod
    def to_list_item_response(enriched_data: Dict[str, Any]) -> ProposalListItemResponse:
        """
        Convert enriched proposal data to ProposalListItemResponse with ALL entity fields.
        
        Args:
            enriched_data: Dictionary with enriched proposal data from service
            
        Returns:
            ProposalListItemResponse instance with complete entity data
        """
        proposal = enriched_data['proposal']
        workflow_progress = enriched_data.get('workflow_progress', {})
        
        return ProposalListItemResponse(
            # Core Identification
            id=proposal.id,
            proposal_no=proposal.proposal_no,
            name=proposal.name,
            description=proposal.description if hasattr(proposal, 'description') else None,
            
            # Business Fields
            justification=proposal.justification if hasattr(proposal, 'justification') else None,
            payback_roi=proposal.payback_roi if hasattr(proposal, 'payback_roi') else None,
            notes_for_approval=proposal.notes_for_approval if hasattr(proposal, 'notes_for_approval') else None,
            
            # Category and Status
            category=proposal.category,
            status=proposal.status,
            priority=proposal.priority,
            fiscal_year=proposal.fiscal_year if hasattr(proposal, 'fiscal_year') else None,
            
            # Organization
            workspace_id=proposal.workspace_id if hasattr(proposal, 'workspace_id') else None,
            workspace_name=enriched_data.get('workspace_name'),
            department_id=proposal.department_id if hasattr(proposal, 'department_id') else None,
            department=enriched_data.get('department_name'),
            
            # AOP Linkage
            aop_project_id=proposal.aop_project_id,
            aop_project_name=enriched_data.get('aop_project_name'),
            is_budgeted=proposal.category == 'budgeted',
            
            # Financial Information
            amount=proposal.amount,
            budget_base=proposal.amount,
            base_currency='INR',  # TODO: Get from account config
            original_currency='INR',  # Single currency for MVP
            total_cost=proposal.amount,
            capex=Decimal(str(enriched_data.get('capex_amount', proposal.amount))),
            opex=Decimal(str(enriched_data.get('opex_amount', 0))),
            cost_breakdown=proposal.cost_breakdown if hasattr(proposal, 'cost_breakdown') else None,
            
            # Submission Information
            submitted_by=proposal.submitted_by if hasattr(proposal, 'submitted_by') else None,
            submitter_name=enriched_data.get('submitter_name'),
            submitted_at=proposal.submitted_at if hasattr(proposal, 'submitted_at') else None,
            submission_count=proposal.submission_count if hasattr(proposal, 'submission_count') else 0,
            
            # Requester Information
            created_by=proposal.created_by if hasattr(proposal, 'created_by') else None,
            requester_name=enriched_data.get('requester_name'),
            
            # Approval Information
            approved_by=proposal.approved_by if hasattr(proposal, 'approved_by') else None,
            approver_name=enriched_data.get('approver_name'),
            approved_at=proposal.approved_at if hasattr(proposal, 'approved_at') else None,
            approval_notes=proposal.approval_notes if hasattr(proposal, 'approval_notes') else None,
            rejection_reason=proposal.rejection_reason if hasattr(proposal, 'rejection_reason') else None,
            
            # Workflow Information
            workflow_definition_id=proposal.workflow_definition_id if hasattr(proposal, 'workflow_definition_id') else None,
            workflow_run_id=proposal.workflow_run_id if hasattr(proposal, 'workflow_run_id') else None,
            workflow_state=proposal.workflow_state if hasattr(proposal, 'workflow_state') else None,
            current_step=workflow_progress.get('current_step') if workflow_progress else None,
            total_steps=workflow_progress.get('total_steps') if workflow_progress else None,
            
            # Lock Information
            is_locked=proposal.is_locked if hasattr(proposal, 'is_locked') else False,
            unlocked=not proposal.is_locked if hasattr(proposal, 'is_locked') else True,
            locked_at=proposal.locked_at if hasattr(proposal, 'locked_at') else None,
            locked_by=proposal.locked_by if hasattr(proposal, 'locked_by') else None,
            lock_reason=proposal.lock_reason if hasattr(proposal, 'lock_reason') else None,
            
            # Metrics and Flags
            tat=enriched_data.get('tat_days'),
            has_estimate=proposal.amount > 0,
            attachment_count=enriched_data.get('attachment_count', 0),
            has_sow=enriched_data.get('has_sow', False),
            
            # Audit Fields
            created_at=proposal.created_at,
            updated_at=proposal.updated_at,
            updated_by=proposal.updated_by if hasattr(proposal, 'updated_by') else None
        )
    
    @staticmethod
    def to_response_dict(proposal: CapExProposal) -> Dict[str, Any]:
        """
        Convert CapExProposal entity to response dictionary (clean architecture).
        
        Args:
            proposal: CapExProposal entity
            
        Returns:
            Dictionary with all proposal fields
        """
        return {
            'id': str(proposal.id),
            'account_id': str(proposal.account_id) if proposal.account_id else None,
            'proposal_no': proposal.proposal_no,
            'proposal_type': proposal.proposal_type,
            'aop_project_id': str(proposal.aop_project_id) if proposal.aop_project_id else None,
            'aop_project_no': proposal.aop_project_no,
            
            # Basic information
            'name': proposal.name,
            'description': proposal.description,
            'justification': proposal.justification,
            'category': proposal.category,
            'priority': proposal.priority,
            'status': proposal.status,
            
            # Dates
            'submission_date': proposal.submission_date.isoformat() if proposal.submission_date else None,
            'required_by_date': proposal.required_by_date.isoformat() if proposal.required_by_date else None,
            'expected_completion_date': proposal.expected_completion_date.isoformat() if proposal.expected_completion_date else None,
            
            # Department
            'department_id': str(proposal.department_id) if proposal.department_id else None,
            'department_name': proposal.department_name,
            
            # Financial details
            'amount': float(proposal.amount) if proposal.amount else 0.0,
            'currency': proposal.currency or 'INR',
            'exchange_rate': float(proposal.exchange_rate) if proposal.exchange_rate else 1.0,
            'amount_inr': float(proposal.amount_inr) if proposal.amount_inr else 0.0,
            
            # ROI and payback
            'payback_period_months': proposal.payback_period_months,
            'payback_roi': proposal.payback_roi,
            
            # Cost details
            'cost_category': proposal.cost_category,
            'cost_subcategory': proposal.cost_subcategory,
            'cost_breakdown': proposal.cost_breakdown,
            
            # Vendor information
            'vendor_name': proposal.vendor_name,
            'vendor_justification': proposal.vendor_justification,
            
            # Terms
            'payment_terms': proposal.payment_terms,
            'warranty_terms': proposal.warranty_terms,
            'delivery_terms': proposal.delivery_terms,
            
            # Implementation details
            'location_site': proposal.location_site,
            'implementation_timeline': proposal.implementation_timeline,
            'it_system_impact': proposal.it_system_impact,
            'manpower_requirements': proposal.manpower_requirements,
            'training_requirements': proposal.training_requirements,
            
            # Workflow fields
            'workflow_definition_id': str(proposal.workflow_definition_id) if hasattr(proposal, 'workflow_definition_id') and proposal.workflow_definition_id else None,
            'workflow_run_id': str(proposal.workflow_run_id) if hasattr(proposal, 'workflow_run_id') and proposal.workflow_run_id else None,
            'workflow_state': proposal.workflow_state if hasattr(proposal, 'workflow_state') else None,
            
            # Lock fields
            'is_locked': proposal.is_locked if hasattr(proposal, 'is_locked') else False,
            'locked_at': proposal.locked_at.isoformat() if hasattr(proposal, 'locked_at') and proposal.locked_at else None,
            'locked_by': str(proposal.locked_by) if hasattr(proposal, 'locked_by') and proposal.locked_by else None,
            'lock_reason': proposal.lock_reason if hasattr(proposal, 'lock_reason') else None,
            
            # Approval fields
            'approved_by': str(proposal.approved_by) if hasattr(proposal, 'approved_by') and proposal.approved_by else None,
            'approved_at': proposal.approved_at.isoformat() if hasattr(proposal, 'approved_at') and proposal.approved_at else None,
            'approval_notes': proposal.approval_notes if hasattr(proposal, 'approval_notes') else None,
            'rejection_reason': proposal.rejection_reason if hasattr(proposal, 'rejection_reason') else None,
            
            # Submission fields
            'submitted_by': str(proposal.submitted_by) if hasattr(proposal, 'submitted_by') and proposal.submitted_by else None,
            'submitted_at': proposal.submitted_at.isoformat() if hasattr(proposal, 'submitted_at') and proposal.submitted_at else None,
            'notes_for_approval': proposal.notes_for_approval if hasattr(proposal, 'notes_for_approval') else None,
            
            # Audit fields
            'created_at': proposal.created_at.isoformat() if proposal.created_at else None,
            'updated_at': proposal.updated_at.isoformat() if proposal.updated_at else None,
            'created_by': str(proposal.created_by) if hasattr(proposal, 'created_by') and proposal.created_by else None,
            'updated_by': str(proposal.updated_by) if hasattr(proposal, 'updated_by') and proposal.updated_by else None,
        }
    
    @staticmethod
    def to_list_item_dict(enriched_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert enriched proposal data to list item dictionary (clean architecture).
        
        Args:
            enriched_data: Dictionary with enriched proposal data from service
            
        Returns:
            Dictionary with list item fields
        """
        proposal = enriched_data['proposal']
        workflow_progress = enriched_data.get('workflow_progress', {})
        
        return {
            # Core Identification
            'id': str(proposal.id),
            'proposal_no': proposal.proposal_no,
            'name': proposal.name,
            'description': proposal.description if hasattr(proposal, 'description') else None,
            
            # Category and Status
            'category': proposal.category,
            'status': proposal.status,
            'priority': proposal.priority,
            
            # Financial
            'amount': float(proposal.amount) if proposal.amount else 0.0,
            
            # Department
            'department': enriched_data.get('department_name'),
            
            # AOP
            'aop_project_name': enriched_data.get('aop_project_name'),
            'is_budgeted': proposal.category == 'budgeted',
            
            # Submission
            'submitter_name': enriched_data.get('submitter_name'),
            'submitted_at': proposal.submitted_at.isoformat() if hasattr(proposal, 'submitted_at') and proposal.submitted_at else None,
            
            # Workflow
            'current_step': workflow_progress.get('current_step'),
            'total_steps': workflow_progress.get('total_steps'),
            
            # Lock status
            'is_locked': proposal.is_locked if hasattr(proposal, 'is_locked') else False,
            
            # Metrics
            'tat': enriched_data.get('tat_days'),
            'attachment_count': enriched_data.get('attachment_count', 0),
            
            # Audit
            'created_at': proposal.created_at.isoformat() if proposal.created_at else None,
            'updated_at': proposal.updated_at.isoformat() if proposal.updated_at else None,
        }
    
    @staticmethod
    def to_dashboard_metrics_dict(metrics: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert dashboard metrics to response dictionary.
        
        Args:
            metrics: Metrics data from service
            
        Returns:
            Dictionary with dashboard metrics
        """
        return metrics  # Service already returns proper format
    
    @staticmethod
    def validate_coverage():
        """
        Validate that all entity properties are mapped to the response.
        
        Run this during development to ensure complete mapping.
        """
        BaseMapper.log_mapping_coverage(
            CapExProposal,
            ProposalResponse,
            "CapExProposalMapper"
        )