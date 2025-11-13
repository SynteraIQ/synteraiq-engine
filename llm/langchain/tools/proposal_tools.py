"""
Proposal-related tools for LangChain
"""

import json
from typing import Dict, Any, Optional, Type, List, Union
from decimal import Decimal
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from core_platform.utils.logging import get_logger
from core_platform.dynamic_components import build_dynamic_component
from ..utils import LocaleAwareFormatter
from .proposal_models import ProposalCategory, ProposalInitialData, ProposalWorkflowStepActionInput


def format_currency_amount(amount: float, currency: str = None) -> str:
    """
    Format amount with proper currency conversion and display.

    Business Rule: 100 Lacs = 1 CR
    - Amounts in Lacs: Display as is
    - Amounts in CR: Display as is
    - Auto-convert for better readability when appropriate

    Args:
        amount: The amount to format
        currency: The currency ('Lacs', 'CR', 'USD', etc.)

    Returns:
        Formatted string with amount and currency
    """
    if not amount and amount != 0:
        return "₹0.00"

    amount = float(amount)

    # Default to Lacs if no currency specified
    if not currency:
        currency = 'Lacs'

    currency = currency.upper()

    # If amount is in Lacs and >= 100, also show CR equivalent
    if currency == 'LACS' and amount >= 100:
        cr_amount = amount / 100
        return f"₹{amount:,.2f} Lacs (₹{cr_amount:,.2f} CR)"
    elif currency == 'CR':
        return f"₹{amount:,.2f} CR"
    elif currency == 'LACS':
        return f"₹{amount:,.2f} Lacs"
    elif currency in ['USD', 'EUR', 'GBP']:
        symbols = {'USD': '$', 'EUR': '€', 'GBP': '£'}
        return f"{symbols.get(currency, currency)}{amount:,.2f}"
    else:
        return f"{currency} {amount:,.2f}"


def get_currency_context(proposals: list) -> dict:
    """
    Get currency context from a list of proposals to understand the mix of currencies.

    Args:
        proposals: List of proposal data

    Returns:
        Dictionary with currency statistics and context
    """
    currency_counts = {}
    total_by_currency = {}

    for p in proposals:
        # Extract currency from proposal entity
        proposal_entity = p.get('proposal')
        currency = 'Lacs'  # Default
        amount = 0

        if proposal_entity:
            currency = getattr(proposal_entity, 'currency', 'Lacs').upper()
            amount = float(getattr(proposal_entity, 'amount', 0) or 0)

        # Count currencies
        currency_counts[currency] = currency_counts.get(currency, 0) + 1
        total_by_currency[currency] = total_by_currency.get(currency, 0) + amount

    return {
        'currency_counts': currency_counts,
        'total_by_currency': total_by_currency,
        'mixed_currencies': len(currency_counts) > 1
    }


def build_proposals_table(proposals: List[Dict[str, Any]], actions: List[str] = None) -> Dict[str, Any]:
    """
    Build proposals table with properly serialized data.

    Args:
        proposals: List of enriched proposal data from service

    Returns:
        Dynamic component dict with JSON-serializable data
    """
    from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper

    # Transform enriched data to serializable response format
    serialized_proposals = CapExProposalMapper.transform_entities_to_response_list(proposals)

    # Build and return the dynamic table component
    return build_dynamic_component(
        component_type="proposals-table",
        data=serialized_proposals,
        actions=actions
    )


class ListAOPProjectsInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to list AOP projects for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class ListAOPProjectsTool(BaseTool):
    name: str = "list_aop_projects"
    description: str = "List all AOP projects in a workspace for proposal context and project selection"
    args_schema: Type[BaseModel] = ListAOPProjectsInput

    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)

    def __init__(self, aop_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.logger = get_logger(__name__)

    def _run(self, workspace_id: str, account_id: str) -> str:
        """List AOP projects synchronously"""
        return "Use async version for actual data"

    async def _arun(self, workspace_id: str, account_id: str) -> str:
        """List all AOP projects in a workspace for proposal context"""
        try:
            if self.logger:
                self.logger.info(f"Listing AOP projects for workspace: {workspace_id}")

            if self.aop_service:
                projects_result = await self.aop_service.list_projects(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )

                # Check if the result is successful and extract data
                if not projects_result.success:
                    return f"Error fetching AOP projects: {projects_result.message}"

                projects = projects_result.data.get('items', []) if projects_result.data else []
                if projects:
                    # Group projects by department
                    dept_projects = {}
                    for p in projects:
                        dept_name = p.get('department_entity', {}).get('name', 'Unknown') if p.get('department_entity') else 'Unknown'
                        if dept_name not in dept_projects:
                            dept_projects[dept_name] = []
                        dept_projects[dept_name].append(p)

                    # Get currency from first available project (project currency takes priority)
                    project_currency = None
                    for dept_proj_list in dept_projects.values():
                        for p in dept_proj_list:
                            try:
                                # Try project currency first
                                if hasattr(p, 'currency') and p.currency:
                                    project_currency = p.currency
                                    break
                                # Fallback to department currency
                                elif hasattr(p, 'department_entity') and p.department_entity and hasattr(p.department_entity, 'currency'):
                                    project_currency = p.department_entity.currency
                                    break
                            except (AttributeError, TypeError):
                                continue
                        if project_currency:
                            break

                    formatter = LocaleAwareFormatter(
                        department_data={'currency': project_currency} if project_currency else None
                    )

                    # Calculate total budget across all projects
                    total_budget = 0
                    for proj in projects:
                        total_budget += float(proj.get('total_budget', 0) or 0)

                    # Create project list for proposal context
                    project_sections = []
                    for dept_name, dept_proj_list in sorted(dept_projects.items()):
                        project_sections.append(f"\n### 🏢 {dept_name}")
                        project_sections.append("\n| Project | Budget | Spent | Remaining | Status |")
                        project_sections.append("|---------|--------|-------|-----------|--------|")

                        for p in sorted(dept_proj_list, key=lambda x: x.get('name', '')):
                            budget = p.get('total_budget', 0) or 0
                            spent = p.get('spent_budget', 0) or 0
                            remaining = budget - spent
                            project_name = p.get('name', 'Unknown')
                            project_status = p.get('status', 'Unknown')

                            # Status emoji
                            status_emoji = {
                                "active": "🟢", "completed": "✅", "on_hold": "⏸️",
                                "cancelled": "❌", "planning": "📋"
                            }.get(project_status.lower(), "⚪")

                            project_sections.append(
                                f"| **{project_name}** | {formatter.format_amount(budget)} | {formatter.format_amount(spent)} | {formatter.format_amount(remaining)} | {status_emoji} {project_status} |"
                            )

                    project_summary = "\n".join(project_sections)

                    return f"""## 📊 AOP Projects Available for Proposals

**Summary:**
- 📈 **Total Projects:** {len(projects)}
- 🏢 **Departments:** {len(dept_projects)}
- 💰 **Total Budget:** {formatter.format_amount(total_budget)}

{project_summary}

---
*These projects can be referenced when creating or discussing CapEx proposals.*"""
                else:
                    return f"No AOP projects found in workspace {workspace_id}"

            return "Mock: 5 AOP projects available for proposals"

        except Exception as e:
            error_msg = f"Error listing AOP projects: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class ListProposalsInput(BaseModel):
    workspace_id: Optional[str] = Field(default=None, description="Workspace ID to list proposals for (auto-determined if not provided)")
    account_id: str = Field(description="Account ID for multi-tenant isolation")
    status: Optional[str] = Field(default=None, description="Filter by proposal status (draft, pending_approval, approved, rejected, on_hold, cancelled, withdrawn)")
    priority: Optional[str] = Field(default=None, description="Filter by priority (low, medium, high, critical)")
    include_unbudgeted_only: Optional[bool] = Field(default=False, description="Show only unbudgeted proposals (no AOP project assigned)")

class ListProposalsTool(BaseTool):
    name: str = "list_proposals"
    description: str = "List all CapEx proposals in a workspace with their status, amounts, and workflow information"
    args_schema: Type[BaseModel] = ListProposalsInput

    logger: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)

    def __init__(self, proposal_service=None, **kwargs):
        super().__init__(**kwargs)
        self.proposal_service = proposal_service
        self.logger = get_logger(__name__)

    def _run(self, workspace_id: str, account_id: str, status: Optional[str] = None, priority: Optional[str] = None, include_unbudgeted_only: Optional[bool] = False) -> str:
        """List proposals synchronously"""
        return "Use async version for actual data"

    async def _arun(self, account_id: str, status: Optional[str] = None, workspace_id: Optional[str] = None, priority: Optional[str] = None, include_unbudgeted_only: Optional[bool] = False) -> Union[str, Dict[str, Any]]:
        """List all CapEx proposals in a workspace"""
        try:
            # Fix common status confusion: "pending" should be "pending_approval"
            if status == "pending":
                status = "pending_approval"
                if self.logger:
                    self.logger.warning("Status 'pending' automatically corrected to 'pending_approval'")

            if self.logger:
                self.logger.info(f"Listing proposals for workspace: {workspace_id}, status: {status}")

            if self.proposal_service:
                proposals_result = await self.proposal_service.list_proposals(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    status=status,
                    limit=50
                )

                # Check if the result is successful and extract data
                if not proposals_result.success:
                    return f"Error fetching proposals: {proposals_result.message}"

                proposals = proposals_result.data.get('items', []) if proposals_result.data else []

                # Filter for unbudgeted proposals if requested
                if include_unbudgeted_only and proposals:
                    unbudgeted_proposals = []
                    for p in proposals:
                        aop_project_name = p.get('aop_project_name', '')
                        # Consider proposal unbudgeted if no AOP project assigned
                        if not aop_project_name or aop_project_name in ['', 'Not assigned', 'Unknown', None]:
                            unbudgeted_proposals.append(p)
                    proposals = unbudgeted_proposals

                # Filter by priority if requested
                if priority and proposals:
                    priority_proposals = []
                    for p in proposals:
                        proposal_entity = p.get('proposal')
                        if proposal_entity:
                            proposal_priority = getattr(proposal_entity, 'priority', '').lower()
                            if priority.lower() in proposal_priority or proposal_priority == priority.lower():
                                priority_proposals.append(p)
                    proposals = priority_proposals

                if proposals:
                    # Group proposals by status - extract from nested proposal entity
                    status_proposals = {}
                    for p in proposals:
                        # Extract the proposal entity from the enriched data
                        proposal_entity = p.get('proposal')
                        if proposal_entity:
                            status = getattr(proposal_entity, 'status', 'unknown')
                        else:
                            status = 'unknown'

                        if status not in status_proposals:
                            status_proposals[status] = []
                        status_proposals[status].append(p)

                    # Get currency context and calculate totals by currency
                    currency_context = get_currency_context(proposals)
                    total_proposals = len(proposals)

                    # Build dynamic header based on filters
                    filters = []
                    if status:
                        filters.append(status.replace('_', ' ').title())
                    if priority:
                        filters.append(f"{priority.title()} Priority")
                    if include_unbudgeted_only:
                        filters.append("Unbudgeted")

                    header_title = f"{' '.join(filters)} CapEx Proposals" if filters else "CapEx Proposals"

                    # Build currency breakdown for summary
                    currency_breakdown = []
                    for currency, total in currency_context['total_by_currency'].items():
                        count = currency_context['currency_counts'][currency]
                        formatted_total = format_currency_amount(total, currency)
                        currency_breakdown.append(f"  - {formatted_total} ({count} proposals)")

                    currency_summary = "\n".join(currency_breakdown) if currency_breakdown else "  - No amounts found"

                    # Summary statistics with currency breakdown
                    mixed_currency_note = "\n- 🌍 **Mixed Currencies:** Yes" if currency_context['mixed_currencies'] else ""

                    summary_stats = f"""
## 📊 {header_title}

**Summary:**
- 📈 **Total Proposals:** {total_proposals}
- 📋 **Status Groups:** {len(status_proposals)}
- 💰 **Amounts by Currency:**
{currency_summary}{mixed_currency_note}
"""

                    # Add contextual insights
                    insights = ""
                    if include_unbudgeted_only:
                        insights = f"""
> **💡 Insight:** These {total_proposals} proposals need project assignment or budget allocation.
"""
                    elif status == "pending_approval":
                        insights = f"""
> **⏳ Action Required:** {total_proposals} proposals awaiting your approval decision.
"""
                    elif status == "on_hold":
                        insights = f"""
> **⚠️ On Hold:** {total_proposals} proposals suspended - review blocking issues.
"""
                    elif priority:
                        insights = f"""
> **🎯 Priority Focus:** {total_proposals} {priority.lower()} priority proposals require attention.
"""

                    message = f"""{summary_stats}{insights}

---
*Use proposal names to get detailed information about specific proposals.*"""

                    return {
                        "message": message,
                        "dynamic_components": [
                            build_proposals_table(proposals)
                        ]
                    }
                else:
                    return f"No proposals found in workspace {workspace_id}"

            return "Mock: 3 proposals found (2 draft, 1 pending_approval)"

        except Exception as e:
            error_msg = f"Error listing proposals: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class ListApprovalsInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to list approvals for")
    account_id: str = Field(description="Account ID for multi-tenant isolation")
    status: Optional[str] = Field(default=None, description="Filter by approval status (pending, approved, rejected)")
    user_id: Optional[str] = Field(default=None, description="Filter by specific approver user ID")
    priority: Optional[str] = Field(default=None, description="Filter by proposal priority (high, medium, low)")

