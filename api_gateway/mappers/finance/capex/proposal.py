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
    def _safe_cost_breakdown(cost_breakdown) -> Optional[Dict[str, Any]]:
        """Safely convert cost_breakdown to dict, handling bad data."""
        if cost_breakdown is None:
            return None
        if isinstance(cost_breakdown, dict):
            return cost_breakdown
        if isinstance(cost_breakdown, str):
            # Handle string data (bad data in DB) - return None instead of failing
            return None
        return None
    
    @staticmethod
    def _extract_workflow_progress(workflow_progress) -> float:
        """Safely extract workflow progress as float."""
        if workflow_progress is None:
            return 0.0
        
        # Handle various data types
        if isinstance(workflow_progress, (int, float)):
            return float(workflow_progress)
        
        if isinstance(workflow_progress, dict):
            # Try common keys for progress percentage
            for key in ['progress', 'percentage', 'completion', 'percent']:
                if key in workflow_progress:
                    try:
                        return float(workflow_progress[key] or 0)
                    except (ValueError, TypeError):
                        continue
            return 0.0
        
        if isinstance(workflow_progress, str):
            try:
                # Try to parse string as number
                return float(workflow_progress)
            except (ValueError, TypeError):
                return 0.0
        
        return 0.0
    
    @staticmethod 
    def _extract_current_step_name(current_step) -> Optional[str]:
        """Safely extract current step name."""
        if current_step is None:
            return None
        
        if isinstance(current_step, dict):
            # Try common keys for step name
            for key in ['name', 'step_name', 'title', 'label']:
                if key in current_step and current_step[key]:
                    return str(current_step[key])
            return None
            
        if isinstance(current_step, str):
            return current_step
            
        return None
    
    @staticmethod
    def _extract_current_step_number(current_step) -> Optional[int]:
        """Safely extract current step number."""
        if current_step is None:
            return None
        
        if isinstance(current_step, dict):
            # Try common keys for step number
            for key in ['step_number', 'number', 'step', 'index']:
                if key in current_step:
                    try:
                        return int(current_step[key])
                    except (ValueError, TypeError):
                        continue
            return None
            
        if isinstance(current_step, (int, str)):
            try:
                return int(current_step)
            except (ValueError, TypeError):
                return None
                
        return None
    
    @staticmethod
    def _extract_total_steps(workflow_progress) -> Optional[int]:
        """Safely extract total steps from workflow progress."""
        if workflow_progress is None:
            return None
            
        if isinstance(workflow_progress, dict):
            # Try common keys for total steps
            for key in ['total_steps', 'total', 'steps_count', 'step_count']:
                if key in workflow_progress:
                    try:
                        return int(workflow_progress[key])
                    except (ValueError, TypeError):
                        continue
            return None
            
        if isinstance(workflow_progress, (int, str)):
            try:
                return int(workflow_progress)
            except (ValueError, TypeError):
                return None
                
        return None
    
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
            enriched_data: Dict[str, Any]ionary with enriched proposal data from service
            
        Returns:
            ProposalListItemResponse instance with complete entity data
        """
        proposal = enriched_data['proposal']
        workflow_progress = enriched_data.get('workflow_progress') or {}
        
        # Helper functions for display formatting
        def format_amount_display(amount, currency='Lacs'):
            """Format amount for display"""
            if not amount:
                return '₹0'
            try:
                amount_val = float(amount)
                if currency == 'Lacs':
                    return f'₹{amount_val:,.1f} Lacs'
                elif currency == 'CR':
                    return f'₹{amount_val:,.1f} CR'
                else:
                    return f'₹{amount_val:,.0f}'
            except (ValueError, TypeError):
                return '₹0'
        
        def get_status_semantic(status):
            """Get semantic status for UI styling"""
            status_map = {
                'draft': 'info',
                'submitted': 'warning', 
                'pending_approval': 'warning',
                'under_review': 'warning',
                'approved': 'success',
                'rejected': 'error',
                'on_hold': 'warning',
                'cancelled': 'error'
            }
            return status_map.get(status, 'info')
        
        def get_status_label(status):
            """Get human-readable status label"""
            status_map = {
                'draft': 'Draft',
                'submitted': 'Submitted',
                'pending_approval': 'Pending Approval',
                'under_review': 'Under Review',
                'approved': 'Approved',
                'rejected': 'Rejected',
                'on_hold': 'On Hold',
                'cancelled': 'Cancelled'
            }
            return status_map.get(status, status.title() if status else 'Unknown')
        
        def get_priority_semantic(priority):
            """Get semantic priority for UI styling"""
            priority_map = {
                'low': 'low',
                'medium': 'medium',
                'high': 'high',
                'critical': 'critical'
            }
            return priority_map.get(priority, 'medium')
        
        def get_priority_label(priority):
            """Get human-readable priority label"""
            priority_map = {
                'low': 'Low',
                'medium': 'Medium',
                'high': 'High',
                'critical': 'Critical'
            }
            return priority_map.get(priority, priority.title() if priority else 'Medium')
        
        def get_category_label(category):
            """Get human-readable category label"""
            category_map = {
                'budgeted': 'Budgeted',
                'unbudgeted': 'Unbudgeted'
            }
            return category_map.get(category, category.title() if category else 'Unbudgeted')
        
        def get_fiscal_year_display(fiscal_year=None):
            """Get fiscal year display"""
            if fiscal_year:
                return f'FY{fiscal_year}'
            # Default to current fiscal year
            from datetime import datetime
            current_year = datetime.now().year
            return f'FY{current_year}'
        
        def format_date_display(dt):
            """Format date for display"""
            if not dt:
                return None
            try:
                return dt.strftime('%d %b %Y')
            except:
                return str(dt)
        
        def format_date_relative(dt):
            """Format date as relative time"""
            if not dt:
                return None
            try:
                from datetime import datetime, timezone
                now = datetime.now(timezone.utc)
                if hasattr(dt, 'tzinfo') and dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                elif not hasattr(dt, 'tzinfo'):
                    return 'Recently'
                
                diff = now - dt
                days = diff.days
                
                if days == 0:
                    hours = diff.seconds // 3600
                    if hours == 0:
                        return 'Just now'
                    elif hours == 1:
                        return '1 hour ago'
                    else:
                        return f'{hours} hours ago'
                elif days == 1:
                    return '1 day ago'
                else:
                    return f'{days} days ago'
            except:
                return 'Recently'
        
        # Get currency from enriched data or default
        currency = enriched_data.get('currency', 'Lacs')
        amount = proposal.amount if hasattr(proposal, 'amount') else 0
        
        return ProposalListItemResponse(
            # Core Identification (required)
            id=proposal.id,  # Keep as UUID for the contract
            proposal_no=proposal.proposal_no,
            name=proposal.name,
            description=proposal.description if hasattr(proposal, 'description') else None,
            
            # Business Fields (optional)
            justification=getattr(proposal, 'justification', None),
            payback_roi=getattr(proposal, 'payback_roi', None),
            notes_for_approval=getattr(proposal, 'notes_for_approval', None),
            
            # Category and Status (required)
            category=proposal.category,  # Required field
            status=proposal.status,
            priority=proposal.priority,
            fiscal_year=getattr(proposal, 'fiscal_year', None),
            
            # Organization (optional but include IDs)
            workspace_id=getattr(proposal, 'workspace_id', None),
            workspace_name=enriched_data.get('workspace_name'),
            department_id=getattr(proposal, 'department_id', None),
            department=enriched_data.get('department_name'),
            
            # AOP Linkage (optional but include IDs)
            aop_project_id=getattr(proposal, 'aop_project_id', None),
            aop_project_name=enriched_data.get('aop_project_name'),
            is_budgeted=proposal.category == 'budgeted',
            
            # Financial Information (required fields)
            amount=proposal.amount,  # Required Decimal field
            budget_base=proposal.amount,  # Use same amount for MVP
            base_currency=currency or 'INR',  # Required string field
            original_currency=currency or 'INR',  # Required string field  
            total_cost=proposal.amount,  # Required Decimal field
            capex=Decimal(str(enriched_data.get('capex_amount', proposal.amount))),  # Required Decimal field
            opex=Decimal(str(enriched_data.get('opex_amount', 0))),  # Required Decimal field
            cost_breakdown=CapExProposalMapper._safe_cost_breakdown(getattr(proposal, 'cost_breakdown', None)),
            
            # Submission Information (optional)
            submitted_by=getattr(proposal, 'submitted_by', None),
            submitter_name=enriched_data.get('submitter_name'),
            submitted_at=getattr(proposal, 'submitted_at', None),
            submission_count=getattr(proposal, 'submission_count', 0),
            
            # Requester Information (optional)
            created_by=getattr(proposal, 'created_by', None),
            requester_name=enriched_data.get('requester_name'),
            
            # Approval Information (optional)
            approved_by=getattr(proposal, 'approved_by', None),
            approver_name=enriched_data.get('approver_name'),
            approved_at=getattr(proposal, 'approved_at', None),
            approval_notes=getattr(proposal, 'approval_notes', None),
            rejection_reason=getattr(proposal, 'rejection_reason', None),
            
            # Workflow Information (optional)
            workflow_definition_id=getattr(proposal, 'workflow_definition_id', None),
            workflow_run_id=getattr(proposal, 'workflow_run_id', None),
            workflow_state=getattr(proposal, 'workflow_state', None),
            current_step=CapExProposalMapper._extract_current_step_number(enriched_data.get('current_step')),
            total_steps=CapExProposalMapper._extract_total_steps(enriched_data.get('workflow_progress')),
            
            # Lock Information (with defaults)
            is_locked=getattr(proposal, 'is_locked', False),
            unlocked=not getattr(proposal, 'is_locked', False),
            locked_at=getattr(proposal, 'locked_at', None),
            locked_by=getattr(proposal, 'locked_by', None),
            lock_reason=getattr(proposal, 'lock_reason', None),
            
            # Metrics and Flags (with defaults)
            tat=enriched_data.get('tat_days'),
            has_estimate=bool(proposal.amount and proposal.amount > 0),
            attachment_count=enriched_data.get('attachment_count', 0),
            has_sow=enriched_data.get('has_sow', False),
            
            # Audit Fields (required)
            created_at=proposal.created_at,  # Required datetime field
            updated_at=proposal.updated_at,  # Required datetime field
            updated_by=getattr(proposal, 'updated_by', None)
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
            # Core fields
            'id': str(proposal.id),
            'account_id': str(proposal.account_id) if proposal.account_id else None,
            'workspace_id': str(proposal.workspace_id) if proposal.workspace_id else None,
            'proposal_no': proposal.proposal_no,
            'category': proposal.category,
            'aop_project_id': str(proposal.aop_project_id) if proposal.aop_project_id else None,
            'department_id': str(proposal.department_id) if proposal.department_id else None,
            'fiscal_year': proposal.fiscal_year,
            
            # Basic information
            'name': proposal.name,
            'description': proposal.description,
            'justification': proposal.justification,
            'payback_roi': proposal.payback_roi,
            'notes_for_approval': proposal.notes_for_approval,
            
            # Status and workflow
            'status': proposal.status,
            'priority': proposal.priority,
            'workflow_definition_id': str(proposal.workflow_definition_id) if proposal.workflow_definition_id else None,
            'workflow_run_id': str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
            'workflow_state': proposal.workflow_state,
            
            # Financial details
            'amount': float(proposal.amount) if proposal.amount else 0.0,
            'cost_breakdown': CapExProposalMapper._safe_cost_breakdown(proposal.cost_breakdown),
            
            # Submission info
            'submitted_by': str(proposal.submitted_by) if proposal.submitted_by else None,
            'submitted_at': proposal.submitted_at.isoformat() if proposal.submitted_at else None,
            'submission_count': proposal.submission_count,
            
            # Approval info
            'approved_by': str(proposal.approved_by) if proposal.approved_by else None,
            'approved_at': proposal.approved_at.isoformat() if proposal.approved_at else None,
            'approval_notes': proposal.approval_notes,
            'rejection_reason': proposal.rejection_reason,
            
            # Lock fields (from LockedMixin)
            'is_locked': proposal.is_locked if hasattr(proposal, 'is_locked') else False,
            'locked_at': proposal.locked_at.isoformat() if hasattr(proposal, 'locked_at') and proposal.locked_at else None,
            'locked_by': str(proposal.locked_by) if hasattr(proposal, 'locked_by') and proposal.locked_by else None,
            
            # Audit fields (from BaseEntity)
            'created_at': proposal.created_at.isoformat() if proposal.created_at else None,
            'updated_at': proposal.updated_at.isoformat() if proposal.updated_at else None,
            'created_by': str(proposal.created_by) if proposal.created_by else None,
            'updated_by': str(proposal.updated_by) if proposal.updated_by else None,
        }
    
    @staticmethod
    def to_list_item_dict(enriched_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert enriched proposal data to list item dictionary (clean architecture).
        
        Args:
            enriched_data: Dict[str, Any]ionary with enriched proposal data from service
            
        Returns:
            Dictionary with list item fields
        """
        proposal = enriched_data['proposal']
        workflow_progress = enriched_data.get('workflow_progress') or {}
        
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
            'workflow_run_id': str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
            'workflow_definition_id': str(proposal.workflow_definition_id) if proposal.workflow_definition_id else None,
            'current_step': workflow_progress.get('completed_steps') + 1 if workflow_progress and workflow_progress.get('completed_steps') is not None else None,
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