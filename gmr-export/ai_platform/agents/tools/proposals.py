"""
Proposal-related agent tools.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence
from uuid import UUID

from core_platform.services.finance.capex import CapExProposalService
from core_platform.dynamic_components import build_dynamic_component
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from pydantic import Field, ValidationError

from flow.tools.registry import logger
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput
from .proposal_models import (
    ProposalCategory,
    ProposalInitialData,
    ProposalWorkflowStepActionInput,
    WorkflowStepAction,
    GetApprovalStepsInput,
    GetApprovalStepsOutput,
    CreateProposalInput,
    CreateProposalOutput,
    EditProposalInput,
    EditProposalOutput,
    ProposalWorkflowStepActionToolInput,
    ProposalWorkflowStepActionToolOutput,
)

NAME_PATTERNS: Sequence[str] = (
    r"name(?:d)?",
    r"called",
    r"titled",
    r"title",
)

DESCRIPTION_PATTERNS: Sequence[str] = (
    r"description",
    r"describe(?:d)?",
    r"details?",
)

JUSTIFICATION_PATTERNS: Sequence[str] = (
    r"justification",
    r"because",
    r"reason",
    r"due to",
)

PAYBACK_PATTERNS: Sequence[str] = (
    r"payback",
    r"return on investment",
    r"\broi\b",
    r"pay\s*back",
)

START_DATE_KEYWORDS: Sequence[str] = (
    "proposed start",
    "start date",
    "starting",
    "from",
    "begin",
)

END_DATE_KEYWORDS: Sequence[str] = (
    "proposed end",
    "end date",
    "ending",
    "until",
    "through",
    "to ",
)

ISO_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}(?:[tT]\d{2}:\d{2}(?::\d{2})?(?:Z)?)?")

AMOUNT_PATTERN = re.compile(
    r"(?:amount|budget|cost)\s*(?:is|=|of|about|around|approximately|roughly)?\s*\$?"
    r"(?P<number>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>k|m|b|bn|mm|million|billion|thousand|lac|lakh|lacs|lakhs)?",
    re.IGNORECASE,
)

TOTAL_BUDGET_PATTERN = re.compile(
    r"(?:total\s+(?:budget|cost))\s*(?:is|=|of|about|around|approximately|roughly)?\s*\$?"
    r"(?P<number>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>k|m|b|bn|mm|million|billion|thousand|lac|lakh|lacs|lakhs)?",
    re.IGNORECASE,
)

UNIT_MULTIPLIERS: Dict[str, float] = {
    "k": 1_000.0,
    "thousand": 1_000.0,
    "m": 1_000_000.0,
    "mm": 1_000_000.0,
    "million": 1_000_000.0,
    "b": 1_000_000_000.0,
    "bn": 1_000_000_000.0,
    "billion": 1_000_000_000.0,
    "lac": 100_000.0,
    "lakh": 100_000.0,
    "lacs": 100_000.0,
    "lakhs": 100_000.0,
}

UUID_REGEX = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
UUID_VALUE_PATTERN = re.compile(UUID_REGEX)


def _extract_text_value(message: str, keyword_patterns: Sequence[str]) -> Optional[str]:
    """Capture quoted or delimited text after specific keywords."""
    for keyword in keyword_patterns:
        regex = re.compile(
            rf"(?:{keyword})\s*(?:is|=|:)?\s*(?P<value>\"[^\"]+\"|'[^']+'|[^\.,;\n]+)",
            re.IGNORECASE,
        )
        match = regex.search(message)
        if not match:
            continue
        value = match.group("value").strip().strip("\"'“”").strip()
        if value:
            return value
    return None


def _extract_category(lower_message: str) -> Optional[ProposalCategory]:
    if "unbudgeted" in lower_message:
        return ProposalCategory.UNBUDGETED
    if "budgeted" in lower_message:
        return ProposalCategory.BUDGETED
    return None


def _extract_amount(message: str, pattern: re.Pattern[str]) -> Optional[float]:
    match = pattern.search(message)
    if not match:
        return None

    number_str = match.group("number")
    unit = match.group("unit") or ""

    try:
        value = float(number_str.replace(",", ""))
    except ValueError:
        return None

    multiplier = UNIT_MULTIPLIERS.get(unit.lower(), 1.0)
    return value * multiplier


def _extract_date(message: str, keywords: Sequence[str]) -> Optional[str]:
    lower_message = message.lower()
    for keyword in keywords:
        idx = lower_message.find(keyword)
        if idx == -1:
            continue
        segment = message[idx:]
        match = ISO_DATE_PATTERN.search(segment)
        if match:
            return match.group(0)
    return None


def _extract_uuid_with_labels(message: str, labels: Sequence[str]) -> Optional[str]:
    """Extract UUID-like values following specific labels."""
    for label in labels:
        pattern = re.compile(
            rf"(?:{label})(?:\s+id)?\s*(?:is|=|:|#)?\s*(?P<uuid>{UUID_REGEX})",
            re.IGNORECASE,
        )
        match = pattern.search(message)
        if match:
            return match.group("uuid")
    generic_match = UUID_VALUE_PATTERN.search(message)
    if generic_match:
        return generic_match.group(0)
    return None


def _extract_proposal_name_from_action(message: str) -> Optional[str]:
    """Extract proposal name from action phrases like 'reject approval Foo'."""
    pattern = re.compile(
        r"(?:reject|hold|release)\s+(?:approval\s+)?(?P<name>[^,;.]+)",
        re.IGNORECASE,
    )
    match = pattern.search(message)
    if not match:
        return None

    candidate = match.group("name").strip()
    candidate = re.split(r"(?:\bwith\b|\band\b|\bfor\b|,)", candidate, maxsplit=1)[0].strip()
    candidate = candidate.strip(" \"'“”‘’:-")

    lower_candidate = candidate.lower()
    if lower_candidate.startswith("proposal id") or UUID_VALUE_PATTERN.fullmatch(candidate):
        return None

    return candidate or None


def _validate_initial_data(data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return ProposalInitialData(**data).model_dump(exclude_none=True)
    except ValidationError as exc:
        cleaned = data.copy()
        for error in exc.errors():
            field = error.get("loc", [None])[0]
            if field in cleaned:
                cleaned.pop(field)
        try:
            return ProposalInitialData(**cleaned).model_dump(exclude_none=True)
        except ValidationError:
            return {}


class ListProposalsInput(ToolInput):
    status: Optional[str] = Field(
        default=None,
        description=(
            "Filter proposals by status. Common values: "
            "'pending_approval' (proposals awaiting approval), "
            "'draft' (not yet submitted), "
            "'approved', 'rejected', 'on_hold'. "
            "Use 'pending_approval' when user asks for 'pending proposals'."
        )
    )
    priority: Optional[str] = Field(default=None, description="Filter by priority: 'high', 'medium', 'low'")
    category: Optional[str] = Field(default=None, description="Filter by category: 'budgeted', 'unbudgeted'")
    department_id: Optional[UUID] = Field(default=None, description="Filter by department UUID")
    search_term: Optional[str] = Field(default=None, description="Search term for proposal name or number")
    created_by_me: bool = Field(
        default=False,
        description="If true, only show proposals created by the current user"
    )
    limit: int = Field(default=50, description="Maximum results to return")
    offset: int = Field(default=0, description="Pagination offset")


class ListProposalsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    workspace: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class GetProposalDetailInput(ToolInput):
    """Input for fetching a single proposal's details.

    Prefer proposal_id when available (e.g., from row context). Fall back to proposal_no
    when only the human-readable number is known.
    """
    proposal_id: Optional[UUID] = Field(default=None, description="UUID of the proposal")
    proposal_no: Optional[str] = Field(default=None, description="Proposal number (e.g., 'PROP-001')")


class GetProposalDetailOutput(ToolOutput):
    proposal: Dict[str, Any]
    metadata: Dict[str, Any] = {}
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class ListProposalsTool(BaseTool):
    """Return proposals visible to the current user."""

    name = "list_proposals"
    description = (
        "List CapEx proposals (spending requests) for the workspace. "
        "Use this for 'show proposals', 'pending proposals', 'my proposals', 'all proposals'. "
        "For 'pending proposals' use status='pending_approval'. "
        "NOTE: This is different from list_approvals which shows approval tasks assigned to a user."
    )
    required_permissions: tuple[str, ...] = ()
    input_model = ListProposalsInput
    output_model = ListProposalsOutput

    def __init__(self, proposal_service: CapExProposalService):
        self._proposal_service = proposal_service

    async def run(self, payload: ListProposalsInput, context: ToolContext) -> ListProposalsOutput:
        result = await self._proposal_service.list_proposals(
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            status=payload.status,
            priority=payload.priority,
            category=payload.category,
            department_id=payload.department_id,
            search_term=payload.search_term,
            created_by=context.user_id if payload.created_by_me else None,
            limit=payload.limit,
            offset=payload.offset,
        )
        logger.info(f"list proposal tool List proposals result: {result}")

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="PROPOSAL_SERVICE_ERROR",
                details={"errors": result.errors, "status": result.status.value},
            )

        data = result.data or {}
        raw_items = data.get("items", [])
        serialized_items = CapExProposalMapper.transform_entities_to_response_list(raw_items)
        dynamic_components: List[Dict[str, Any]] = []
        if serialized_items:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="proposals-table",
                    data=serialized_items,
                    actions=['details', 'approval']
                )
            )

        # Generate contextual suggestions
        suggestions = self._generate_suggestions(serialized_items, payload)

        return ListProposalsOutput(
            items=serialized_items,
            total=data.get("total", len(serialized_items)),
            workspace=data.get("workspace"),
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            suggestions=suggestions,
        )

    def _generate_suggestions(self, items: List[Dict], payload: ListProposalsInput) -> List[str]:
        """Generate contextual follow-up suggestions."""
        suggestions = []

        if items:
            # Suggest viewing first proposal's details
            first_proposal = items[0].get("proposal_no") or items[0].get("name", "")
            if first_proposal:
                suggestions.append(f"Show details for {first_proposal}")

        # Suggest based on current filter
        if payload.status == "pending_approval":
            suggestions.append("Show my pending approvals")
        elif payload.status == "draft":
            suggestions.append("Show pending proposals")
        else:
            suggestions.append("Filter by pending proposals")

        if not payload.created_by_me:
            suggestions.append("Show my proposals")

        suggestions.append("Create a new proposal")
        return suggestions[:4]

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            total = result.get("total", len(result.get("items", [])))
            if total == 0:
                return "You don't have any proposals yet. Would you like to create one?"
            elif total == 1:
                return "I found 1 proposal for you:"
            else:
                return f"You have {total} proposals:"

        # Fallback: full text for clients without component support
        items = result.get("items") if isinstance(result, dict) else None
        if not items:
            return "I couldn't find any proposals. Would you like to create a new one?"

        total = result.get("total", len(items))

        # Group by status for summary
        status_counts = {}
        total_amount = 0
        for item in items:
            status = item.get("status", "unknown")
            status_counts[status] = status_counts.get(status, 0) + 1
            amount = item.get("amount") or item.get("total_cost") or 0
            total_amount += amount

        lines = [
            f"I found {total} proposal{'s' if total != 1 else ''} for you:",
            "",
        ]

        # Add status summary if multiple statuses
        if len(status_counts) > 1:
            status_summary = ", ".join([f"{count} {status.replace('_', ' ')}" for status, count in status_counts.items()])
            lines.append(f"Status breakdown: {status_summary}")
            lines.append("")

        # Add total amount if significant
        if total_amount > 0:
            from .utils import format_inr
            lines.append(f"Total value: {format_inr(total_amount)}")
            lines.append("")

        lines.append("Recent proposals:")
        for proposal in items[:8]:
            number = proposal.get("proposal_no") or proposal.get("id", "N/A")
            title = proposal.get("name", "Unnamed")
            status = proposal.get("status", "unknown").replace("_", " ")
            amount = proposal.get("amount_display") or proposal.get("total_cost_display")

            if amount:
                lines.append(f"  {number} - {title} ({amount})")
            else:
                lines.append(f"  {number} - {title}")

        if total > 8:
            lines.append(f"  ...and {total - 8} more")

        return "\n".join(lines)


class GetProposalDetailTool(BaseTool):
    """Return enriched details for a specific proposal."""

    name = "get_proposal_detail"
    description = "Retrieve detailed information about a CapEx proposal."
    required_permissions: tuple[str, ...] = ()
    input_model = GetProposalDetailInput
    output_model = GetProposalDetailOutput

    def __init__(self, proposal_service: CapExProposalService):
        self._proposal_service = proposal_service

    async def run(self, payload: GetProposalDetailInput, context: ToolContext) -> GetProposalDetailOutput:
        """Resolve proposal either by ID (preferred) or by proposal number and return a list-style item."""
        # Auto-scope: if neither id nor number provided, prefer row_context (proposal)
        if not payload.proposal_id and not payload.proposal_no and context.row_context:
            try:
                rc = context.row_context or {}
                if isinstance(rc, dict):
                    if (rc.get("context_type") or rc.get("type")) in ("proposal", "capex_proposal"):
                        candidate = rc.get("context_id") or rc.get("proposal_no")
                        if isinstance(candidate, str) and len(candidate) >= 6:
                            payload.proposal_no = candidate
            except Exception:
                pass
        # Prefer direct ID lookup when provided
        if payload.proposal_id:
            result = await self._proposal_service.get_proposal_with_result(
                proposal_id=payload.proposal_id,
                workspace_id=context.workspace_id,
                account_id=context.account_id,
            )
        elif payload.proposal_no:
            # Use proposal number when ID is not known (e.g., from chat text)
            result = await self._proposal_service.get_proposal_by_number_with_result(
                proposal_no=payload.proposal_no,
                workspace_id=context.workspace_id,
                account_id=context.account_id,
            )
        else:
            raise ToolExecutionError(
                "Either proposal_id or proposal_no is required to fetch proposal details.",
                code="MISSING_IDENTIFIER",
                details={},
            )

        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Proposal not found",
                code="PROPOSAL_NOT_FOUND",
                details={
                    "proposal_id": str(payload.proposal_id) if payload.proposal_id else None,
                    "proposal_no": payload.proposal_no,
                },
            )

        # Normalize to the same shape used by list endpoints (ProposalListItemResponse)
        enriched = result.data
        list_item = CapExProposalMapper.to_list_item_response(enriched)
        proposal_payload = list_item.model_dump()

        # Emit a dynamic component so the UI can render comprehensive proposal details
        dynamic_components: List[Dict[str, Any]] = [
            build_dynamic_component(
                component_type="proposal-full-details",
                data=proposal_payload,
            )
        ]

        return GetProposalDetailOutput(
            proposal=proposal_payload,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            raw = result.get("proposal") if isinstance(result, dict) else {}
            number = raw.get("proposal_no") or raw.get("id", "N/A") if raw else "N/A"
            name = raw.get("name", "")
            if name:
                return f"Here's proposal {number} - {name}:"
            return f"Here are the details for proposal {number}:"

        # Fallback: full text for clients without component support
        raw = result.get("proposal") if isinstance(result, dict) else None
        if not raw or not isinstance(raw, dict):
            return "I couldn't find that proposal. Please check the proposal number and try again."

        # At this point `raw` is a ProposalListItemResponse dict from CapExProposalMapper.to_list_item_response
        number = raw.get("proposal_no") or raw.get("id", "N/A")
        name = raw.get("name") or ""
        status = (raw.get("status_display") or raw.get("status") or "unknown").replace("_", " ")
        dept = raw.get("department_name") or "Unknown department"
        amount = raw.get("amount_display") or raw.get("total_cost_display") or "N/A"
        owner = raw.get("submitted_by_name") or raw.get("requester_name") or "Unknown owner"

        lines = [
            f"Proposal {number}{f' - {name}' if name else ''}:",
            "",
            f"  Status: {status}",
            f"  Department: {dept}",
            f"  Budget: {amount}",
            f"  Requester: {owner}",
        ]

        justification = raw.get("justification")
        if justification:
            lines.append(f"  Justification: {justification}")

        return "\n".join(lines)


class GetApprovalStepsTool(BaseTool):
    """Show approval workflow and approval actions for a proposal.

    Use when user wants to approve, reject, or see approval steps/actions for a specific proposal.
    Handles queries like 'approve proposal X', 'reject proposal Y', 'show approval steps for Z'.
    Accepts either proposal name or proposal number (e.g., 'ASO-2025-001', 'PROP-001').
    """

    name = "get_approval_steps"
    description = "Show approval workflow and approval actions for a proposal. Accepts proposal name or number (e.g., 'ASO-2025-001'). Use when user wants to approve, reject, or see approval steps/actions."
    required_permissions: tuple[str, ...] = ()
    input_model = GetApprovalStepsInput
    output_model = GetApprovalStepsOutput

    def __init__(self, proposal_service: CapExProposalService):
        self._proposal_service = proposal_service

    async def run(self, payload: GetApprovalStepsInput, context: ToolContext) -> GetApprovalStepsOutput:
        """Get approval workflow steps for a specific proposal."""
        try:
            search_term = payload.proposal_no or payload.proposal_name
            logger.info(
                f"Getting approval steps for proposal: {search_term} "
                f"in workspace: {context.workspace_id}"
            )

            proposal_entity = None

            # Try by proposal number first if provided
            if payload.proposal_no:
                result = await self._proposal_service.get_proposal_by_number_with_result(
                    proposal_no=payload.proposal_no,
                    workspace_id=context.workspace_id,
                    account_id=context.account_id,
                )
                if result.success and result.data:
                    proposal_entity = result.data.get('proposal')

            # Fall back to name search
            if not proposal_entity and payload.proposal_name:
                proposal_entity = await self._proposal_service.get_matching_proposal_by_name(
                    proposal_name=payload.proposal_name,
                    account_id=context.account_id,
                    workspace_id=context.workspace_id
                )

            if proposal_entity:
                title = proposal_entity.name
                proposal_id = proposal_entity.id

                # Return the proposal with dynamic component
                return GetApprovalStepsOutput(
                    proposal_name=title,
                    proposal_id=proposal_id,
                    message=f"Approval workflow steps for proposal '{title}'",
                    dynamic_components=[
                        build_dynamic_component(
                            component_type="approval-workflow-steps",
                            proposal_id=str(proposal_id)
                        )
                    ]
                )
            else:
                # Proposal not found - show available proposals in a table
                proposals_result = await self._proposal_service.list_proposals(
                    account_id=context.account_id,
                    workspace_id=context.workspace_id,
                    status='pending_approval',  # Show proposals awaiting approval
                    limit=50
                )

                if proposals_result.success:
                    raw_items = proposals_result.data.get('items', []) if proposals_result.data else []

                    if raw_items:
                        serialized_items = CapExProposalMapper.transform_entities_to_response_list(raw_items)
                        message = f"❌ Proposal '{search_term}' not found. Here are available proposals awaiting approval:" if search_term else "Here are proposals awaiting approval:"
                        return GetApprovalStepsOutput(
                            proposal_name=search_term,
                            message=message,
                            dynamic_components=[
                                build_dynamic_component(
                                    component_type="proposals-table",
                                    data=serialized_items,
                                    actions=['details', 'approval']
                                )
                            ]
                        )

                # No proposals found at all
                message = f"❌ Proposal '{search_term}' not found and no proposals are available for approval." if search_term else "No proposals are available for approval."
                return GetApprovalStepsOutput(
                    proposal_name=search_term,
                    message=message
                )

        except Exception as e:
            logger.error(f"Error getting approval steps for '{search_term}': {str(e)}")
            raise ToolExecutionError(
                f"Error getting approval steps for '{search_term}'",
                code="APPROVAL_STEPS_ERROR",
                details={"error": str(e)}
            )

    @staticmethod
    def _extract_proposal_name(message: str) -> Optional[str]:
        """Attempt to extract the proposal name from various phrasings."""
        patterns = [
            r"proposal(?:\s+(?:named|called|titled))?\s*(?:[:=\-]|is)?\s*(?P<name>\"[^\"]+\"|'[^']+'|[^\.;,\n]+)",
            r"(?:approval|approvals|approval steps?|approval workflow|approval actions?)\s+(?:for|of)\s+(?:the\s+)?(?:proposal\s+)?(?P<name>\"[^\"]+\"|'[^']+'|[^\.;,\n]+)",
            r"(?:approve|reject|show|display|list)\s+(?:the\s+)?proposal\s*(?P<name>\"[^\"]+\"|'[^']+'|[^\.;,\n]+)",
            r"proposal\s*[:\-]\s*(?P<name>\"[^\"]+\"|'[^']+'|[^\.;,\n]+)",
        ]

        for pattern in patterns:
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                value = match.group("name").strip()
                cleaned = GetApprovalStepsTool._clean_proposal_name(value)
                if cleaned:
                    return cleaned

        # Fallback: take text after the last colon if present
        if ":" in message:
            candidate = message.rsplit(":", 1)[1].strip()
            cleaned = GetApprovalStepsTool._clean_proposal_name(candidate)
            if cleaned:
                return cleaned

        # Fallback: take words after the last occurrence of "proposal"
        lower_message = message.lower()
        last_idx = lower_message.rfind("proposal")
        if last_idx != -1:
            candidate = message[last_idx + len("proposal") :].strip()
            cleaned = GetApprovalStepsTool._clean_proposal_name(candidate)
            if cleaned:
                return cleaned

        return None

    @staticmethod
    def _clean_proposal_name(value: str) -> Optional[str]:
        """Normalize extracted proposal names."""
        value = value.strip(" \"'“”‘’:-")
        # Remove leading action words
        prefixes = (
            "approve ",
            "approval ",
            "approvals ",
            "reject ",
            "show ",
            "display ",
            "list ",
            "steps ",
            "workflow ",
            "actions ",
            "action ",
        )
        lowered = value.lower()
        changed = True
        while changed:
            changed = False
            for prefix in prefixes:
                if lowered.startswith(prefix):
                    value = value[len(prefix) :].lstrip()
                    lowered = value.lower()
                    changed = True
                    break

        value = value.strip(" \"'“”‘’:-")
        return value or None

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Provide a textual summary of the approval steps lookup."""
        if not isinstance(result, dict):
            return None

        message = result.get("message") or ""
        dynamic_components = result.get("dynamic_components") or []

        lines: List[str] = []
        if message:
            lines.append(message)

        has_workflow_component = any(
            component.get("component_type") == "approval-workflow-steps"
            for component in dynamic_components
            if isinstance(component, dict)
        )

        if has_workflow_component:
            lines.append("Use the approval workflow component to review each pending step and available actions.")
        elif dynamic_components:
            lines.append("I also provided related proposal components you can review in the UI.")
        elif not message:
            lines.append("I couldn't find approval information for that proposal.")

        return "\n\n".join(lines) if lines else None