class ListApprovalsTool(BaseTool):
    name: str = "list_approvals"
    description: str = "List approval requests for proposals in a workspace. Can filter by status, specific user, and priority"
    args_schema: Type[BaseModel] = ListApprovalsInput

    logger: Any = Field(default=None, exclude=True)
    approval_service: Any = Field(default=None, exclude=True)

    def __init__(self, approval_service=None, **kwargs):
        super().__init__(**kwargs)
        self.approval_service = approval_service
        self.logger = get_logger(__name__)

    def _run(self, workspace_id: str, account_id: str, status: Optional[str] = None, user_id: Optional[str] = None, priority: Optional[str] = None) -> str:
        """List approvals synchronously"""
        return "Use async version for actual data"

    async def _arun(self, workspace_id: str, account_id: str, status: Optional[str] = None, user_id: Optional[str] = None, priority: Optional[str] = None) -> str:
        """List all approval requests in a workspace"""
        try:
            if self.logger:
                self.logger.info(f"Listing approvals for workspace: {workspace_id}, status: {status}, user_id: {user_id}, priority: {priority}")

            if self.approval_service:
                # Use provided user_id or fallback to account_id
                effective_user_id = user_id or account_id

                approvals_result = await self.approval_service.list_user_approvals(
                    user_id=effective_user_id,
                    account_id=account_id,
                    workspace_id=workspace_id,
                    status=status,
                    limit=50
                )

                # Check if the result is successful and extract data
                if not approvals_result.success:
                    return f"Error fetching approvals: {approvals_result.message}"

                approvals = approvals_result.data.get('approvals', []) if approvals_result.data else []

                # Filter by priority if specified
                if priority and approvals:
                    filtered_approvals = []
                    for a in approvals:
                        # Priority is at the top level in approval data, not nested in 'proposal'
                        approval_priority = a.get('priority', '').lower() if a.get('priority') else ''
                        if priority.lower() in approval_priority:
                            filtered_approvals.append(a)
                    approvals = filtered_approvals

                if approvals:
                    # Group approvals by status
                    status_approvals = {}
                    for a in approvals:
                        status = a.get('status') or 'unknown'
                        if status not in status_approvals:
                            status_approvals[status] = []
                        status_approvals[status].append(a)

                    # Calculate totals
                    total_approvals = len(approvals)
                    pending_approvals = len([a for a in approvals if a.get('status') == 'pending'])

                    # Create approval list
                    approval_list = []
                    for status, status_app_list in sorted(status_approvals.items()):
                        approval_list.append(f"\n🔍 {status.upper()} Approvals ({len(status_app_list)}):")

                        for a in sorted(status_app_list, key=lambda x: x.get('created_at', ''), reverse=True):
                            created_date = a.get('created_at', 'Unknown')
                            formatter = LocaleAwareFormatter()

                            if isinstance(created_date, str) and created_date != 'Unknown':
                                # Try to format the date if it's a string
                                try:
                                    from datetime import datetime
                                    dt = datetime.fromisoformat(created_date.replace('Z', '+00:00'))
                                    created_date = formatter.format_date(dt)
                                except:
                                    pass
                            proposal_name = a.get('proposal_name', 'Unknown Proposal')

                            approval_list.append(
                                f"  • {proposal_name} (Approval ID: {a.get('id', 'Unknown')})"
                                f"\n    Requested: {created_date} | Requester: {a.get('requester_name', 'Unknown')}"
                                f"\n    Amount: {a.get('amount_display', '₹0.0L')} | Priority: {a.get('priority_display', 'Unknown')}"
                            )

                    approval_summary = "\n".join(approval_list)

                    return f"""🔍 Approval Requests - Workspace {workspace_id}

📋 Total Approvals: {total_approvals}
⏳ Pending Approvals: {pending_approvals}
📊 Status Breakdown: {len(status_approvals)} different statuses

{approval_summary}

---
💡 Use this information to track approval progress and understand workflow bottlenecks."""
                else:
                    return f"No approval requests found in workspace {workspace_id}"

            return "Mock: 2 approval requests found (1 pending, 1 approved)"

        except Exception as e:
            error_msg = f"Error listing approvals: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class ListProposalsByProjectInput(BaseModel):
    project_name: str = Field(description="Name or ID of the AOP project to filter proposals")
    workspace_id: str = Field(description="Workspace ID to search in")
    account_id: str = Field(description="Account ID for multi-tenant isolation")
    status: Optional[str] = Field(default=None, description="Optional status filter")

