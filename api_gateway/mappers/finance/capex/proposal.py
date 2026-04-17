"""
CapEx Proposal Entity to Response Mapper

Handles conversion between CapExProposal entity and response models.
Ensures ALL computed properties are included with dual value pattern.
"""

from typing import List, Optional, Dict, Any, Tuple
from decimal import Decimal
from datetime import datetime

from core_platform.entities.finance.capex import CapExProposal
from core_platform.utils.currency_utils import normalize_unit, to_display
from api_gateway.contracts.v1.finance.capex.proposal import ProposalResponse, ProposalListItemResponse
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class CapExProposalMapper(BaseDisplayMapper):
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
    def _enrich_cross_util_selections(selections: Optional[List[Dict[str, Any]]], currency_unit: str) -> Optional[List[Dict[str, Any]]]:
        """
        Enrich cross-utilization selections with amount_display.

        Args:
            selections: List of cross-util selections with amount, project_id, project_name
            currency_unit: Currency unit for formatting

        Returns:
            Enriched selections with amount_display added
        """
        if not selections:
            return selections

        enriched = []
        for selection in selections:
            enriched_selection = dict(selection)  # Copy to avoid mutation
            amount = selection.get('amount')
            if amount is not None and 'amount_display' not in selection:
                # Format amount using the standard currency formatter
                enriched_selection['amount_display'] = CapExProposalMapper.format_currency(
                    float(amount) if not isinstance(amount, (int, float)) else amount
                )
            enriched.append(enriched_selection)
        return enriched

    @staticmethod
    def _build_display_amount_fields(field: str, value: Optional[float], currency_unit: str) -> Dict[str, Any]:
        """
        Helper to build amount fields when the stored value is already in display units (e.g., Lacs).
        """
        if value is None:
            return {}
        return CapExProposalMapper.build_amount_fields(
            field,
            amount_display=Decimal(str(value)),
            currency_unit=currency_unit,
        )

    @staticmethod
    def _build_absolute_amount_fields(field: str, value: Optional[float], currency_unit: str) -> Tuple[Dict[str, Any], Optional[str]]:
        """
        Helper to build amount fields when the stored value is in absolute rupees.

        Returns:
            Tuple of (field_dict, display_string) where display_string is formatted for legacy UI use.
        """
        if value is None:
            return {}, None

        amount_dict = CapExProposalMapper.build_amount_fields(
            field,
            amount_abs=Decimal(str(value)),
            currency_unit=currency_unit,
        )
        display_value = amount_dict.get(f"{field}_display_value")
        display_text = (
            CapExProposalMapper.format_currency(float(display_value), currency=currency_unit)
            if display_value is not None
            else None
        )
        return amount_dict, display_text

    @staticmethod
    def _format_budget_display(value: Optional[float], currency_unit: str) -> Optional[str]:
        """
        Format budget value (in rupees) for display.

        Args:
            value: Budget value in absolute rupees
            currency_unit: Currency unit (e.g., 'LACS')

        Returns:
            Formatted display string (e.g., '₹9,999.0L') or None if no value
        """
        if value is None:
            return None

        # Convert absolute rupees to display units (Lacs)
        display_value = to_display(Decimal(str(value)), currency_unit)
        return CapExProposalMapper.format_currency(float(display_value), currency=currency_unit)

    @staticmethod
    def to_response(proposal: CapExProposal) -> ProposalResponse:
        """
        Convert CapExProposal entity to ProposalResponse.

        Args:
            proposal: CapExProposal entity

        Returns:
            ProposalResponse instance with all fields and computed properties
        """
        currency_unit = normalize_unit(proposal.currency or 'Lacs')
        # Extract base fields
        proposal_dict = {
            'id': proposal.id,
            'account_id': proposal.account_id,
            'workspace_id': proposal.workspace_id,
            'proposal_no': proposal.proposal_no,
            'aop_project_id': proposal.aop_project_id,

            # Basic information
            'name': proposal.name,
            'description': proposal.description,
            'justification': proposal.justification,
            'category': proposal.category,
            'priority': proposal.priority,
            'status': proposal.status,

            # Department and fiscal year
            'department_id': proposal.department_id,
            'fiscal_year': proposal.fiscal_year,

            # Financial details
            'amount': float(proposal.amount) if proposal.amount else 0.0,
            'currency': currency_unit,

            # ROI and payback (if exists)
            'payback_roi': proposal.payback_roi,

            # Project Management Fields
            'pm_name': proposal.pm_name if hasattr(proposal, 'pm_name') else None,
            'proposed_start_date': proposal.proposed_start_date if hasattr(proposal, 'proposed_start_date') else None,
            'proposed_end_date': proposal.proposed_end_date if hasattr(proposal, 'proposed_end_date') else None,
            'total_budget': float(proposal.total_budget) if hasattr(proposal, 'total_budget') and proposal.total_budget else None,

            # Notes and submission info
            'notes_for_approval': proposal.notes_for_approval,
            'submitted_by': proposal.submitted_by,
            'submitted_at': proposal.submitted_at,
            'submission_count': proposal.submission_count,

            # Approval info
            'approved_by': proposal.approved_by,
            'approved_at': proposal.approved_at,
            'approval_notes': proposal.approval_notes,
            'rejection_reason': proposal.rejection_reason,

            # Workflow info
            'workflow_definition_id': proposal.workflow_definition_id,
            'workflow_run_id': proposal.workflow_run_id,
            'workflow_state': proposal.workflow_state,

            # Cost breakdown (JSONB field)
            'cost_breakdown': proposal.cost_breakdown,

            # Version information (if versioned entity)
            'version': proposal.version if hasattr(proposal, 'version') else None,
            'version_number': proposal.version_number if hasattr(proposal, 'version_number') else None,
            'version_tag': proposal.version_tag if hasattr(proposal, 'version_tag') else None,
            'version_type': proposal.version_type if hasattr(proposal, 'version_type') else None,
            'parent_version_id': proposal.parent_version_id if hasattr(proposal, 'parent_version_id') else None,

            # Timestamps
            'created_at': proposal.created_at,
            'updated_at': proposal.updated_at,
            'deleted_at': proposal.deleted_at,

            # Additional fields expected by ProposalResponse
            'workspace_name': None,  # TODO: Load from relationship
            'aop_project_name': None,  # TODO: Load from relationship
            'is_budgeted': proposal.category == 'budgeted' if hasattr(proposal, 'category') else False,
            'submitter_name': None,  # TODO: Load from relationship
            'approver_name': None,  # TODO: Load from relationship
            'expected_completion_date': None,
            'vendor_details': {},
            'attachment_count': 0,
            'has_attachments': False,
            'attachments': [],

            # Computed flags
            'is_approved': proposal.status == 'approved' if hasattr(proposal, 'status') else False,
            'is_editable': proposal.status in ['draft', 'pending'] if hasattr(proposal, 'status') else True,

            # Cross-Utilization
            'cross_util_type': proposal.cross_util_type if hasattr(proposal, 'cross_util_type') else None,
            'cross_util_initiator_selections': CapExProposalMapper._enrich_cross_util_selections(
                proposal.cross_util_request.current_selections.get('selections') if hasattr(proposal, 'cross_util_request') and proposal.cross_util_request and proposal.cross_util_request.current_selections and isinstance(proposal.cross_util_request.current_selections, dict) else None,
                currency_unit
            ),
        }

        proposal_dict.update(
            CapExProposalMapper.build_amount_fields(
                "amount",
                amount_display=Decimal(str(proposal.amount or 0)),
                currency_unit=currency_unit,
            )
        )
        proposal_dict.update(
            CapExProposalMapper._build_display_amount_fields(
                "total_budget",
                float(proposal.total_budget) if getattr(proposal, "total_budget", None) else None,
                currency_unit,
            )
        )

        # Note: Computed financial properties removed as they're not in the ProposalResponse contract
        # If these fields are needed, they should be added to the contract first

        # Note: Approval history removed as it's not in the ProposalResponse contract
        # If approvals are needed, they should be added to the contract first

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
        Convert enriched proposal data to ProposalListItemResponse with dual value pattern.
        Includes both raw values and formatted display values.

        Args:
            enriched_data: Dictionary with enriched proposal data from service

        Returns:
            ProposalListItemResponse instance with raw and display values
        """
        proposal = enriched_data['proposal']
        workflow_progress = enriched_data.get('workflow_progress') or {}

        currency_unit = normalize_unit(proposal.currency or 'Lacs')

        # Extract amount for formatting
        amount = float(proposal.amount) if proposal.amount else 0.0

        # Use pre-formatted display values from backend if available (from AOPProjectYear)
        # Otherwise format from raw values (fallback for backward compatibility)
        budget_available_display = enriched_data.get('budget_available_display') or CapExProposalMapper._format_budget_display(
            enriched_data.get('budget_available'), currency_unit
        )
        budget_allocated_display = enriched_data.get('budget_allocated_display') or CapExProposalMapper._format_budget_display(
            enriched_data.get('budget_allocated'), currency_unit
        )
        budget_reserved_display = enriched_data.get('budget_reserved_display') or CapExProposalMapper._format_budget_display(
            enriched_data.get('budget_reserved'), currency_unit
        )

        project_tb = enriched_data.get("aop_project_total_budget")
        project_tb_disp = enriched_data.get("aop_project_total_budget_display")
        entity_tb = float(proposal.total_budget) if getattr(proposal, "total_budget", None) is not None else None
        total_budget_value = project_tb if project_tb is not None else entity_tb
        total_budget_display = project_tb_disp
        if total_budget_display is None and total_budget_value is not None:
            total_budget_display = CapExProposalMapper.format_currency(total_budget_value)

        wf_final_at = enriched_data.get("workflow_final_approval_at")
        raw_approved_at = proposal.approved_at if hasattr(proposal, "approved_at") else None
        effective_approved_at = raw_approved_at or wf_final_at

        # Determine status semantics
        status_semantic = CapExProposalMapper.get_status_semantic(proposal.status)
        priority_semantic = 'high' if proposal.priority == 'high' else 'medium' if proposal.priority == 'medium' else 'low'

        return ProposalListItemResponse(
            # Core Identification
            id=str(proposal.id),
            proposal_no=proposal.proposal_no,
            name=proposal.name,
            description=proposal.description if hasattr(proposal, 'description') else None,
            justification=proposal.justification if hasattr(proposal, 'justification') else None,
            payback_roi=proposal.payback_roi if hasattr(proposal, 'payback_roi') else None,
            notes_for_approval=proposal.notes_for_approval if hasattr(proposal, 'notes_for_approval') else None,

            # Status & Priority with semantics
            status=proposal.status,
            status_semantic=status_semantic,
            status_display=CapExProposalMapper.get_status_label(proposal.status),
            priority=proposal.priority,
            priority_display=CapExProposalMapper.get_status_label(proposal.priority),
            priority_semantic=priority_semantic,
            category=proposal.category if hasattr(proposal, 'category') else 'budgeted',

            # Category & Budget
            category_label='Budgeted' if proposal.category == 'budgeted' else 'Unbudgeted',
            is_budgeted=proposal.category == 'budgeted',
            fiscal_year_display=CapExProposalMapper.get_fiscal_year_display(proposal.fiscal_year),

            # Organization
            department_id=str(proposal.department_id) if hasattr(proposal, 'department_id') and proposal.department_id else None,
            department_name=enriched_data.get('department_name'),
            department_ids=[str(proposal.department_id)] if hasattr(proposal, 'department_id') and proposal.department_id else [],
            department_names=[enriched_data.get('department_name')] if enriched_data.get('department_name') else [],
            workspace_name=enriched_data.get('workspace_name') or 'Default Workspace',
            aop_project_id=str(proposal.aop_project_id) if hasattr(proposal, 'aop_project_id') and proposal.aop_project_id else None,
            aop_project_name=enriched_data.get('aop_project_name'),

            # Financial Data
            amount=amount,
            amount_display=CapExProposalMapper.format_currency(amount),
            currency=currency_unit,
            cost_breakdown=CapExProposalMapper._safe_cost_breakdown(proposal.cost_breakdown if hasattr(proposal, 'cost_breakdown') else None),

            # Budget Allocation (from AOP Project)
            # Note: Budget values come from DB in rupees, need to convert to Lakhs for display
            budget_available=enriched_data.get('budget_available'),
            budget_allocated=enriched_data.get('budget_allocated'),
            budget_reserved=enriched_data.get('budget_reserved'),
            budget_available_display=budget_available_display,
            budget_allocated_display=budget_allocated_display,
            budget_reserved_display=budget_reserved_display,

            # Workflow Progress
            workflow_run_id=enriched_data.get('workflow_run_id') or (str(proposal.workflow_run_id) if hasattr(proposal, 'workflow_run_id') and proposal.workflow_run_id else None),
            current_step_name=workflow_progress.get('current_step') if workflow_progress else None,
            tat_display=enriched_data.get('tat_display'),

            # People
            submitted_by=str(proposal.submitted_by) if hasattr(proposal, 'submitted_by') and proposal.submitted_by else None,
            submitted_by_name=enriched_data.get('submitted_by_name') or enriched_data.get('submitter_name'),
            approver_name=enriched_data.get('approver_name'),
            requester_name=enriched_data.get('requester_name'),  # Will be None if not set

            # Dates - Raw timestamps (ISO format)
            created_at=proposal.created_at,
            updated_at=proposal.updated_at,
            submitted_at=proposal.submitted_at if hasattr(proposal, 'submitted_at') else None,
            approved_at=effective_approved_at,

            # Dates - Formatted display values
            created_at_display=CapExProposalMapper.format_date_only(proposal.created_at),
            created_at_relative=CapExProposalMapper.format_relative_time(proposal.created_at),
            updated_at_display=CapExProposalMapper.format_date_only(proposal.updated_at),
            updated_at_relative=CapExProposalMapper.format_relative_time(proposal.updated_at),
            submitted_at_display=CapExProposalMapper.format_date_only(proposal.submitted_at) if proposal.submitted_at else None,
            submitted_at_relative=CapExProposalMapper.format_relative_time(proposal.submitted_at) if proposal.submitted_at else None,
            approved_at_display=CapExProposalMapper.format_date_only(effective_approved_at) if effective_approved_at else None,
            approved_at_relative=CapExProposalMapper.format_relative_time(effective_approved_at) if effective_approved_at else None,

            # Project Management (for edit form and draft display)
            pm_name=proposal.pm_name if hasattr(proposal, 'pm_name') else None,
            proposed_start_date=proposal.proposed_start_date if hasattr(proposal, 'proposed_start_date') else None,
            proposed_end_date=proposal.proposed_end_date if hasattr(proposal, 'proposed_end_date') else None,
            total_budget=total_budget_value,
            total_budget_display=total_budget_display,

            # Cross-Utilization
            cross_util_type=proposal.cross_util_type if hasattr(proposal, 'cross_util_type') else None,
            cross_util_initiator_selections=CapExProposalMapper._enrich_cross_util_selections(
                proposal.cross_util_request.current_selections.get('selections') if hasattr(proposal, 'cross_util_request') and proposal.cross_util_request and proposal.cross_util_request.current_selections and isinstance(proposal.cross_util_request.current_selections, dict) else None,
                currency_unit
            ),
            budget_shortfall=float(proposal.budget_shortfall) if hasattr(proposal, 'budget_shortfall') and proposal.budget_shortfall else None,
            budget_shortfall_display=CapExProposalMapper.format_currency(
                float(proposal.budget_shortfall) if proposal.budget_shortfall else None,
                "INR",
                value_is_display_unit=True
            ) if hasattr(proposal, 'budget_shortfall') and proposal.budget_shortfall else None,

            # Additional flags
            has_attachments=enriched_data.get('attachment_count', 0) > 0,
            attachment_count=enriched_data.get('attachment_count', 0),
            has_workflow=bool(proposal.workflow_run_id if hasattr(proposal, 'workflow_run_id') else False),
            is_urgent=proposal.priority == 'high',
            is_editable=proposal.status in ['draft', 'rejected'] if hasattr(proposal, 'status') else False,
            is_locked=proposal.is_locked if hasattr(proposal, 'is_locked') else False,
            has_notes=enriched_data.get('has_notes', False),
            submission_count=getattr(proposal, 'submission_count', 0),
            can_edit=proposal.status in ['draft', 'rejected'] if hasattr(proposal, 'status') else False,
            can_submit=proposal.status == 'draft' if hasattr(proposal, 'status') else False,
            can_approve=False,  # Will be determined by user permissions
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
        currency_unit = normalize_unit(proposal.currency or 'Lacs')
        base = {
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

            # Cross-utilization
            'cross_util_type': proposal.cross_util_type if hasattr(proposal, 'cross_util_type') else None,
            'budget_shortfall': float(proposal.budget_shortfall) if hasattr(proposal, 'budget_shortfall') and proposal.budget_shortfall else None,
        }
        base.update(
            CapExProposalMapper.build_amount_fields(
                "amount",
                amount_display=Decimal(str(proposal.amount or 0)),
                currency_unit=currency_unit,
            )
        )
        base.update(
            CapExProposalMapper._build_display_amount_fields(
                "total_budget",
                float(proposal.total_budget) if getattr(proposal, "total_budget", None) else None,
                currency_unit,
            )
        )
        # Add budget_shortfall_display if shortfall exists
        if base.get('budget_shortfall') is not None:
            base['budget_shortfall_display'] = CapExProposalMapper.format_currency(
                float(base['budget_shortfall']),
                "INR",
                value_is_display_unit=True
            )
        base['currency'] = currency_unit
        return base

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

        currency_unit = normalize_unit(proposal.currency or 'Lacs')
        base = {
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
        amount_fields = CapExProposalMapper.build_amount_fields(
            "amount",
            amount_display=Decimal(str(proposal.amount or 0)),
            currency_unit=currency_unit,
        )
        base.update(amount_fields)
        base.update(
            CapExProposalMapper._build_display_amount_fields(
                "total_capex",
                float(enriched_data.get('capex_amount', base['amount'])),
                currency_unit,
            )
        )
        base.update(
            CapExProposalMapper._build_display_amount_fields(
                "total_opex",
                float(enriched_data.get('opex_amount', 0)),
                currency_unit,
            )
        )
        base.update(
            CapExProposalMapper._build_display_amount_fields(
                "total_cost",
                base['amount'],
                currency_unit,
            )
        )
        base['budget_available'] = enriched_data.get('budget_available')
        base['budget_allocated'] = enriched_data.get('budget_allocated')
        base['budget_reserved'] = enriched_data.get('budget_reserved')
        budget_available_fields, base['budget_available_display'] = CapExProposalMapper._build_absolute_amount_fields(
            "budget_available",
            enriched_data.get('budget_available'),
            currency_unit,
        )
        budget_allocated_fields, base['budget_allocated_display'] = CapExProposalMapper._build_absolute_amount_fields(
            "budget_allocated",
            enriched_data.get('budget_allocated'),
            currency_unit,
        )
        budget_reserved_fields, base['budget_reserved_display'] = CapExProposalMapper._build_absolute_amount_fields(
            "budget_reserved",
            enriched_data.get('budget_reserved'),
            currency_unit,
        )
        base.update(budget_available_fields)
        base.update(budget_allocated_fields)
        base.update(budget_reserved_fields)
        base['currency'] = currency_unit
        return base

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

    # ============================================================================
    # Router Helper Methods (moved from router for clean architecture)
    # ============================================================================

    @staticmethod
    def transform_entity_to_response_dict(entity: Any) -> Dict[str, Any]:
        """
        Transform a single proposal entity to response dict format.
        Ensures consistency between get, list, and search endpoints.

        Args:
            entity: Either a raw CapExProposal entity or enriched data dict

        Returns:
            Response dictionary ready for JSON serialization
        """
        if entity is None:
            return None

        # Check if it's already enriched data (dict with 'proposal' key) or raw entity
        if isinstance(entity, dict) and 'proposal' in entity:
            # Already enriched from service - use directly
            response = CapExProposalMapper.to_list_item_response(entity)
        else:
            # Raw entity - need to create enriched data structure for dual value pattern
            enriched_data = {
                'proposal': entity,
                'department_name': getattr(entity, 'department_entity', {}).get('name', '') if hasattr(entity, 'department_entity') else '',
                'workspace_name': getattr(entity, 'workspace_name', None),
                'aop_project_name': None,
                'workflow_progress': None,
                'submitter_name': '',
                'approver_name': None
            }
            response = CapExProposalMapper.to_list_item_response(enriched_data)

        # Convert to dict if it's a Pydantic model
        if hasattr(response, 'model_dump'):
            response_dict = response.model_dump()
            # Remove response metadata that shouldn't be in individual items
            for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
                response_dict.pop(field, None)
            return response_dict

        return response

    @staticmethod
    def transform_entities_to_response_list(entities: List[Any]) -> List[Dict[str, Any]]:
        """
        Transform multiple proposal entities to response format.
        Ensures consistency between list and search endpoints.

        Args:
            entities: List of CapExProposal entities or enriched data dicts

        Returns:
            List of response dictionaries
        """
        transformed_items = []

        for entity in entities:
            transformed = CapExProposalMapper.transform_entity_to_response_dict(entity)
            if transformed:
                transformed_items.append(transformed)

        return transformed_items

    @staticmethod
    def ensure_json_serializable(obj):
        """
        Ensure an object is JSON serializable by converting SQLAlchemy objects to dicts.

        Args:
            obj: Object to convert

        Returns:
            JSON-serializable version of the object
        """
        if obj is None:
            return None
        elif hasattr(obj, '__dict__'):
            # Convert SQLAlchemy objects to dict
            # Filter out SQLAlchemy internal attributes
            filtered_dict = {}
            for key, value in obj.__dict__.items():
                if not key.startswith('_'):
                    filtered_dict[key] = CapExProposalMapper.ensure_json_serializable(value)
            return filtered_dict
        elif isinstance(obj, dict):
            return {k: CapExProposalMapper.ensure_json_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [CapExProposalMapper.ensure_json_serializable(item) for item in obj]
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, datetime):
            return obj.isoformat()
        elif hasattr(obj, '__class__') and obj.__class__.__name__ in ['Table', 'MetaData', 'Column', 'Engine', 'Session', 'Query']:
            # Skip SQLAlchemy schema objects
            return None
        elif hasattr(obj, 'isoformat'):  # Handle date/datetime objects
            return obj.isoformat()
        elif hasattr(obj, '__str__'):  # Handle objects with string representation
            return str(obj)
        else:
            # For any other type, convert to string
            return str(obj)