class CreateProposalTool(BaseTool):
    """Create a new CapEx proposal with an interactive form.

    Use this when the user wants to create, submit, or start a new proposal.
    """

    name = "create_proposal"
    description = "Create a new CapEx proposal with an interactive form. Use this when the user wants to create, submit, or start a new proposal."
    required_permissions: tuple[str, ...] = ()
    input_model = CreateProposalInput
    output_model = CreateProposalOutput

    async def run(self, payload: CreateProposalInput, context: ToolContext) -> CreateProposalOutput:
        """Show proposal creation form."""
        try:
            payload_snapshot = payload.model_dump(exclude_none=True)
            logger.info(
                "Showing proposal creation form | payload=%s | user=%s | account=%s | workspace=%s",
                payload_snapshot,
                context.user_id,
                context.account_id,
                context.workspace_id,
            )

            # Convert Pydantic model to dict if provided, excluding None values
            initial_data_dict = None
            if payload.initial_data:
                initial_data_dict = payload.initial_data.model_dump(exclude_none=True)

            # Build the form component with optional pre-filled data
            form_component = build_dynamic_component(
                component_type="form-proposal",
                initial_values=initial_data_dict
            ) if initial_data_dict else build_dynamic_component(component_type="form-proposal")

            logger.info(f"create proposal tool form_component: {form_component}")

            return CreateProposalOutput(
                message="Here's the form to create a new proposal",
                dynamic_components=[form_component]
            )

        except Exception as e:
            logger.error(f"Error showing proposal creation form: {str(e)}")
            raise ToolExecutionError(
                "Error showing proposal creation form",
                code="CREATE_PROPOSAL_FORM_ERROR",
                details={"error": str(e)}
            )

    def _parse_initial_data_from_message(self, message: str) -> Dict[str, Any]:
        """Extract initial form data from the raw user utterance."""
        parsed: Dict[str, Any] = {}
        lower_message = message.lower()

        category = _extract_category(lower_message)
        if category:
            parsed["category"] = category

        name = _extract_text_value(message, NAME_PATTERNS)
        if name:
            parsed["name"] = name

        description = _extract_text_value(message, DESCRIPTION_PATTERNS)
        if description:
            parsed["description"] = description

        justification = _extract_text_value(message, JUSTIFICATION_PATTERNS)
        if justification:
            parsed["justification"] = justification

        payback = _extract_text_value(message, PAYBACK_PATTERNS)
        if payback:
            parsed["payback_roi"] = payback

        total_budget = _extract_amount(message, TOTAL_BUDGET_PATTERN)
        if total_budget is not None:
            parsed["total_budget"] = total_budget

        amount = _extract_amount(message, AMOUNT_PATTERN)
        if amount is not None:
            parsed["amount"] = amount

        start_date = _extract_date(message, START_DATE_KEYWORDS)
        end_date = _extract_date(message, END_DATE_KEYWORDS)

        if start_date:
            parsed["proposed_start_date"] = start_date
        if end_date:
            parsed["proposed_end_date"] = end_date

        if not parsed:
            return {}

        return _validate_initial_data(parsed)

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Provide the assistant-facing text so the playbook agent can return the form."""
        if not isinstance(result, dict):
            return None

        message = result.get("message")
        if message:
            return message

        return (
            "Here's the form to create a new proposal. "
            "Fill in the proposal name, description, justification, amount, "
            "category, and proposed timeline so I can submit it."
        )


class EditProposalTool(BaseTool):
    """Edit an existing CapEx proposal with a pre-filled form.

    Use this when the user wants to modify, update, or edit a proposal.
    """

    name = "edit_proposal"
    description = "Edit an existing CapEx proposal with a pre-filled form. Use this when the user wants to modify, update, or edit a proposal."
    required_permissions: tuple[str, ...] = ()
    input_model = EditProposalInput
    output_model = EditProposalOutput

    def __init__(self, proposal_service: CapExProposalService):
        self._proposal_service = proposal_service

    async def run(self, payload: EditProposalInput, context: ToolContext) -> EditProposalOutput:
        """Show proposal edit form with pre-filled data."""
        try:
            logger.info(
                f"Showing edit form for proposal: {payload.proposal_name} "
                f"in workspace: {context.workspace_id} with initial_data: {payload.initial_data}"
            )

            # First, get all proposals to find the matching one
            proposals_result = await self._proposal_service.list_proposals(
                account_id=context.account_id,
                workspace_id=context.workspace_id,
                limit=100
            )

            if not proposals_result.success:
                raise ToolExecutionError(
                    f"Error fetching proposals: {proposals_result.message}",
                    code="PROPOSAL_SERVICE_ERROR",
                    details={"errors": proposals_result.errors}
                )

            proposals = proposals_result.data.get('items', []) if proposals_result.data else []

            # Find proposal by name (case-insensitive search)
            matching_proposals = []
            for p in proposals:
                # Handle nested proposal structure - proposals come from enriched data
                proposal_entity = p.get('proposal')
                if proposal_entity:
                    title = getattr(proposal_entity, 'name', '').lower()
                    if payload.proposal_name.lower() in title or title in payload.proposal_name.lower():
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
                        if payload.initial_data:
                            initial_data_dict = payload.initial_data.model_dump(exclude_none=True)

                        # Build form component with proposal_id and optional initial_data
                        form_component = build_dynamic_component(
                            component_type="form-proposal",
                            proposal_id=str(proposal_id),
                            initial_values=initial_data_dict
                        ) if initial_data_dict else build_dynamic_component(
                            component_type="form-proposal",
                            proposal_id=str(proposal_id)
                        )

                        return EditProposalOutput(
                            proposal_name=title,
                            proposal_id=proposal_id,
                            message=f"Here's the form to edit '{title}'",
                            dynamic_components=[form_component]
                        )
                    else:
                        raise ToolExecutionError(
                            f"Could not find ID for proposal '{title}'",
                            code="PROPOSAL_ID_NOT_FOUND",
                            details={"proposal_name": title}
                        )
                else:
                    raise ToolExecutionError(
                        "Could not extract proposal entity from data",
                        code="PROPOSAL_ENTITY_ERROR",
                        details={"proposal_name": payload.proposal_name}
                    )

            else:
                # Return available proposals so user can see what's available
                available_proposals = []
                for p in proposals[:10]:
                    proposal_entity = p.get('proposal')
                    if proposal_entity:
                        title = getattr(proposal_entity, 'name', 'Unknown')
                        available_proposals.append(title)

                proposal_list = "\n".join([f"  • {title}" for title in available_proposals])

                return EditProposalOutput(
                    proposal_name=payload.proposal_name,
                    message=f"""❌ Proposal "{payload.proposal_name}" not found in workspace {context.workspace_id}.