class ListProposalsByProjectTool(BaseTool):
    name: str = "list_proposals_by_project"
    description: str = "List all proposals associated with a specific AOP project"
    args_schema: Type[BaseModel] = ListProposalsByProjectInput

    logger: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)

    def __init__(self, proposal_service=None, **kwargs):
        super().__init__(**kwargs)
        self.proposal_service = proposal_service
        self.logger = get_logger(__name__)

    def _run(self, project_name: str, workspace_id: str, account_id: str, status: Optional[str] = None) -> str:
        """List proposals by project synchronously"""
        return "Use async version for actual data"

    async def _arun(self, project_name: str, workspace_id: str, account_id: str, status: Optional[str] = None) -> str:
        """List all proposals associated with a specific project"""
        try:
            # Fix common status confusion: "pending" should be "pending_approval"
            if status == "pending":
                status = "pending_approval"
                if self.logger:
                    self.logger.warning("Status 'pending' automatically corrected to 'pending_approval'")

            if self.logger:
                self.logger.info(f"Listing proposals for project: {project_name} in workspace: {workspace_id}")

            if self.proposal_service:
                proposals_result = await self.proposal_service.list_proposals(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    status=status,
                    limit=100
                )

                if not proposals_result.success:
                    return f"Error fetching proposals: {proposals_result.message}"

                proposals = proposals_result.data.get('items', []) if proposals_result.data else []

                # Filter proposals by project
                project_proposals = []
                for p in proposals:
                    aop_project_name = p.get('aop_project_name', '').lower()

                    # Check if project name matches
                    if (project_name.lower() in aop_project_name or
                        aop_project_name in project_name.lower()):
                        project_proposals.append(p)

                if project_proposals:
                    # Get currency context for the project proposals
                    currency_context = get_currency_context(project_proposals)

                    # Create markdown formatted proposal table
                    if len(project_proposals) > 0:
                        proposal_table = [
                            "\n| Proposal | Amount | Status | Priority | Created |",
                            "|----------|--------|--------|----------|---------|"
                        ]

                        for p in sorted(project_proposals, key=lambda x: getattr(x.get('proposal'), 'created_at', None) or '', reverse=True):
                            proposal_entity = p.get('proposal')
                            if not proposal_entity:
                                continue

                            amount = getattr(proposal_entity, 'amount', 0) or 0
                            currency = getattr(proposal_entity, 'currency', 'Lacs')
                            title = getattr(proposal_entity, 'name', 'Unknown')
                            proposal_status = getattr(proposal_entity, 'status', 'Unknown').replace('_', ' ').title()
                            priority = getattr(proposal_entity, 'priority', 'Medium')
                            created_date = getattr(proposal_entity, 'created_at', 'Unknown')

                            # Format date
                            if isinstance(created_date, str) and created_date != 'Unknown':
                                try:
                                    from datetime import datetime
                                    dt = datetime.fromisoformat(created_date.replace('Z', '+00:00'))
                                    created_date = dt.strftime('%d/%m/%Y')
                                except:
                                    pass

                            # Status and priority emojis
                            status_emoji = {
                                "draft": "📝", "pending approval": "⏳", "approved": "✅",
                                "rejected": "❌", "on hold": "⏸️", "cancelled": "🚫"
                            }.get(proposal_status.lower(), "📋")

                            priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(priority.lower(), "⚪")

                            # Format amount with currency awareness
                            formatted_amount = format_currency_amount(amount, currency)

                            proposal_table.append(
                                f"| **{title}** | {formatted_amount} | {status_emoji} {proposal_status} | {priority_emoji} {priority} | {created_date} |"
                            )

                        proposal_summary = "\n".join(proposal_table)
                    else:
                        proposal_summary = "\n*No proposals found for this project.*"

                    # Build currency breakdown for the project
                    currency_breakdown = []
                    for currency, total in currency_context['total_by_currency'].items():
                        count = currency_context['currency_counts'][currency]
                        formatted_total = format_currency_amount(total, currency)
                        currency_breakdown.append(f"  - {formatted_total} ({count} proposals)")

                    currency_summary = "\n".join(currency_breakdown) if currency_breakdown else "  - No amounts found"
                    mixed_currency_note = "\n- 🌍 **Mixed Currencies:** Yes" if currency_context['mixed_currencies'] else ""

                    return f"""## 📊 Proposals for Project: {project_name}

**Summary:**
- 📈 **Total Proposals:** {len(project_proposals)}
- 🏗️ **Project:** {project_name}
- 💰 **Amounts by Currency:**
{currency_summary}{mixed_currency_note}

{proposal_summary}

---
*These proposals are associated with the specified AOP project.*"""
                else:
                    return f"No proposals found for project '{project_name}' in workspace {workspace_id}"

            return f"Mock: 2 proposals found for project '{project_name}'"

        except Exception as e:
            error_msg = f"Error listing proposals for project '{project_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class GetProposalContextInput(BaseModel):
    workspace_id: str = Field(description="Workspace ID to get comprehensive proposal context")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetProposalContextTool(BaseTool):
    name: str = "get_proposal_context"
    description: str = "Get comprehensive context for proposal-related questions including projects, proposals, and approvals"
    args_schema: Type[BaseModel] = GetProposalContextInput

    logger: Any = Field(default=None, exclude=True)
    aop_service: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)
    approval_service: Any = Field(default=None, exclude=True)

    def __init__(self, aop_service=None, proposal_service=None, approval_service=None, **kwargs):
        super().__init__(**kwargs)
        self.aop_service = aop_service
        self.proposal_service = proposal_service
        self.approval_service = approval_service
        self.logger = get_logger(__name__)

    def _run(self, workspace_id: str, account_id: str) -> str:
        """Get proposal context synchronously"""
        return "Use async version for actual data"

    async def _arun(self, workspace_id: str, account_id: str) -> str:
        """Get comprehensive proposal context from all services"""
        try:
            if self.logger:
                self.logger.info(f"Getting comprehensive proposal context for workspace: {workspace_id}")

            context_parts = []

            # Get AOP Projects
            if self.aop_service:
                try:
                    projects_result = await self.aop_service.list_projects(
                        account_id=account_id,
                        workspace_id=workspace_id,
                        limit=50
                    )

                    if projects_result.success:
                        projects = projects_result.data.get('items', []) if projects_result.data else []
                        total_projects = len(projects)
                        total_budget = sum(p.get('total_budget', 0) or 0 for p in projects)

                        formatter = LocaleAwareFormatter()
                        context_parts.append(f"""📊 AOP PROJECTS OVERVIEW:
- Total Projects: {total_projects}
- Total Budget: {formatter.format_amount(total_budget)}
- Available for proposals and budget allocation""")
                    else:
                        context_parts.append("📊 AOP PROJECTS: Error fetching data")
                except Exception as e:
                    context_parts.append(f"📊 AOP PROJECTS: Error - {str(e)}")

            # Get Proposals
            if self.proposal_service:
                try:
                    proposals_result = await self.proposal_service.list_proposals(
                        account_id=account_id,
                        workspace_id=workspace_id,
                        limit=50
                    )

                    if proposals_result.success:
                        proposals = proposals_result.data.get('items', []) if proposals_result.data else []
                        total_proposals = len(proposals)
                        total_amount = sum(p.get('total_amount', 0) or 0 for p in proposals)

                        # Count by status
                        status_counts = {}
                        for p in proposals:
                            status = p.get('status') or 'unknown'
                            status_counts[status] = status_counts.get(status, 0) + 1

                        status_summary = ", ".join([f"{status}: {count}" for status, count in status_counts.items()])

                        formatter = LocaleAwareFormatter()
                        context_parts.append(f"""📋 PROPOSALS OVERVIEW:
- Total Proposals: {total_proposals}
- Total Amount: {formatter.format_amount(total_amount)}
- Status Breakdown: {status_summary}""")
                    else:
                        context_parts.append("📋 PROPOSALS: Error fetching data")
                except Exception as e:
                    context_parts.append(f"📋 PROPOSALS: Error - {str(e)}")

            # Get Approvals
            if self.approval_service:
                try:
                    approvals_result = await self.approval_service.list_user_approvals(
                        user_id=account_id,  # Using account_id as user_id for now
                        account_id=account_id,
                        workspace_id=workspace_id,
                        limit=50
                    )

                    if approvals_result.success:
                        approvals = approvals_result.data.get('approvals', []) if approvals_result.data else []
                        total_approvals = len(approvals)
                        pending_approvals = len([a for a in approvals if a.get('status') == 'pending'])

                        context_parts.append(f"""🔍 APPROVALS OVERVIEW:
- Total Approvals: {total_approvals}
- Pending Approvals: {pending_approvals}
- Approval workflow status""")
                    else:
                        context_parts.append("🔍 APPROVALS: Error fetching data")
                except Exception as e:
                    context_parts.append(f"🔍 APPROVALS: Error - {str(e)}")

            if context_parts:
                context_summary = "\n\n".join(context_parts)
                return f"""🎯 COMPREHENSIVE PROPOSAL CONTEXT - Workspace {workspace_id}

{context_summary}

---
💡 This context provides a complete overview for proposal-related questions and decision making."""
            else:
                return f"No services available to fetch proposal context for workspace {workspace_id}"

        except Exception as e:
            error_msg = f"Error getting proposal context: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class GetProposalDetailsInput(BaseModel):
    proposal_name: str = Field(description="Name or title of the proposal to get details for")
    workspace_id: str = Field(description="Workspace ID for multi-tenant isolation")
    account_id: str = Field(description="Account ID for multi-tenant isolation")
    focus: Optional[str] = Field(default=None, description="Focus area: 'business_case', 'key_features', 'budget', 'timeline', or 'all'")

class GetApprovalStepsInput(BaseModel):
    proposal_name: str = Field(description="Name or title of the proposal to get approval workflow steps for")
    workspace_id: Optional[str] = Field(default=None, description="Workspace ID for multi-tenant isolation")
    account_id: str = Field(description="Account ID for multi-tenant isolation")

