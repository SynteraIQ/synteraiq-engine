"""
Approval Mapper - Transforms approval entities to response dictionaries

Clean architecture implementation:
- Converts approval rules and matrices to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
- Reuses ProposalMapper for proposal details
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class ApprovalMapper(BaseDisplayMapper):
    """Maps approval entities to response dictionaries with dual value pattern"""

    @staticmethod
    def _map_workflow_status_to_approval_status(workflow_status: Optional[str]) -> Optional[str]:
        """
        Map workflow run status to approval status.

        Workflow statuses: running, completed, failed, cancelled, paused
        Approval statuses: pending_approval, approved, rejected, on_hold, cancelled
        """
        if not workflow_status:
            return None

        status_mapping = {
            "running": "pending_approval",  # Workflow is running = approval is pending
            "pending": "pending_approval",   # Also handle pending status
            "completed": "approved",         # Workflow completed = proposal approved
            "failed": "rejected",            # Workflow failed = proposal rejected
            "cancelled": "cancelled",        # Workflow cancelled = proposal cancelled
            "paused": "on_hold"             # Workflow paused = proposal on hold
        }

        return status_mapping.get(workflow_status, workflow_status)

    @staticmethod
    def to_approval_rule_dict(rule: Any) -> Dict[str, Any]:
        """
        Transform approval rule to response dictionary.

        Args:
            rule: CapexApprovalRule entity or dict

        Returns:
            Dictionary formatted for API response
        """
        if isinstance(rule, dict):
            return {
                "id": str(rule.get("id")) if rule.get("id") else None,
                "name": rule.get("name"),
                "description": rule.get("description"),
                "category": rule.get("category"),
                "min_amount": ApprovalMapper._format_decimal(rule.get("min_amount")),
                "max_amount": ApprovalMapper._format_decimal(rule.get("max_amount")),
                "currency": rule.get("currency", "INR"),
                "approver_role": rule.get("approver_role"),
                "approver_level": rule.get("approver_level"),
                "approval_type": rule.get("approval_type", "sequential"),
                "is_active": rule.get("is_active", True),
                "priority": rule.get("priority", 0),
                "conditions": rule.get("conditions", {}),
                "workspace_id": str(rule.get("workspace_id")) if rule.get("workspace_id") else None,
                "account_id": str(rule.get("account_id")) if rule.get("account_id") else None,
                "created_at": ApprovalMapper._format_datetime(rule.get("created_at")),
                "updated_at": ApprovalMapper._format_datetime(rule.get("updated_at"))
            }
        else:
            return {
                "id": str(rule.id) if hasattr(rule, 'id') else None,
                "name": rule.name if hasattr(rule, 'name') else None,
                "description": rule.description if hasattr(rule, 'description') else None,
                "category": rule.category if hasattr(rule, 'category') else None,
                "min_amount": ApprovalMapper._format_decimal(rule.min_amount if hasattr(rule, 'min_amount') else None),
                "max_amount": ApprovalMapper._format_decimal(rule.max_amount if hasattr(rule, 'max_amount') else None),
                "currency": rule.currency if hasattr(rule, 'currency') else "INR",
                "approver_role": rule.approver_role if hasattr(rule, 'approver_role') else None,
                "approver_level": rule.approver_level if hasattr(rule, 'approver_level') else None,
                "approval_type": rule.approval_type if hasattr(rule, 'approval_type') else "sequential",
                "is_active": rule.is_active if hasattr(rule, 'is_active') else True,
                "priority": rule.priority if hasattr(rule, 'priority') else 0,
                "conditions": rule.conditions if hasattr(rule, 'conditions') else {},
                "workspace_id": str(rule.workspace_id) if hasattr(rule, 'workspace_id') and rule.workspace_id else None,
                "account_id": str(rule.account_id) if hasattr(rule, 'account_id') and rule.account_id else None,
                "created_at": ApprovalMapper._format_datetime(rule.created_at if hasattr(rule, 'created_at') else None),
                "updated_at": ApprovalMapper._format_datetime(rule.updated_at if hasattr(rule, 'updated_at') else None)
            }

    @staticmethod
    def to_approval_matrix_dict(matrix_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform approval matrix data to response dictionary.

        Args:
            matrix_data: Dict[str, Any]ionary with approval matrix data

        Returns:
            Dictionary formatted for matrix response
        """
        return {
            "workspace_id": str(matrix_data.get("workspace_id")) if matrix_data.get("workspace_id") else None,
            "category": matrix_data.get("category"),
            "levels": matrix_data.get("levels", []),
            "rules": [ApprovalMapper.to_approval_rule_dict(rule) for rule in matrix_data.get("rules", [])],
            "effective_date": ApprovalMapper._format_datetime(matrix_data.get("effective_date")),
            "is_active": matrix_data.get("is_active", True),
            "metadata": matrix_data.get("metadata", {})
        }

    @staticmethod
    def to_approval_level_dict(level: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform approval level to response dictionary.

        Args:
            level: Dict[str, Any]ionary with approval level data

        Returns:
            Dictionary formatted for level response
        """
        return {
            "level": level.get("level"),
            "name": level.get("name"),
            "role": level.get("role"),
            "min_amount": ApprovalMapper._format_decimal(level.get("min_amount")),
            "max_amount": ApprovalMapper._format_decimal(level.get("max_amount")),
            "approval_type": level.get("approval_type", "sequential"),
            "timeout_hours": level.get("timeout_hours", 48),
            "escalation_to": level.get("escalation_to"),
            "conditions": level.get("conditions", {}),
            "approvers": level.get("approvers", [])
        }

    @staticmethod
    def to_approval_request_dict_legacy(request_data: Dict[str, Any]) -> Dict[str, Any]:
        """Legacy method - kept for backward compatibility. Use to_approval_request_dict instead."""
        return ApprovalMapper.to_approval_request_dict_full(request_data)

    @staticmethod
    def to_approval_request_dict_full(request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform approval request to response dictionary with enhanced fields and proposal details.

        Args:
            request_data: Dict[str, Any]ionary with approval request data including proposal entity or proposal_details

        Returns:
            Dictionary formatted for approval request response with nested proposal details
        """
        # Handle proposal_details - can be either a proposal entity or already formatted dict
        proposal_details = None
        proposal_entity = request_data.get("proposal_entity")

        if proposal_entity:
            # If we have the actual proposal entity, use ProposalMapper to format it
            proposal_dict = CapExProposalMapper.to_response_dict(proposal_entity)
            currency_unit = proposal_dict.get("amount_currency_unit") or proposal_dict.get("currency") or "Lacs"

            # Extract the fields we need for proposal_details
            proposal_details = {
                "proposal_id": proposal_dict.get("id"),
                "proposal_no": proposal_dict.get("proposal_no"),
                "category": proposal_dict.get("category", "unbudgeted"),
                "category_display": (proposal_dict.get("category", "unbudgeted")).title(),
                "budget_available": 0.0,  # TODO: Calculate from AOP if budgeted
                "budget_available_display": "₹0.0L",
                "budget_requested": proposal_dict.get("amount", 0.0),
                "budget_requested_display": f"₹{proposal_dict.get('amount', 0.0)}L",
                "budget_requested_abs": proposal_dict.get("amount_abs"),
                "budget_requested_display_value": proposal_dict.get("amount_display_value"),
                "budget_requested_currency_unit": proposal_dict.get("amount_currency_unit"),
                "aop_project_id": proposal_dict.get("aop_project_id"),
                "aop_project_name": None,  # TODO: Fetch from AOP service
                "aop_project_no": proposal_dict.get("aop_project_no"),
                "wbs_number": None,  # TODO: Add WBS support
                "department_id": proposal_dict.get("department_id"),
                "department_name": request_data.get("department"),  # No default - let it be null if missing
                "fiscal_year": proposal_dict.get("fiscal_year"),  # No default year assumption
                "cost_breakdown": proposal_dict.get("cost_breakdown", {}),
                "total_capex": proposal_dict.get("amount", 0.0),
                "total_opex": 0.0,  # TODO: Add OPEX support
                "total_cost": proposal_dict.get("amount", 0.0),
                "justification": proposal_dict.get("justification"),
                "payback_roi": proposal_dict.get("payback_roi"),
                "notes_for_approval": proposal_dict.get("notes_for_approval"),
                "attachment_count": request_data.get("attachment_count", 0),
                "has_attachments": request_data.get("attachment_count", 0) > 0,
                "cross_util_type": proposal_dict.get("cross_util_type"),
                "budget_shortfall": proposal_dict.get("budget_shortfall"),
                "budget_shortfall_display": proposal_dict.get("budget_shortfall_display")
            }
            # Enrich with standardized monetary metadata
            proposal_details.update(
                ApprovalMapper.build_amount_fields(
                    "budget_requested",
                    amount_abs=Decimal(str(proposal_dict.get("amount_abs") or 0)),
                    currency_unit=currency_unit,
                )
            )
            display_val = proposal_details.get("budget_requested_display_value")
            if display_val is not None:
                proposal_details["budget_requested_display"] = ApprovalMapper.format_currency(
                    float(display_val),
                    currency=currency_unit,
                )
            proposal_details.update(
                ApprovalMapper.build_amount_fields(
                    "budget_available",
                    amount_abs=Decimal(str(proposal_details.get("budget_available") or 0)),
                    currency_unit=currency_unit,
                )
            )
            display_val = proposal_details.get("budget_available_display_value")
            if display_val is not None:
                proposal_details["budget_available_display"] = ApprovalMapper.format_currency(
                    float(display_val),
                    currency=currency_unit,
                )
            for total_field in ("total_capex", "total_opex", "total_cost"):
                proposal_details.update(
                    ApprovalMapper.build_amount_fields(
                        total_field,
                        amount_display=Decimal(str(proposal_details.get(total_field, 0.0))),
                        currency_unit=currency_unit,
                    )
                )
        elif request_data.get("proposal_details"):
            # If proposal_details already provided (backward compatibility)
            pd = request_data.get("proposal_details")
            if pd is not None:
                proposal_details = {
                    "proposal_id": str(pd.get("proposal_id")) if pd.get("proposal_id") else None,
                    "proposal_no": pd.get("proposal_no"),
                    "category": pd.get("category", "unbudgeted"),
                    "category_display": pd.get("category_display", "Unbudgeted"),
                    "budget_available": ApprovalMapper._format_decimal(pd.get("budget_available", 0.0)),
                    "budget_available_display": pd.get("budget_available_display", "₹0.0L"),
                    "budget_requested": ApprovalMapper._format_decimal(pd.get("budget_requested", 0.0)),
                    "budget_requested_display": pd.get("budget_requested_display", "₹0.0L"),
                    "budget_requested_abs": pd.get("budget_requested_abs"),
                    "budget_requested_display_value": pd.get("budget_requested_display_value"),
                    "budget_requested_currency_unit": pd.get("budget_requested_currency_unit"),
                    "aop_project_id": str(pd.get("aop_project_id")) if pd.get("aop_project_id") else None,
                    "aop_project_name": pd.get("aop_project_name"),
                    "aop_project_no": pd.get("aop_project_no"),
                    "wbs_number": pd.get("wbs_number"),
                    "department_id": str(pd.get("department_id")) if pd.get("department_id") else None,
                    "department_name": pd.get("department_name"),  # No default - let it be null if missing
                    "fiscal_year": pd.get("fiscal_year"),  # No default year assumption
                    "cost_breakdown": pd.get("cost_breakdown", {}),
                    "total_capex": ApprovalMapper._format_decimal(pd.get("total_capex", 0.0)),
                    "total_opex": ApprovalMapper._format_decimal(pd.get("total_opex", 0.0)),
                    "total_cost": ApprovalMapper._format_decimal(pd.get("total_cost", 0.0)),
                    "justification": pd.get("justification"),
                    "payback_roi": pd.get("payback_roi"),
                    "notes_for_approval": pd.get("notes_for_approval"),
                    "attachment_count": pd.get("attachment_count", request_data.get("attachment_count", 0)),
                    "has_attachments": pd.get("attachment_count", request_data.get("attachment_count", 0)) > 0,
                    "cross_util_type": pd.get("cross_util_type"),
                    "budget_shortfall": pd.get("budget_shortfall"),
                    "budget_shortfall_display": pd.get("budget_shortfall_display")
                }
                currency_unit = pd.get("budget_requested_currency_unit") or pd.get("currency") or "Lacs"
                if pd.get("budget_requested_abs") is not None:
                    proposal_details.update(
                        ApprovalMapper.build_amount_fields(
                            "budget_requested",
                            amount_abs=Decimal(str(pd.get("budget_requested_abs") or 0)),
                            currency_unit=currency_unit,
                        )
                    )
                else:
                    proposal_details.update(
                        ApprovalMapper.build_amount_fields(
                            "budget_requested",
                            amount_display=Decimal(str(pd.get("budget_requested", 0.0))),
                            currency_unit=currency_unit,
                        )
                    )
                display_val = proposal_details.get("budget_requested_display_value")
                if display_val is not None:
                    proposal_details["budget_requested_display"] = ApprovalMapper.format_currency(
                        float(display_val),
                        currency=currency_unit,
                    )
                proposal_details.update(
                    ApprovalMapper.build_amount_fields(
                        "budget_available",
                        amount_abs=Decimal(str(pd.get("budget_available", 0.0))),
                        currency_unit=currency_unit,
                    )
                )
                display_val = proposal_details.get("budget_available_display_value")
                if display_val is not None:
                    proposal_details["budget_available_display"] = ApprovalMapper.format_currency(
                        float(display_val),
                        currency=currency_unit,
                    )
                for total_field in ("total_capex", "total_opex", "total_cost"):
                    proposal_details.update(
                        ApprovalMapper.build_amount_fields(
                            total_field,
                            amount_display=Decimal(str(pd.get(total_field, 0.0))),
                            currency_unit=currency_unit,
                        )
                    )
            else:
                # Default empty proposal details when none provided
                proposal_details = {
                    "proposal_id": None,
                    "proposal_no": None,
                    "category": "unbudgeted",
                    "category_display": "Unbudgeted",
                    "budget_available": "0.0",
                    "budget_available_display": "₹0.0L",
                    "budget_requested": "0.0",
                    "budget_requested_display": "₹0.0L",
                    "budget_requested_abs": None,
                    "budget_requested_display_value": None,
                    "budget_requested_currency_unit": None,
                    "aop_project_id": None,
                    "aop_project_name": None,
                    "aop_project_no": None,
                    "wbs_number": None,
                    "department_id": None,
                    "department_name": None,
                    "fiscal_year": None,
                    "cost_breakdown": {},
                    "total_capex": "0.0",
                    "total_opex": "0.0",
                    "total_cost": "0.0",
                    "justification": None,
                    "payback_roi": None,
                    "notes_for_approval": None,
                    "attachment_count": 0,
                    "has_attachments": False,
                    "cross_util_type": None,
                    "budget_shortfall": None,
                    "budget_shortfall_display": None
                }
                proposal_details.update(
                    ApprovalMapper.build_amount_fields(
                        "budget_requested",
                        amount_abs=Decimal("0"),
                        currency_unit="Lacs",
                    )
                )
                proposal_details.update(
                    ApprovalMapper.build_amount_fields(
                        "budget_available",
                        amount_abs=Decimal("0"),
                        currency_unit="Lacs",
                    )
                )

        # Return full structure for backward compatibility
        return {
            # Core identification
            "id": str(request_data.get("id")) if request_data.get("id") else None,
            "proposal_name": request_data.get("proposal_name", "Untitled Proposal"),

            # Requester information
            "requester_name": request_data.get("requester_name"),
            "requester_email": request_data.get("requester_email"),

            # Financial information
            "amount": ApprovalMapper._format_decimal(request_data.get("amount")),
            "amount_display": request_data.get("amount_display", "₹0.0L"),

            # Status and priority
            "status": request_data.get("status"),
            "status_display": request_data.get("status_display"),
            "priority": request_data.get("priority"),
            "priority_display": request_data.get("priority_display"),

            # Department and description
            "department": request_data.get("department"),
            "description": request_data.get("description"),

            # Timestamps
            "created_at": ApprovalMapper._format_datetime(request_data.get("created_at")),
            "submitted_at": ApprovalMapper._format_datetime(request_data.get("submitted_at")),
            "requested_at": ApprovalMapper._format_datetime(request_data.get("requested_at")),
            "decided_at": ApprovalMapper._format_datetime(request_data.get("decided_at")),
            "due_by": ApprovalMapper._format_datetime(request_data.get("due_by")),

            # Workflow information
            "workflow_run_id": str(request_data.get("workflow_run_id")) if request_data.get("workflow_run_id") else None,
            "current_step": request_data.get("current_step", 1),
            "total_steps": request_data.get("total_steps", 1),
            "current_step_name": request_data.get("current_step_name", "Pending Approval"),
            "step_run_id": str(request_data.get("step_run_id")) if request_data.get("step_run_id") else None,
            "next_approver": request_data.get("next_approver"),

            # Nested proposal details
            "proposal_details": proposal_details,
            "tat_metrics": request_data.get("tat_metrics"),
            "tat_display": ApprovalMapper._calculate_tat_display(proposal_entity) if proposal_entity else request_data.get("tat_display"),

            # Legacy fields for backward compatibility
            "step_id": str(request_data.get("step_id")) if request_data.get("step_id") else None,
            "approver_id": str(request_data.get("approver_id")) if request_data.get("approver_id") else None,
            "approver_name": request_data.get("approver_name"),
            "approver_role": request_data.get("approver_role"),
            "decision": request_data.get("decision"),
            "comments": request_data.get("comments"),
            "metadata": request_data.get("metadata", {})
        }

    @staticmethod
    def to_approval_request_dict(request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform approval request data to simplified response.
        This is the new simplified version for cleaner API responses.

        Args:
            request_data: Dictionary with approval request data from service

        Returns:
            Dictionary formatted for approval request with minimal essential fields
        """
        proposal = request_data.get('proposal')
        proposal_dict = request_data.get('proposal_dict', {})
        proposal_entity = proposal or proposal_dict

        amount = request_data.get("amount", 0.0)
        if not amount and proposal_entity:
            amount = getattr(proposal_entity, 'amount', 0.0) if not isinstance(proposal_entity, dict) else proposal_entity.get('amount', 0.0)

        # Build simplified response
        return {
            # Core identification
            "id": str(request_data.get("id")) if request_data.get("id") else None,
            "proposal_id": str(request_data.get("proposal_id")) if request_data.get("proposal_id") else None,
            "proposal_name": request_data.get("proposal_name", "Untitled Proposal"),
            "proposal_no": request_data.get("proposal_no"),

            # Essential financial info
            "amount": amount,
            "amount_display": ApprovalMapper.format_currency(amount),

            # Status and priority
            "status": request_data.get("status", "pending_approval"),
            "priority": request_data.get("priority", "normal"),

            # Requester and department
            "requester": request_data.get("requester_name", "Unknown"),
            "department": request_data.get("department", "Unassigned"),

            # Workflow progress
            "current_step": request_data.get("current_step_name", "Pending Approval"),
            "progress": f"{request_data.get('current_step', 1)}/{request_data.get('total_steps', 1)} steps",

            # Essential proposal details (flattened)
            "category": proposal_dict.get("category", "unbudgeted") if proposal_dict else "unbudgeted",
            "fiscal_year": proposal_dict.get("fiscal_year", "FY2025") if proposal_dict else "FY2025",
            "justification": proposal_dict.get("justification") if proposal_dict else None,
            "notes_for_approval": proposal_dict.get("notes_for_approval") if proposal_dict else None,

            # Timing
            "submitted_at": ApprovalMapper.format_date_only(request_data.get("submitted_at")),
            "tat_display": ApprovalMapper._calculate_tat_display(proposal_entity) if proposal_entity else None,

            # Minimal metadata
            "has_attachments": request_data.get("attachment_count", 0) > 0,
            "comments": request_data.get("comments")
        }

    @staticmethod
    def to_list_item_response(enriched_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform enriched approval data to simplified list item response.

        Args:
            enriched_data: Dictionary with enriched approval data from service

        Returns:
            Dictionary formatted for approval list with minimal essential fields
        """
        workflow_run = enriched_data.get('workflow_run')
        proposal = enriched_data.get('proposal') or enriched_data.get('proposal_entity')  # Also check proposal_entity

        # Extract base values with safe defaults
        workflow_id = str(workflow_run.id) if workflow_run else None
        proposal_id = str(proposal.id) if proposal else None
        amount = enriched_data.get('amount', 0.0)

        # Calculate workflow progress
        current_step = enriched_data.get('current_step', 1)
        total_steps = enriched_data.get('total_steps', 1)
        progress = f"{current_step}/{total_steps} steps"

        # Build simplified response with only essential fields
        return {
            # Core identification
            "id": workflow_id or proposal_id,  # Single ID field
            "proposal_id": proposal_id,
            "proposal_name": enriched_data.get('proposal_name', 'Untitled Proposal'),
            "proposal_no": proposal.proposal_no if proposal else None,

            # Financial - One display format is enough
            "amount": amount,
            "amount_display": ApprovalMapper.format_currency(amount),

            # Status & Priority
            "status": proposal.status if proposal else "pending_approval",
            "priority": proposal.priority if proposal else "normal",

            # Requester & Department
            "requester": enriched_data.get('requester_name', 'Unknown'),
            "department": enriched_data.get('department_name', 'Unassigned'),

            # Workflow progress - Simplified
            "current_step": enriched_data.get('current_step_name', 'Pending'),
            "progress": progress,
            "workflow_run_id": enriched_data.get('workflow_run_id') or (str(proposal.workflow_run_id) if proposal and hasattr(proposal, 'workflow_run_id') and proposal.workflow_run_id else None),  # Get from enriched_data OR proposal entity

            # Essential proposal info only
            "category": proposal.category if proposal else "unbudgeted",
            "fiscal_year": proposal.fiscal_year if proposal else "FY2025",
            "justification": proposal.justification if proposal else None,

            # Single timestamp with display
            "created_at": ApprovalMapper.format_date_only(proposal.created_at if proposal else None),
            "created_at_display": ApprovalMapper.format_relative_time(proposal.created_at if proposal else None),

            # TAT for urgency indication
            "tat_display": ApprovalMapper._calculate_tat_display(proposal),

            # Minimal metadata
            "has_attachments": enriched_data.get('attachment_count', 0) > 0
        }

    @staticmethod
    def _calculate_tat_display(proposal) -> Optional[str]:
        """
        Calculate TAT (Turn Around Time) display for a proposal.

        Args:
            proposal: The proposal entity

        Returns:
            TAT display string like "2d 3h" or "5h" or "30m"
        """
        if not proposal or not hasattr(proposal, 'submitted_at') or not proposal.submitted_at:
            return None

        from datetime import datetime, timezone

        # Make sure we have timezone-aware datetime for now
        now = datetime.now(timezone.utc)

        # Ensure submitted_at is timezone-aware
        submitted_at = proposal.submitted_at
        if submitted_at.tzinfo is None:
            # If naive, assume UTC
            submitted_at = submitted_at.replace(tzinfo=timezone.utc)

        if hasattr(proposal, 'approved_at') and proposal.approved_at:
            # Calculate from submission to approval
            approved_at = proposal.approved_at
            if approved_at.tzinfo is None:
                approved_at = approved_at.replace(tzinfo=timezone.utc)
            time_diff = approved_at - submitted_at
        elif proposal.status == 'rejected' and hasattr(proposal, 'updated_at') and proposal.updated_at:
            # Calculate from submission to rejection
            updated_at = proposal.updated_at
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=timezone.utc)
            time_diff = updated_at - submitted_at
        else:
            # Calculate from submission to now (for pending proposals)
            time_diff = now - submitted_at

        # Format TAT display
        days = time_diff.days
        hours = time_diff.seconds // 3600

        if days > 0:
            return f"{days}d {hours}h"
        elif hours > 0:
            return f"{hours}h"
        else:
            minutes = time_diff.seconds // 60
            return f"{minutes}m"

    @staticmethod
    def to_approval_history_dict(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Transform approval history to response dictionary with enhanced fields.

        Args:
            history: List of approval history entries

        Returns:
            Dictionary formatted for history response with enhanced data
        """
        # Transform each history entry with enhanced mapping
        enhanced_entries = [ApprovalMapper.to_approval_request_dict(entry) for entry in history]

        return {
            "entries": enhanced_entries,
            "total": len(history),
            "pending_count": sum(1 for h in history if h.get("status") in ["pending", "pending_approval", "submitted"]),
            "approved_count": sum(1 for h in history if h.get("status") == "approved"),
            "rejected_count": sum(1 for h in history if h.get("status") == "rejected"),
            "in_progress_count": sum(1 for h in history if h.get("status") == "in_progress"),
            "draft_count": sum(1 for h in history if h.get("status") == "draft")
        }

    @staticmethod
    def to_list_response_dict(rules: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of approval rules to list response dictionary.

        Args:
            rules: List of approval rule entities or dicts
            total: Total count for pagination

        Returns:
            Dictionary with rules list and metadata
        """
        return {
            "items": [ApprovalMapper.to_approval_rule_dict(rule) for rule in rules],
            "total": total,
            "count": len(rules)
        }

    @staticmethod
    def _format_decimal(value: Any) -> Optional[float]:
        """Format decimal value to float"""
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                return None
        return None

    @staticmethod
    def get_status_label(status: Optional[str]) -> str:
        """
        Get user-friendly label for status.

        Args:
            status: Status code (e.g., 'pending', 'approved', etc.)

        Returns:
            User-friendly status label
        """
        if not status:
            return "Unknown"

        status_labels = {
            'pending': 'Not Started',  # Changed from 'Pending' to be clearer
            'pending_approval': 'Awaiting Approval',
            'in_progress': 'In Progress',
            'approved': 'Approved',
            'rejected': 'Rejected',
            'on_hold': 'On Hold',
            'returned': 'Returned for Revision',
            'delegated': 'Delegated',
            'escalated': 'Escalated',
            'expired': 'Expired',
            'cancelled': 'Cancelled',
            'completed': 'Completed',
            'failed': 'Failed',
            'draft': 'Draft',
            'submitted': 'Submitted',
            'running': 'Processing',
            'paused': 'Paused'
        }

        # Return the mapped label or title case the status if not found
        return status_labels.get(status.lower(), status.replace('_', ' ').title())

    @staticmethod
    def _format_datetime(dt: Any) -> Optional[str]:
        """Format datetime to ISO string"""
        if dt is None:
            return None
        if isinstance(dt, str):
            return dt
        if isinstance(dt, datetime):
            return dt.isoformat()
        return str(dt)

    # ============================================================================
    # Helper Methods for Router Transformation (Moved from Router)
    # ============================================================================

    @staticmethod
    def transform_entity_to_response(entity: Any) -> Optional[Dict[str, Any]]:
        """
        Transform a single approval entity to response format using mapper.
        Ensures consistency between all endpoints.

        Handles multiple input formats:
        - Enriched dict with 'workflow_run' key (from service)
        - Legacy dict format (deprecated)
        - Raw WorkflowRun entity

        Args:
            entity: Approval entity in various formats

        Returns:
            Dictionary formatted for API response, or None if entity is None
        """
        if entity is None:
            return None

        # Check if it's already enriched data (dict with 'workflow_run' key) or raw entity
        if isinstance(entity, dict) and 'workflow_run' in entity:
            # Already enriched from service - use to_list_item_response
            return ApprovalMapper.to_list_item_response(entity)
        elif isinstance(entity, dict):
            # Legacy dict format - use to_approval_request_dict
            return ApprovalMapper.to_approval_request_dict(entity)
        else:
            # Raw WorkflowRun entity - create minimal enriched data
            enriched_data = {
                'workflow_run': entity,
                'proposal': None,
                'proposal_name': "Untitled Proposal",
                'amount': 0.0,
                'department_name': None,
                'requester_name': None,
                'current_step_name': entity.current_step if hasattr(entity, 'current_step') else "Pending Approval"
            }
            return ApprovalMapper.to_list_item_response(enriched_data)

    @staticmethod
    def transform_entities_to_response(entities: List[Any]) -> List[Dict[str, Any]]:
        """
        Transform multiple approval entities to response format using mapper.
        Ensures consistency between list and search endpoints.

        Args:
            entities: List of approval entities in various formats

        Returns:
            List of dictionaries formatted for API response
        """
        transformed_items = []

        for entity in entities:
            transformed = ApprovalMapper.transform_entity_to_response(entity)
            if transformed:
                transformed_items.append(transformed)

        return transformed_items