Available proposals in this workspace:
{proposal_list}

Total proposals in workspace: {len(proposals)}

Please try searching with a different proposal name or check the list above."""
                )

        except ToolExecutionError:
            raise
        except Exception as e:
            logger.error(f"Error showing proposal edit form for '{payload.proposal_name}': {str(e)}")
            raise ToolExecutionError(
                f"Error showing proposal edit form for '{payload.proposal_name}'",
                code="EDIT_PROPOSAL_FORM_ERROR",
                details={"error": str(e)}
            )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Provide user-facing fallback text for edit requests."""
        if not isinstance(result, dict):
            return None

        proposal_name = result.get("proposal_name") or "the proposal"
        message = (result.get("message") or "").strip()
        dynamic_components = result.get("dynamic_components") or []

        lines: List[str] = []
        if message:
            lines.append(message)

        has_form_component = any(
            isinstance(component, dict) and component.get("component_type") == "form-proposal"
            for component in dynamic_components
        )

        if has_form_component:
            lines.append("Update the fields in the edit form component and submit when ready.")
        elif not message:
            lines.append(
                f"I couldn't show an edit form for '{proposal_name}'. "
                "Make sure the proposal exists or try listing proposals before editing."
            )

        if not lines:
            return (
                f"I couldn't load the edit form for '{proposal_name}'. "
                "Please double-check the proposal name and try again."
            )

        return "\n\n".join(lines)