class GetProposalDetailsTool(BaseTool):
    name: str = "get_proposal_details"
    description: str = "Get detailed information about a specific proposal. Can focus on business case, key features, budget analysis, timeline, or comprehensive details"
    args_schema: Type[BaseModel] = GetProposalDetailsInput

    logger: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)
    approval_service: Any = Field(default=None, exclude=True)

    def __init__(self, proposal_service=None, approval_service=None, **kwargs):
        super().__init__(**kwargs)
        self.proposal_service = proposal_service
        self.approval_service = approval_service
        self.logger = get_logger(__name__)

    def _run(self, proposal_name: str, workspace_id: str, account_id: str, focus: Optional[str] = None) -> str:
        """Get proposal details synchronously"""
        return "Use async version for actual data"

    async def _arun(self, proposal_name: str, workspace_id: str, account_id: str, focus: Optional[str] = None) -> Union[str, Dict[str, Any]]:
        """Get detailed information about a specific proposal"""
        try:
            if self.logger:
                self.logger.info(f"Getting details for proposal: {proposal_name} in workspace: {workspace_id}")

            if self.proposal_service:
                # First, get all proposals to find the matching one
                proposals_result = await self.proposal_service.list_proposals(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )

                if not proposals_result.success:
                    return f"Error fetching proposals: {proposals_result.message}"

                proposals = proposals_result.data.get('items', []) if proposals_result.data else []

                                # Find proposal by name (case-insensitive search)
                matching_proposals = []
                for p in proposals:
                    # Handle nested proposal structure - proposals come from enriched data
                    proposal_entity = p.get('proposal')
                    if proposal_entity:
                        title = getattr(proposal_entity, 'name', '').lower()
                        if proposal_name.lower() in title or title in proposal_name.lower():
                            matching_proposals.append(p)

                if matching_proposals:
                    # Take the first match (most relevant)
                    proposal_data = matching_proposals[0]

                    self.logger.info(f"proposal: {proposal_data}")

                    # Extract proposal entity from enriched data
                    proposal_entity = proposal_data.get('proposal')

                    # Get detailed proposal information from entity
                    if proposal_entity:
                        proposal_id = getattr(proposal_entity, 'id', 'Unknown')
                        title = getattr(proposal_entity, 'name', 'Unknown')
                        status = getattr(proposal_entity, 'status', 'Unknown')
                        category = getattr(proposal_entity, 'category', 'Unknown')
                        priority = getattr(proposal_entity, 'priority', 'Unknown')
                        total_amount = getattr(proposal_entity, 'amount', 0) or 0  # Entity uses 'amount' not 'total_amount'
                        currency = getattr(proposal_entity, 'currency', 'Lacs')
                        description = getattr(proposal_entity, 'description', 'No description available')
                        created_date = getattr(proposal_entity, 'created_at', 'Unknown')
                        updated_date = getattr(proposal_entity, 'updated_at', 'Unknown')
                    else:
                        # Fallback values if entity not found
                        proposal_id = 'Unknown'
                        title = 'Unknown'
                        status = 'Unknown'
                        category = 'Unknown'
                        priority = 'Unknown'
                        total_amount = 0
                        currency = 'Lacs'
                        description = 'No description available'
                        created_date = 'Unknown'
                        updated_date = 'Unknown'

                    # Get metadata from the wrapper
                    workspace_name = proposal_data.get('workspace_name', 'Unknown')
                    department_name = proposal_data.get('department_name', 'Unknown')
                    aop_project_name = proposal_data.get('aop_project_name', 'Not assigned')
                    creator_name = proposal_data.get('creator_name', 'Unknown')
                    updater_name = proposal_data.get('updater_name', 'Unknown')
                    submitter_name = proposal_data.get('submitter_name', 'Unknown')
                    requester_name = proposal_data.get('requester_name', 'Unknown')
                    approver_name = proposal_data.get('approver_name', 'Unknown')
                    workflow_progress = proposal_data.get('workflow_progress', 'Unknown')
                    current_step = proposal_data.get('current_step', 'Unknown')
                    workflow_status = proposal_data.get('workflow_status', 'Unknown')
                    attachment_count = proposal_data.get('attachment_count', 0)

                    # Detect currency from proposal entity directly
                    detected_currency = None
                    # Check proposal entity currency (primary source)
                    if proposal_entity and hasattr(proposal_entity, 'currency'):
                        detected_currency = getattr(proposal_entity, 'currency', 'Lacs')
                    # Fallback to enriched data
                    elif 'currency' in proposal_data:
                        detected_currency = proposal_data.get('currency')

                    formatter = LocaleAwareFormatter(
                        department_data={'currency': detected_currency} if detected_currency else None
                    )

                    if isinstance(created_date, str) and created_date != 'Unknown':
                        try:
                            from datetime import datetime
                            dt = datetime.fromisoformat(created_date.replace('Z', '+00:00'))
                            created_date = formatter.format_date(dt)
                        except:
                            pass

                    if isinstance(updated_date, str) and updated_date != 'Unknown':
                        try:
                            from datetime import datetime
                            dt = datetime.fromisoformat(updated_date.replace('Z', '+00:00'))
                            updated_date = formatter.format_date(dt)
                        except:
                            pass

                    if isinstance(updated_date, str) and updated_date != 'Unknown':
                        try:
                            from datetime import datetime
                            dt = datetime.fromisoformat(updated_date.replace('Z', '+00:00'))
                            updated_date = dt.strftime('%Y-%m-%d %H:%M')
                        except:
                            pass

                    # Get creator information from enriched data (no need to extract from entity)
                    creator_name = proposal_data.get('creator_name', 'Unknown')

                    # Get approval information if available
                    approval_info = ""
                    if self.approval_service and proposal_id:
                        try:
                            approvals_result = await self.approval_service.list_user_approvals(
                                user_id=account_id,
                                account_id=account_id,
                                workspace_id=workspace_id,
                                limit=50
                            )

                            if approvals_result.success:
                                approvals = approvals_result.data.get('approvals', []) if approvals_result.data else []
                                # Find approvals for this specific proposal
                                proposal_approvals = [a for a in approvals if a.get('proposal', {}).get('id') == proposal_id]

                                if proposal_approvals:
                                    approval_info = "\n\n🔍 APPROVAL STATUS:"
                                    for approval in proposal_approvals:
                                        approval_status = approval.get('status', 'Unknown')
                                        approver_name = approval.get('approver', {}).get('name', 'Unknown') if approval.get('approver') else 'Unknown'
                                        approval_date = approval.get('created_at', 'Unknown')

                                        if isinstance(approval_date, str) and approval_date != 'Unknown':
                                            try:
                                                from datetime import datetime
                                                dt = datetime.fromisoformat(approval_date.replace('Z', '+00:00'))
                                                approval_date = dt.strftime('%Y-%m-%d')
                                            except:
                                                pass

                                        approval_info += f"\n  • Status: {approval_status.upper()}"
                                        approval_info += f"\n  • Approver: {approver_name}"
                                        approval_info += f"\n  • Date: {approval_date}"
                                else:
                                    approval_info = "\n\n🔍 APPROVAL STATUS: No approval requests found for this proposal"
                        except Exception as e:
                            approval_info = f"\n\n🔍 APPROVAL STATUS: Error fetching approval data - {str(e)}"

                    # Build focused response based on focus parameter
                    if focus == 'business_case':
                        return self._format_business_case(title, description, category, priority, total_amount, currency)
                    elif focus == 'key_features':
                        return self._format_key_features(title, description, total_amount, currency)
                    elif focus == 'budget':
                        return self._format_budget_analysis(title, proposal_data, total_amount, currency)
                    elif focus == 'timeline':
                        return self._format_timeline(title, proposal_data, created_date, updated_date)
                    else:
                        # Build comprehensive detailed response - formatter already created above
                        # Status and priority emojis
                        status_emoji = {
                            "draft": "📝", "pending_approval": "⏳", "approved": "✅",
                            "rejected": "❌", "on_hold": "⏸️", "cancelled": "🚫"
                        }.get(status.lower(), "📋")

                        priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(priority.lower(), "⚪")

                        # Format amount with currency awareness
                        formatted_amount = format_currency_amount(total_amount, currency)

                        details = f"""# 📋 {title}

## Overview
| Field | Value |
|-------|-------|
| **Amount** | {formatted_amount} |
| **Currency** | {currency} |
| **Status** | {status_emoji} {status.replace('_', ' ').title()} |
| **Priority** | {priority_emoji} {priority} |
| **Category** | {category} |
| **Department** | {department_name} |
| **AOP Project** | {aop_project_name} |
| **Attachments** | {attachment_count} file(s) |

## 👥 Team & Responsibilities
| Role | Person |
|------|--------|
| **Creator** | {creator_name} |
| **Requester** | {requester_name} |
| **Submitter** | {submitter_name if submitter_name != 'Unknown' else '*Not submitted yet*'} |
| **Approver** | {approver_name if approver_name != 'Unknown' else '*Not assigned yet*'} |
| **Last Updated by** | {updater_name if updater_name != 'Unknown' else creator_name} |

## 📅 Timeline
- **Created:** {created_date}
- **Last Updated:** {updated_date}

## 🔄 Workflow Status
- **Progress:** {workflow_progress if workflow_progress != 'Unknown' else 'Not started'}
- **Current Step:** {current_step if current_step != 'Unknown' else 'Not in workflow'}
- **Status:** {workflow_status if workflow_status != 'Unknown' else 'Not started'}

## 📝 Description
{description if description and description != 'Unknown' else '*No description available*'}

{approval_info}

---
*Use this information to make informed decisions about the proposal.*"""

                    # If there are multiple matches, mention them
                    if len(matching_proposals) > 1:
                        other_matches = []
                        for p in matching_proposals[1:]:
                            proposal_entity = p.get('proposal')
                            if proposal_entity:
                                title = getattr(proposal_entity, 'name', 'Unknown')
                                other_matches.append(title)
                        details += f"\n\n💡 Note: Found {len(matching_proposals)} proposals with similar names. Other matches: {', '.join(other_matches)}"

                    return {
                        "message": details,
                        "dynamic_components": [
                            build_dynamic_component(
                                component_type="proposal-details",
                                proposal_id=proposal_id
                            )
                        ]
                    }

                else:
                    # Return available proposals so user can see what's available
                    available_proposals = []
                    for p in proposals[:10]:
                        proposal_entity = p.get('proposal')
                        if proposal_entity:
                            title = getattr(proposal_entity, 'name', 'Unknown')
                            available_proposals.append(title)

                    proposal_list = "\n".join([f"  • {title}" for title in available_proposals])

                    return f"""❌ Proposal "{proposal_name}" not found in workspace {workspace_id}.

Available proposals in this workspace:
{proposal_list}

Total proposals in workspace: {len(proposals)}

Please try searching with a different proposal name or check the list above."""

            return f"Mock: Detailed information for proposal '{proposal_name}'"

        except Exception as e:
            error_msg = f"Error getting proposal details for '{proposal_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

    def _format_business_case(self, title: str, description: str, category: str, priority: str, amount, currency: str) -> str:
        """Format business case focused response"""
        formatted_amount = format_currency_amount(amount, currency)
        return f"""💼 BUSINESS USE CASE: {title}

🎯 PURPOSE & JUSTIFICATION:
{description}

📊 BUSINESS CONTEXT:
• Category: {category}
• Priority: {priority}
• Investment Amount: {formatted_amount}

🔍 BUSINESS VALUE:
{self._extract_business_value(description)}

📈 EXPECTED OUTCOMES:
{self._extract_expected_outcomes(description)}

---
💡 This proposal's business case focuses on strategic value and operational improvements."""

    def _format_key_features(self, title: str, description: str, amount, currency: str) -> str:
        """Format key features focused response"""
        formatted_amount = format_currency_amount(amount, currency)
        return f"""🔧 KEY FEATURES: {title}

💰 Investment: {formatted_amount}

🚀 MAIN FEATURES:
{self._extract_key_features(description)}

🛠️ TECHNICAL CAPABILITIES:
{self._extract_technical_features(description)}

📦 DELIVERABLES:
{self._extract_deliverables(description)}

---
💡 These are the core features and capabilities this proposal will deliver."""

    def _format_budget_analysis(self, title: str, proposal_data: dict, amount, currency: str) -> str:
        """Format budget analysis focused response"""
        aop_project_name = proposal_data.get('aop_project_name', 'Not assigned')
        department_name = proposal_data.get('department_name', 'Unknown')
        formatted_amount = format_currency_amount(amount, currency)

        return f"""💰 BUDGET ANALYSIS: {title}

🏦 FINANCIAL OVERVIEW:
• Requested Amount: {formatted_amount}
• Currency: {currency}
• AOP Project: {aop_project_name}
• Department: {department_name}

📊 BUDGET ALLOCATION:
{self._analyze_budget_breakdown(amount, currency)}

🎯 FUNDING STATUS:
• Budget Status: {'Budgeted' if aop_project_name != 'Not assigned' else 'Unbudgeted'}
• Available Budget: To be checked against project allocation
• Department Budget Impact: To be assessed

---
💡 This analysis shows the financial requirements and budget alignment."""

    def _format_timeline(self, title: str, proposal_data: dict, created_date: str, updated_date: str) -> str:
        """Format timeline focused response"""
        status = proposal_data.get('proposal', {}).get('status', 'Unknown')

        return f"""📅 PROJECT TIMELINE: {title}

⏰ PROPOSAL TIMELINE:
• Created: {created_date}
• Last Updated: {updated_date}
• Current Status: {status.upper()}

🗓️ PROJECT PHASES:
{self._extract_project_timeline(proposal_data.get('proposal', {}).get('description', ''))}

🎯 MILESTONES:
{self._extract_milestones(proposal_data.get('proposal', {}).get('description', ''))}

🚦 CURRENT PROGRESS:
• Phase: {status}
• Next Steps: {self._get_next_steps(status)}

---
💡 This timeline shows the project phases and key milestones."""

    def _extract_business_value(self, description: str) -> str:
        """Extract business value from description"""
        if not description or description == 'No description available':
            return "• Business value to be defined in proposal details"

        # Simple keyword-based extraction
        value_indicators = ['benefit', 'value', 'roi', 'return', 'efficiency', 'cost saving', 'revenue']
        value_parts = []

        sentences = description.split('.')
        for sentence in sentences:
            if any(indicator in sentence.lower() for indicator in value_indicators):
                value_parts.append(f"• {sentence.strip()}")

        return '\n'.join(value_parts) if value_parts else "• Business value details to be extracted from proposal"

    def _extract_expected_outcomes(self, description: str) -> str:
        """Extract expected outcomes from description"""
        if not description or description == 'No description available':
            return "• Expected outcomes to be defined"

        outcome_indicators = ['outcome', 'result', 'achieve', 'deliver', 'improve', 'increase', 'reduce']
        outcome_parts = []

        sentences = description.split('.')
        for sentence in sentences:
            if any(indicator in sentence.lower() for indicator in outcome_indicators):
                outcome_parts.append(f"• {sentence.strip()}")

        return '\n'.join(outcome_parts) if outcome_parts else "• Expected outcomes to be detailed in proposal"

    def _extract_key_features(self, description: str) -> str:
        """Extract key features from description"""
        if not description or description == 'No description available':
            return "• Key features to be detailed in proposal"

        feature_indicators = ['feature', 'capability', 'function', 'include', 'provide', 'enable']
        feature_parts = []

        sentences = description.split('.')
        for sentence in sentences:
            if any(indicator in sentence.lower() for indicator in feature_indicators):
                feature_parts.append(f"• {sentence.strip()}")

        return '\n'.join(feature_parts) if feature_parts else "• Features to be extracted from detailed proposal"

    def _extract_technical_features(self, description: str) -> str:
        """Extract technical features from description"""
        tech_indicators = ['system', 'technology', 'software', 'hardware', 'platform', 'integration']
        tech_parts = []

        if description and description != 'No description available':
            sentences = description.split('.')
            for sentence in sentences:
                if any(indicator in sentence.lower() for indicator in tech_indicators):
                    tech_parts.append(f"• {sentence.strip()}")

        return '\n'.join(tech_parts) if tech_parts else "• Technical capabilities to be defined"

    def _extract_deliverables(self, description: str) -> str:
        """Extract deliverables from description"""
        deliverable_indicators = ['deliver', 'deliverable', 'output', 'produce', 'create', 'build']
        deliverable_parts = []

        if description and description != 'No description available':
            sentences = description.split('.')
            for sentence in sentences:
                if any(indicator in sentence.lower() for indicator in deliverable_indicators):
                    deliverable_parts.append(f"• {sentence.strip()}")

        return '\n'.join(deliverable_parts) if deliverable_parts else "• Deliverables to be specified in proposal"

    def _analyze_budget_breakdown(self, amount, currency: str) -> str:
        """Analyze budget breakdown"""
        # Simple breakdown estimation
        categories = {
            'Personnel': 0.4,
            'Technology/Equipment': 0.3,
            'Operations': 0.2,
            'Contingency': 0.1
        }

        # Ensure amount is float for calculations
        try:
            amount_float = float(amount) if amount else 0.0
        except (ValueError, TypeError):
            amount_float = 0.0

        breakdown = []
        for category, percentage in categories.items():
            allocation = amount_float * percentage
            formatted_allocation = format_currency_amount(allocation, currency)
            breakdown.append(f"• {category}: {formatted_allocation} ({percentage:.0%})")

        return '\n'.join(breakdown)

    def _extract_project_timeline(self, description: str) -> str:
        """Extract project timeline from description"""
        timeline_indicators = ['phase', 'stage', 'week', 'month', 'quarter', 'timeline', 'schedule']
        timeline_parts = []

        if description and description != 'No description available':
            sentences = description.split('.')
            for sentence in sentences:
                if any(indicator in sentence.lower() for indicator in timeline_indicators):
                    timeline_parts.append(f"• {sentence.strip()}")

        return '\n'.join(timeline_parts) if timeline_parts else "• Project phases to be defined in detailed planning"

    def _extract_milestones(self, description: str) -> str:
        """Extract milestones from description"""
        milestone_indicators = ['milestone', 'deadline', 'completion', 'delivery', 'launch', 'go-live']
        milestone_parts = []

        if description and description != 'No description available':
            sentences = description.split('.')
            for sentence in sentences:
                if any(indicator in sentence.lower() for indicator in milestone_indicators):
                    milestone_parts.append(f"• {sentence.strip()}")

        return '\n'.join(milestone_parts) if milestone_parts else "• Key milestones to be established"

    def _get_next_steps(self, status: str) -> str:
        """Get next steps based on current status"""
        status_map = {
            'draft': 'Complete proposal details and submit for review',
            'submitted': 'Await initial review and feedback',
            'under_review': 'Address review comments and provide clarifications',
            'pending_approval': 'Await approval decision from designated approvers',
            'approved': 'Begin project execution and implementation',
            'rejected': 'Review rejection reasons and consider resubmission',
            'on_hold': 'Await resolution of blocking issues',
            'cancelled': 'Project has been cancelled'
        }

        return status_map.get(status.lower(), 'Status-specific next steps to be determined')

