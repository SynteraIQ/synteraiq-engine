"""
CapEx Proposal Entity to Response Mapper

Handles conversion between CapExProposal entity and response models.
Ensures ALL computed properties are included.
"""

from typing import List, Optional
from decimal import Decimal

from core_platform.entities.finance.capex import CapExProposal
from api_gateway.contracts.v1.finance.capex.proposal import ProposalResponse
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