class ProposalWorkflowStepActionTool(BaseTool):
    """Initiate workflow step actions (reject/hold/release) on proposals.

    Returns a form for the user to provide a reason/comment for their decision.
    Use this when the user wants to reject, hold, or release a proposal approval.
    """

    name = "proposal_workflow_step_action"
    description = "Initiate a workflow step action (reject/hold/release) on a proposal. Returns a form for the user to provide a reason/comment for their decision."
    required_permissions: tuple[str, ...] = ()
    input_model = ProposalWorkflowStepActionToolInput
    output_model = ProposalWorkflowStepActionToolOutput

    _ACTION_KEYWORDS: Dict[str, WorkflowStepAction] = {
        "reject": WorkflowStepAction.REJECT,
        "decline": WorkflowStepAction.REJECT,
        "turn down": WorkflowStepAction.REJECT,
        "hold": WorkflowStepAction.HOLD,
        "pause": WorkflowStepAction.HOLD,
        "release": WorkflowStepAction.RELEASE,
        "resume": WorkflowStepAction.RELEASE,
    }

    _PROPOSAL_NAME_KEYWORDS: Sequence[str] = (
        r"proposal(?:\s+(?:named|called|titled))?",
        r"project(?:\s+(?:named|called|titled))?",
    )

    async def run(
        self,
        payload: ProposalWorkflowStepActionToolInput,
        context: ToolContext
    ) -> ProposalWorkflowStepActionToolOutput:
        """Initiate workflow step action and return approval form."""
        try:
            logger.info(
                f"Initiating {payload.action} action for proposal '{payload.proposal_name}' "
                f"(workflow_run_id: {payload.workflow_run_id}, step_id: {payload.step_id})"
            )

            # Convert action to lowercase for consistency
            action_lower = payload.action.value if isinstance(payload.action, WorkflowStepAction) else str(payload.action).lower()

            # Build and return dynamic component
            return ProposalWorkflowStepActionToolOutput(
                proposal_name=payload.proposal_name,
                action=action_lower,
                message=f"Please provide details for {action_lower}ing the proposal '{payload.proposal_name}'",
                dynamic_components=[
                    build_dynamic_component(
                        component_type="form-approval-reason",
                        action=action_lower,
                        proposal_id=payload.proposal_id,
                        workflow_run_id=payload.workflow_run_id,
                        step_id=payload.step_id
                    )
                ]
            )

        except Exception as e:
            logger.error(f"Error initiating workflow step action: {str(e)}", exc_info=True)
            raise ToolExecutionError(
                "Error initiating workflow step action",
                code="WORKFLOW_STEP_ACTION_ERROR",
                details={"error": str(e)}
            )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Provide user-facing fallback text for workflow step actions."""
        if not isinstance(result, dict):
            return None

        proposal_name = result.get("proposal_name") or "this proposal"
        action = result.get("action") or "process"
        message = (result.get("message") or "").strip()
        dynamic_components = result.get("dynamic_components") or []

        lines: List[str] = []
        if message:
            lines.append(message)

        has_form_component = any(
            isinstance(component, dict)
            and component.get("component_type") == "form-approval-reason"
            for component in dynamic_components
        )

        if has_form_component:
            lines.append(
                "Provide your reason or comment in the approval form component, then submit it to continue the workflow."
            )
        else:
            lines.append(
                f"I couldn't open the {action} approval form for {proposal_name}. "
                "Verify the workflow run and step identifiers, then try again."
            )

        return "\n\n".join(lines)