class GetApprovalStepsTool(BaseTool):
    name: str = "get_approval_steps"
    description: str = "Show approval workflow and approval actions for a proposal. Use when user wants to approve, reject, or see approval steps/actions for a specific proposal. Handles queries like 'approve proposal X', 'reject proposal Y', 'show approval steps for Z'."
    args_schema: Type[BaseModel] = GetApprovalStepsInput

    logger: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)

    def __init__(self, proposal_service=None, **kwargs):
        super().__init__(**kwargs)
        self.proposal_service = proposal_service
        self.logger = get_logger(__name__)

    def _run(self, proposal_name: str, workspace_id: Optional[str] = None, account_id: str = None) -> str:
        """Get approval steps synchronously"""
        return "Use async version for actual data"

    async def _arun(self, proposal_name: str, workspace_id: Optional[str] = None, account_id: str = None) -> Union[str, Dict[str, Any]]:
        """Get approval workflow steps for a specific proposal"""
        try:
            if self.logger:
                self.logger.info(f"Getting approval steps for proposal: {proposal_name} in workspace: {workspace_id}")

        
            # Use proposal service to find matching proposal by name
            proposal_entity = await self.proposal_service.get_matching_proposal_by_name(
                proposal_name=proposal_name,
                account_id=account_id,
                workspace_id=workspace_id
            )

            if proposal_entity:
                title = getattr(proposal_entity, 'name', 'Unknown')
                proposal_id = getattr(proposal_entity, 'id', None)

                # Return the proposal with dynamic component
                return {
                    "message": f"Approval workflow steps for proposal '{title}'",
                    "dynamic_components": [
                        build_dynamic_component(
                            component_type="approval-workflow-steps",
                            proposal_id=str(proposal_id)
                        )
                    ]
                }
            else:
                # Proposal not found - show available proposals in a table
                proposals_result = await self.proposal_service.list_proposals(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    status='pending_approval',  # Show proposals awaiting approval
                    limit=50
                )

                if proposals_result.success:
                    proposals = proposals_result.data.get('items', []) if proposals_result.data else []

                    if proposals:
                        return {
                            "message": f"❌ Proposal '{proposal_name}' not found. Here are available proposals awaiting approval: [DO NOT LIST THE PROPOSALS, THERE WILL BE A TABLE BELOW THIS MESSAGE]",
                            "dynamic_components": [
                                build_proposals_table(proposals, actions=['approve'])
                            ]
                        }

                return f"❌ Proposal '{proposal_name}' not found and no proposals are available for approval."

        except Exception as e:
            error_msg = f"Error getting approval steps for '{proposal_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg

class CreateProposalInput(BaseModel):
    """Input for creating a new proposal"""
    initial_data: Optional[ProposalInitialData] = Field(
        default=None,
        description="Optional pre-filled proposal data"
    )

class CreateProposalTool(BaseTool):
    name: str = "create_proposal"
    description: str = "Create a new CapEx proposal with an interactive form. Use this when the user wants to create, submit, or start a new proposal."
    args_schema: Type[BaseModel] = CreateProposalInput

    logger: Any = Field(default=None, exclude=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.logger = get_logger(__name__)

    def _run(self) -> str:
        """Create proposal synchronously"""
        return "Use async version for actual data"

    async def _arun(self, initial_data: Optional[ProposalInitialData] = None) -> Dict[str, Any]:
        """Show proposal creation form"""
        try:
            if self.logger:
                self.logger.info(f"Showing proposal creation form with initial_data: {initial_data}")

            # Convert Pydantic model to dict if provided, excluding None values
            initial_data_dict = None
            if initial_data:
                initial_data_dict = initial_data.model_dump(exclude_none=True)

            # Build the form component with optional pre-filled data
            form_component = build_dynamic_component(
                component_type="form-proposal",
                initial_values=initial_data_dict
            ) if initial_data_dict else build_dynamic_component(component_type="form-proposal")

            return {
                "message": "Here's the form to create a new proposal",
                "dynamic_components": [form_component]
            }

        except Exception as e:
            error_msg = f"Error showing proposal creation form: {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return {"message": error_msg}

class EditProposalInput(BaseModel):
    """Input for editing an existing proposal"""
    proposal_name: str = Field(description="Name or title of the proposal to edit")
    workspace_id: Optional[str] = Field(default=None, description="Workspace ID for multi-tenant isolation (auto-determined if not provided)")
    account_id: str = Field(description="Account ID for multi-tenant isolation")
    initial_data: Optional[ProposalInitialData] = Field(
        default=None,
        description="Optional pre-filled data to override existing values"
    )

class EditProposalTool(BaseTool):
    name: str = "edit_proposal"
    description: str = "Edit an existing CapEx proposal with a pre-filled form. Use this when the user wants to modify, update, or edit a proposal."
    args_schema: Type[BaseModel] = EditProposalInput

    logger: Any = Field(default=None, exclude=True)
    proposal_service: Any = Field(default=None, exclude=True)

    def __init__(self, proposal_service=None, **kwargs):
        super().__init__(**kwargs)
        self.proposal_service = proposal_service
        self.logger = get_logger(__name__)

    def _run(self, proposal_name: str, workspace_id: Optional[str] = None, account_id: str = None, initial_data: Optional[ProposalInitialData] = None) -> str:
        """Edit proposal synchronously"""
        return "Use async version for actual data"

    async def _arun(self, proposal_name: str, workspace_id: Optional[str] = None, account_id: str = None, initial_data: Optional[ProposalInitialData] = None) -> Union[str, Dict[str, Any]]:
        """Show proposal edit form with pre-filled data"""
        try:
            if self.logger:
                self.logger.info(f"Showing edit form for proposal: {proposal_name} in workspace: {workspace_id} with initial_data: {initial_data}")

            if self.proposal_service:
                # First, get all proposals to find the matching one
                proposals_result = await self.proposal_service.list_proposals(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    limit=100
                )

                if not proposals_result.success:
                    return f"Error fetching proposals: {proposals_result.message}"

                proposals = proposals_result.data.get('items', []) if proposals_result.data else []

                # Find proposal by name (case-insensitive search)
                matching_proposals = []
                for p in proposals:
                    # Handle nested proposal structure - proposals come from enriched data
                    proposal_entity = p.get('proposal')
                    if proposal_entity:
                        title = getattr(proposal_entity, 'name', '').lower()
                        if proposal_name.lower() in title or title in proposal_name.lower():
                            matching_proposals.append(p)

                if matching_proposals:
                    # Take the first match (most relevant)
                    proposal_data = matching_proposals[0]

                    # Extract proposal entity from enriched data
                    proposal_entity = proposal_data.get('proposal')

                    if proposal_entity:
                        proposal_id = getattr(proposal_entity, 'id', None)
                        title = getattr(proposal_entity, 'name', 'Unknown')

                        if proposal_id:
                            # Convert Pydantic model to dict if provided, excluding None values
                            initial_data_dict = None
                            if initial_data:
                                initial_data_dict = initial_data.model_dump(exclude_none=True)

                            # Build form component with proposal_id and optional initial_data
                            form_component = build_dynamic_component(
                                component_type="form-proposal",
                                proposal_id=str(proposal_id),
                                initial_values=initial_data_dict
                            ) if initial_data_dict else build_dynamic_component(
                                component_type="form-proposal",
                                proposal_id=str(proposal_id)
                            )

                            return {
                                "message": f"Here's the form to edit '{title}'",
                                "dynamic_components": [form_component]
                            }
                        else:
                            return f"Error: Could not find ID for proposal '{title}'"
                    else:
                        return f"Error: Could not extract proposal entity from data"

                else:
                    # Return available proposals so user can see what's available
                    available_proposals = []
                    for p in proposals[:10]:
                        proposal_entity = p.get('proposal')
                        if proposal_entity:
                            title = getattr(proposal_entity, 'name', 'Unknown')
                            available_proposals.append(title)

                    proposal_list = "\n".join([f"  • {title}" for title in available_proposals])

                    return f"""❌ Proposal "{proposal_name}" not found in workspace {workspace_id}.

Available proposals in this workspace:
{proposal_list}

Total proposals in workspace: {len(proposals)}

Please try searching with a different proposal name or check the list above."""

            return f"Error: Proposal service not available"

        except Exception as e:
            error_msg = f"Error showing proposal edit form for '{proposal_name}': {str(e)}"
            if self.logger:
                self.logger.error(error_msg)
            return error_msg


class ProposalWorkflowStepActionTool(BaseTool):
    """Tool to initiate workflow step actions (reject/hold/release) on proposals"""
    name: str = "proposal_workflow_step_action"
    description: str = """
    Initiate a workflow step action (reject/hold/release) on a proposal.
    Returns a form for the user to provide a reason/comment for their decision.
    Use this when the user wants to reject, hold, or release a proposal approval.
    """
    args_schema: Type[BaseModel] = ProposalWorkflowStepActionInput

    logger: Any = Field(default=None, exclude=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.logger = get_logger(__name__)

    def _run(self, **kwargs) -> str:
        """Synchronous fallback"""
        return "Use async version (_arun) for actual data"

    async def _arun(
        self,
        workflow_run_id: str,
        step_id: str,
        proposal_name: str,
        proposal_id: str,
        action: str,
        workspace_id: Optional[str] = None,
        account_id: str = None,
    ) -> Union[str, Dict[str, Any]]:
        """Initiate workflow step action and return approval form"""
        try:
            if self.logger:
                self.logger.info(
                    f"Initiating {action} action for proposal '{proposal_name}' "
                    f"(workflow_run_id: {workflow_run_id}, step_id: {step_id})"
                )

            # Convert action to lowercase for consistency
            action_lower = action.lower() if isinstance(action, str) else action.value

            # Build and return dynamic component
            return {
                "message": f"Please provide details for {action_lower}ing the proposal '{proposal_name}'",
                "dynamic_components": [
                    build_dynamic_component(
                        component_type="form-approval-reason",
                        action=action_lower,
                        proposal_id=proposal_id,
                        workflow_run_id=workflow_run_id,
                        step_id=step_id
                    )
                ]
            }

        except Exception as e:
            error_msg = f"Error initiating workflow step action: {str(e)}"
            if self.logger:
                self.logger.error(error_msg, exc_info=True)
            return error_msg


class ProposalTools:
    """Collection of proposal-related tools"""

    def __init__(self, aop_service=None, proposal_service=None, approval_service=None):
        self.aop_service = aop_service
        self.proposal_service = proposal_service
        self.approval_service = approval_service

    def get_list_aop_projects_tool(self) -> ListAOPProjectsTool:
        """Get the list AOP projects tool instance"""
        return ListAOPProjectsTool(aop_service=self.aop_service)

    def get_list_proposals_tool(self) -> ListProposalsTool:
        """Get the list proposals tool instance"""
        return ListProposalsTool(proposal_service=self.proposal_service)

    def get_list_approvals_tool(self) -> ListApprovalsTool:
        """Get the list approvals tool instance"""
        return ListApprovalsTool(approval_service=self.approval_service)

    def get_proposal_context_tool(self) -> GetProposalContextTool:
        """Get the proposal context tool instance"""
        return GetProposalContextTool(
            aop_service=self.aop_service,
            proposal_service=self.proposal_service,
            approval_service=self.approval_service
        )

    def get_proposal_details_tool(self) -> GetProposalDetailsTool:
        """Get the proposal details tool instance"""
        return GetProposalDetailsTool(
            proposal_service=self.proposal_service,
            approval_service=self.approval_service
        )

    def get_list_proposals_by_project_tool(self) -> ListProposalsByProjectTool:
        """Get the list proposals by project tool instance"""
        return ListProposalsByProjectTool(proposal_service=self.proposal_service)

    def get_create_proposal_tool(self) -> CreateProposalTool:
        """Get the create proposal tool instance"""
        return CreateProposalTool()

    def get_edit_proposal_tool(self) -> EditProposalTool:
        """Get the edit proposal tool instance"""
        return EditProposalTool(proposal_service=self.proposal_service)

    def get_approval_steps_tool(self) -> GetApprovalStepsTool:
        """Get the approval steps tool instance"""
        return GetApprovalStepsTool(proposal_service=self.proposal_service)

    def get_proposal_workflow_step_action_tool(self) -> ProposalWorkflowStepActionTool:
        """Get the proposal workflow step action tool instance"""
        return ProposalWorkflowStepActionTool()

    def get_all_tools(self) -> list:
        """Get all proposal tools"""
        return [
            self.get_list_aop_projects_tool(),
            self.get_list_proposals_tool(),
            self.get_list_approvals_tool(),
            self.get_proposal_context_tool(),
            self.get_proposal_details_tool(),
            self.get_list_proposals_by_project_tool(),
            self.get_create_proposal_tool(),
            self.get_edit_proposal_tool(),
            self.get_approval_steps_tool(),
            self.get_proposal_workflow_step_action_tool()
        ]
