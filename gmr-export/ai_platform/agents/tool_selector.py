"""
LLM-Based Tool Selector

Uses LLM Gateway (provider-agnostic) to intelligently select tools and extract parameters.
This replaces rigid keyword matching with semantic understanding.
"""

from __future__ import annotations

import json
import logging
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID

from ai_platform.llm_gateway.client import LLMClient
from ai_platform.llm_gateway.client import LLMExecutorRequest
from ai_platform.llm_gateway.types import LLMMessage, Role
from ai_platform.llm_gateway.parser import OutputFormat
from ai_platform.agents.tools.base import BaseTool, ToolContext
from ai_platform.agents.tools.registry import ToolRegistry
from ai_platform.agents.tools.utils import parse_fiscal_year_references, get_current_fiscal_year

logger = logging.getLogger(__name__)


# Tool selection response schema
TOOL_SELECTION_SCHEMA = {
    "type": "object",
    "properties": {
        "tool_name": {
            "type": "string",
            "description": "Name of the tool to execute"
        },
        "payload": {
            "type": "object",
            "description": "Tool input parameters extracted from the message",
            "additionalProperties": True
        },
        "confidence": {
            "type": "number",
            "description": "Confidence score (0.0 to 1.0) for this tool selection",
            "minimum": 0.0,
            "maximum": 1.0
        },
        "reasoning": {
            "type": "string",
            "description": "Brief explanation of why this tool was selected"
        }
    },
    "required": ["tool_name", "payload", "confidence"],
    "additionalProperties": False
}


class ToolSelector:
    """
    LLM-based tool selector that uses semantic understanding to choose tools.

    This replaces rigid keyword matching with provider-agnostic LLM-based selection
    through the LLM Gateway. Works with any provider (OpenAI, Claude, Bedrock, etc.).
    """

    def __init__(
        self,
        tool_registry: ToolRegistry,
        llm_client: Optional[LLMClient] = None,
    ):
        """
        Initialize tool selector.

        Args:
            tool_registry: Registry containing available tools
            llm_client: Optional LLM client (creates default if not provided)
        """
        self._registry = tool_registry
        self._llm_client = llm_client

    def _get_llm_client(self) -> LLMClient:
        """Get or create LLM client."""
        if self._llm_client is None:
            from ai_platform.llm_gateway import create_llm_client
            self._llm_client = create_llm_client(
                enable_routing=True,
                enable_cache=True,
                openai_config={"default_model": "gpt-4o-mini"}
            )
        return self._llm_client

    async def select_tool(
        self,
        message: str,
        context: ToolContext,
        conversation_id: Optional[str] = None,
    ) -> Optional[Tuple[BaseTool, Dict[str, Any], float]]:
        """
        Select the best tool to handle the user's message using LLM.

        Args:
            message: User's natural language message
            context: Tool execution context
            conversation_id: Optional conversation ID for memory context

        Returns:
            Tuple of (tool, payload, confidence) if a tool is selected, None otherwise
        """
        # Get accessible tools for this context
        available_tools = await self._registry.list_accessible_tool_instances(context)

        # Quick optimization: Try pattern matching for obvious queries (skip LLM)
        pattern_match = self._try_pattern_match(message, available_tools)
        if pattern_match:
            logger.info("🚀 Fast path: Pattern-matched tool selection (skipped LLM)")
            return pattern_match

        if not available_tools:
            logger.warning("No accessible tools found for context", extra={
                "user_id": str(context.user_id),
                "account_id": str(context.account_id),
                "workspace_id": str(context.workspace_id) if context.workspace_id else None,
            })
            return None

        # Build tool descriptions for LLM
        tool_descriptions = []
        for tool in available_tools:
            tool_info = {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_model.model_json_schema(),
            }
            tool_descriptions.append(tool_info)

        # Pre-process: Extract fiscal years from the message
        extracted_fiscal_years = parse_fiscal_year_references(message)
        fiscal_year_hint = ""
        if extracted_fiscal_years:
            if len(extracted_fiscal_years) == 1:
                fiscal_year_hint = f"\n\n**Pre-extracted fiscal year: {extracted_fiscal_years[0]}** (use this value for fiscal_year parameter)"
            else:
                fiscal_year_hint = f"\n\n**Pre-extracted fiscal years: {extracted_fiscal_years}** (use these values for fiscal_years parameter when comparing)"

        # Build selection prompt with system instructions
        system_prompt = self._build_selection_prompt(tool_descriptions, context)

        # Combine system prompt and user message for LLM
        # The execute method will handle this correctly
        full_prompt = f"{system_prompt}{fiscal_year_hint}\n\nUser Request: {message}"

        # Use LLM Gateway to select tool
        llm_client = self._get_llm_client()

        logger.info(
            "🔍 TOOL_SELECTOR: Starting tool selection",
            extra={
                "user_message": message[:200],
                "available_tools_count": len(available_tools),
                "available_tools": [t.name for t in available_tools],
                "user_id": str(context.user_id),
            }
        )

        try:
            # Use function calling instead of JSON mode for more reliable structured output
            # Convert tool selection to a function call
            function_schema = {
                "name": "select_tool",
                "description": "Select the most appropriate tool to handle the user's request",
                "parameters": TOOL_SELECTION_SCHEMA
            }

            # Fetch recent conversation history for context
            history_messages = []
            context_cache_available = True
            if conversation_id:
                try:
                    from core_platform.services.redis import LLMContextService
                    context_service = LLMContextService()
                    await context_service.initialize()
                    conv_context = await context_service.get_conversation_context(conversation_id)

                    if conv_context and conv_context.get("messages"):
                        # Get last 12 messages (6 pairs) for better context retention
                        # Increased from 4 to support follow-up queries across longer conversations
                        recent_msgs = conv_context["messages"][-12:]
                        for msg in recent_msgs:
                            role = "user" if msg.get("role") == "human" else "assistant"
                            content = msg.get("content", "").strip()
                            if content:
                                history_messages.append(LLMMessage(role=role, content=content))

                    await context_service.close()
                    if history_messages:
                        logger.info(f"📚 Added {len(history_messages)} history messages for context")
                except Exception as e:
                    context_cache_available = False
                    logger.warning(
                        f"⚠️ Context cache unavailable - tool selection will proceed with limited context",
                        extra={"error": str(e), "conversation_id": conversation_id}
                    )

            # Build messages for function calling with history
            messages = [
                LLMMessage(role="system", content=system_prompt),
                *history_messages,  # Add conversation history
                LLMMessage(role="user", content=message)
            ]

            # Determine tool choice strategy based on message intent
            tool_choice_strategy = self._determine_tool_choice(message)

            # Use direct LLM request with adaptive tool choice
            from ai_platform.llm_gateway.types import LLMRequest
            llm_request = LLMRequest(
                messages=messages,
                model="gpt-4o-mini",  # Use fast model for tool selection
                temperature=0.1,  # Low temperature for consistent tool selection
                functions=[function_schema],
                max_tokens=500,
                tool_choice=tool_choice_strategy,  # Adaptive: auto/required based on message
                response_mode="structured" if tool_choice_strategy == "required" else "auto",
                metadata={"allow_no_tool": tool_choice_strategy != "required"}
            )

            # Execute via router directly to get function call response
            router = llm_client.router
            from ai_platform.llm_gateway.router import RoutingCriteria, TaskType as RouterTaskType
            criteria = RoutingCriteria(
                task_type=RouterTaskType.CLASSIFICATION,
                context_length=len(full_prompt),
                required_accuracy=0.8,
                max_latency_ms=2000,
                max_cost_usd=0.01,
                structured_output=False,  # Using function calling, not JSON mode
                streaming_required=False,
                compliance_hint="any"
            )

            response = await router.chat(criteria, llm_request)

            # Check for function call in response
            logger.info(
                "🔍 TOOL_SELECTOR: Checking function call response",
                extra={
                    "has_function_call": response.function_call is not None,
                    "function_call_name": response.function_call.name if response.function_call else None,
                    "content_preview": response.content[:200] if response.content else None,
                }
            )

            if response.function_call:
                # Function call arguments contain the tool selection
                function_args = response.function_call.arguments
                logger.info(
                    "🔍 TOOL_SELECTOR: Function call received",
                    extra={
                        "function_name": response.function_call.name,
                        "function_args_keys": list(function_args.keys()) if isinstance(function_args, dict) else [],
                        "function_args": function_args,
                    }
                )
                result = {
                    "success": True,
                    "content": response.content,
                    "parsed": {
                        "tool_name": function_args.get("tool_name"),
                        "payload": function_args.get("payload", {}),
                        "confidence": function_args.get("confidence", 0.9),
                        "reasoning": function_args.get("reasoning", "Selected via function calling")
                    },
                    "model": response.model,
                    "provider": response.provider,
                    "tokens": response.usage,
                }
            else:
                # NEW: No function call - LLM chose not to use a tool (this is now expected behavior)
                logger.info(
                    "💬 TOOL_SELECTOR: LLM chose not to use a tool - responding naturally",
                    extra={
                        "content_preview": response.content[:200] if response.content else None,
                        "finish_reason": getattr(response, "finish_reason", None),
                    }
                )
                # No function call - LLM chose to respond conversationally
                result = {
                    "success": True,
                    "content": response.content,
                    "parsed": {
                        "tool_name": None,  # No tool selected
                        "payload": {},
                        "confidence": 0.0,
                        "reasoning": response.content or "LLM chose to respond naturally without tools"
                    },
                    "model": response.model,
                    "provider": response.provider,
                    "tokens": response.usage,
                }

            logger.info(
                "🔍 TOOL_SELECTOR: Received LLM response",
                extra={
                    "result_keys": list(result.keys()) if isinstance(result, dict) else [],
                    "has_parsed": "parsed" in result if isinstance(result, dict) else False,
                    "has_content": "content" in result if isinstance(result, dict) else False,
                    "parsed_value": result.get("parsed") if isinstance(result, dict) else None,
                    "content_preview": result.get("content", "")[:200] if isinstance(result, dict) else None,
                }
            )

            # Extract selection data from result
            selection_data = result.get("parsed")
            if not selection_data:
                logger.error("No parsed result in LLM response", extra={
                    "result_keys": list(result.keys()),
                    "has_function_call": "function_call" in result,
                    "user_id": str(context.user_id),
                })
                return None

            # Handle null tool_name (no tool selected)
            tool_name = selection_data.get("tool_name")
            if tool_name is None:
                logger.warning(
                    "LLM determined no tool is needed",
                    extra={
                        "user_message": message[:200],
                        "reasoning": selection_data.get("reasoning", ""),
                        "user_id": str(context.user_id),
                        "available_tools": [t.name for t in available_tools],
                        "selection_data": selection_data,
                    }
                )
                return None

            payload = selection_data.get("payload", {})
            confidence = selection_data.get("confidence", 0.9)

            # Post-process: Remove context parameters that should come from context, not LLM
            payload = self._strip_context_params(payload)

            # Post-process: Ensure fiscal years are correctly populated
            payload = self._enrich_fiscal_years(payload, extracted_fiscal_years, tool_name)

            # Find tool by name
            tool = next((t for t in available_tools if t.name == tool_name), None)
            if not tool:
                logger.warning(
                    f"LLM selected unknown tool: {tool_name}",
                    extra={
                        "selected_tool": tool_name,
                        "available_tools": [t.name for t in available_tools],
                        "user_id": str(context.user_id),
                    }
                )
                return None

            logger.info(
                f"✅ LLM selected tool: {tool_name}",
                extra={
                    "tool_name": tool_name,
                    "confidence": confidence,
                    "user_id": str(context.user_id),
                    "message_preview": message[:100],
                }
            )

            return (tool, payload, confidence)

        except Exception as e:
            logger.error(
                f"Error during LLM-based tool selection: {e}",
                exc_info=True,
                extra={
                    "user_id": str(context.user_id),
                    "user_message": message[:100],
                }
            )
            return None

    def _try_pattern_match(
        self,
        message: str,
        available_tools: List[BaseTool]
    ) -> Optional[Tuple[BaseTool, Dict[str, Any], float]]:
        """
        Try to match message to tool using simple patterns (fast path, skips LLM).

        Returns:
            (tool, payload, confidence) if matched, None otherwise
        """
        message_lower = message.lower().strip()

        # Common patterns that can skip LLM
        # NOTE: Only use patterns for simple, exact queries
        # Semantic queries like "highest budgeted project" should go to LLM
        # because they require understanding sorting/filtering logic
        patterns = [
            # MOST SPECIFIC FIRST - "my" patterns must come before general patterns

            # My approvals (explicit user filter)
            (r"\bmy\s+approvals?", "list_approvals", {"my_approvals": True}),

            # Pending proposals (specific status)
            (r"(?:show|list)\s+pending\s+proposals?", "list_proposals", {"status": "pending_approval"}),

            # AOP projects (specific entity type)
            (r"(?:show|list|get|display)\s+(?:aop\s+)?projects?", "list_aop_projects", {}),
            (r"(?:show|list)\s+(?:all\s+)?projects?", "list_aop_projects", {}),

            # Approvals with verbs (general - show ALL by default)
            (r"(?:show|list|get)\s+approvals?", "list_approvals", {}),
            (r"(?:pending|pendin)\s+approvals?", "list_approvals", {}),
            (r"approvals?\s+(?:pending|pendin)", "list_approvals", {}),

            # Proposals with verbs (general)
            (r"(?:show|list|get)\s+proposals?", "list_proposals", {}),

            # Budget summary (specific)
            (r"(?:show|get)\s+budget\s+summary", "get_budget_summary", {}),
            (r"budget\s+overview", "get_budget_summary", {}),

            # LEAST SPECIFIC LAST - standalone keywords
            (r"^approvals?$", "list_approvals", {}),
            (r"^proposals?$", "list_proposals", {}),
            (r"^projects?$", "list_aop_projects", {}),
            (r"^(?:pending|pendin)$", "list_approvals", {}),
            (r"^budget$", "get_budget_summary", {}),
        ]

        import re
        for pattern, tool_name, base_payload in patterns:
            if re.search(pattern, message_lower):
                # Find the tool
                tool = next((t for t in available_tools if t.name == tool_name), None)
                if tool:
                    logger.info(f"Pattern matched: '{pattern}' → {tool_name}")
                    return (tool, base_payload, 0.9)  # High confidence for pattern match

        return None

    def _determine_tool_choice(self, message: str) -> str:
        """
        Determine tool choice strategy based on message intent.

        Returns:
            "required" for data queries (show, list, get, find)
            "auto" for other queries (LLM decides)
        """
        message_lower = message.lower().strip()

        # Data query keywords that require tools
        data_keywords = [
            "show", "list", "get", "find", "search", "display",
            "fetch", "retrieve", "give me", "show me",
            "what are", "which", "how many", "count",
            "budget", "project", "proposal", "approval",
            "department", "fiscal year", "fy"
        ]

        # Check if message contains data query keywords
        if any(keyword in message_lower for keyword in data_keywords):
            return "required"  # Data query - must use tool

        # Default to auto - let LLM decide
        return "auto"

    def _build_selection_prompt(
        self,
        tool_descriptions: List[Dict[str, Any]],
        context: ToolContext
    ) -> str:
        """Build domain-aware system prompt for tool selection."""

        # Get current and previous fiscal years for prompt
        current_fy = get_current_fiscal_year()
        last_fy = current_fy - 1

        # Format tools for prompt with richer descriptions
        tools_section = []
        for tool_info in tool_descriptions:
            schema = tool_info['input_schema']
            required_params = schema.get('required', [])
            properties = schema.get('properties', {})

            # Build param list including optional params
            params = []
            for prop_name, prop_info in properties.items():
                prop_desc = prop_info.get('description', prop_name)
                is_required = prop_name in required_params
                marker = "*" if is_required else ""
                params.append(f"{prop_name}{marker}: {prop_desc}")

            param_text = "; ".join(params) if params else "no params"

            tools_section.append(
                f"- **{tool_info['name']}**: {tool_info['description']}\n  Params: {param_text}"
            )

        tools_text = "\n".join(tools_section)

        # Build context string
        context_info = []
        if context.workspace_id:
            context_info.append(f"workspace_id: {context.workspace_id}")
        context_str = ", ".join(context_info) if context_info else "account-level (no workspace)"

        prompt = f"""You are a CapEx (Capital Expenditure) domain expert selecting tools for user requests.

## Domain Knowledge
- **Proposals**: CapEx spending requests that go through approval workflows
- **AOP Projects**: Annual Operating Plan projects with allocated budgets
- **Budget**: Financial allocations to departments/projects for capital spending
- **Approvals**: Workflow steps where designated approvers review proposals
- **Fiscal Year**: Indian fiscal year runs April to March (e.g., FY2026 = April 2025 to March 2026)
- **Current Fiscal Year**: FY{current_fy} (this is the default if user doesn't specify)
- **Previous Fiscal Year**: FY{last_fy}

## Current Context
{context_str}

## Available Tools
{tools_text}

## Conversation Context (IMPORTANT!)
If conversation history is provided above, USE IT to understand context:
- Follow-up queries like "show 10 at a time", "show more", "next page" → Use the SAME tool type that was used in the previous response
- Look at what entity/resource the previous response was about, and continue with that same entity
- Pagination/filtering requests → Keep same tool, adjust limit/offset/filters accordingly
- The conversation history shows both user queries and assistant responses - use the assistant's previous tool usage to inform your current selection

## Selection Guidelines
1. **Match Intent**: Select the tool that best matches what the user wants to accomplish
2. **Extract Parameters**: Pull values from the message (names, dates, amounts, statuses)
3. **Map Status Terms**:
   - "pending" → "pending_approval"
   - "my approvals" → set my_approvals=true (ONLY when "my" is explicitly mentioned)
   - "approvals" or "pending approvals" → DO NOT set my_approvals (show ALL by default)
   - "my proposals" → set created_by_me=true
4. **Handle Ambiguity**: If multiple tools could work, prefer the more specific one
5. **Fiscal Year Parsing** (IMPORTANT - extract as 4-digit years):
   - "FY26" or "FY'26" → 2026
   - "FY2026" → 2026
   - "FY25-26" or "FY25-FY26" or "FY2025-FY2026" → fiscal_years: [2025, 2026]
   - "fiscal 2025" or "fiscal year 25" → 2025
   - "this year" or "current FY" → {current_fy} (current fiscal year)
   - "last year" or "previous FY" → {last_fy} (previous fiscal year)
   - "compare 2024 vs 2025" or "2024-2025" → fiscal_years: [2024, 2025]
   - **If NO fiscal year mentioned** → DO NOT include fiscal_year param (system defaults to FY{current_fy})

## Important Distinctions
**Proposals vs Approvals**:
- Proposals = CapEx spending requests (created by users)
- Approvals = workflow tasks assigned to approvers (actionable items in approval queue)

**Budget Queries**:
- Overall/summary queries → Use tools that show ALL entities
- Specific entity queries → Use tools that filter by specific names (department, project, etc.)

## Response
Return JSON with:
- tool_name: selected tool name or null if no tool matches
- payload: extracted parameters as key-value pairs (ONLY include explicitly mentioned values)
- confidence: 0.0-1.0 based on match quality
- reasoning: brief explanation (optional)

## IMPORTANT: Context Parameters (DO NOT include in payload)
These parameters are automatically provided from the user's session context:
- workspace_id - NEVER include, auto-populated from context
- account_id - NEVER include, auto-populated from context
- user_id - NEVER include, auto-populated from context

## IMPORTANT: Fiscal Year Defaults
- If the user does NOT mention a specific fiscal year, DO NOT include fiscal_year in the payload
- The system will automatically default to the CURRENT fiscal year (FY{current_fy})
- Only include fiscal_year when the user explicitly mentions: "FY25", "FY2025", "fiscal year 2025", "this year", "last year", etc.
- Examples:
  - "show budget summary" → payload: {{}} (no fiscal_year - defaults to current FY{current_fy})
  - "show budget for FY2025" → payload: {{"fiscal_year": 2025}}
  - "show last year budget" → payload: {{"fiscal_year": {last_fy}}}

Only include parameters that have actual values extracted from the user's message.
If unsure about a parameter value, OMIT IT rather than guessing.

Example: {{"tool_name": "get_budget_summary", "payload": {{}}, "confidence": 0.95}}"""

        return prompt

    def _strip_context_params(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Remove context parameters that should NOT be provided by LLM.

        These parameters are auto-populated from the user's session context.
        If the LLM incorrectly includes them with invalid values (like
        workspace_id='workspace'), this strips them out.
        """
        # Parameters that come from context, not LLM extraction
        context_params = {"workspace_id", "account_id", "user_id"}

        stripped = {}
        for key, value in payload.items():
            if key in context_params:
                # Only strip if value looks invalid (not a UUID)
                # Valid UUIDs should be 36 chars with hyphens
                if isinstance(value, str) and len(value) != 36:
                    logger.debug(
                        f"Stripping invalid context param: {key}={value}",
                        extra={"key": key, "value": value}
                    )
                    continue
            stripped[key] = value

        return stripped

    def _enrich_fiscal_years(
        self,
        payload: Dict[str, Any],
        extracted_years: list[int],
        tool_name: str
    ) -> Dict[str, Any]:
        """
        Ensure fiscal year parameters are correctly populated in payload.

        This is a post-processing safety net - if the LLM didn't extract
        fiscal years correctly but we detected them, add them to payload.

        Uses dynamic detection instead of hardcoded tool lists.
        """
        if not extracted_years:
            return payload

        # Check payload structure to determine parameter type (instead of hardcoding tool names)
        # If payload has fiscal_years key (plural), use all extracted years
        if "fiscal_years" in payload and not payload.get("fiscal_years"):
            payload["fiscal_years"] = extracted_years
            logger.debug(
                f"Enriched payload with fiscal_years: {extracted_years}",
                extra={"tool_name": tool_name}
            )
        # If payload has fiscal_year key (singular), use first extracted year
        elif "fiscal_year" in payload and not payload.get("fiscal_year") and extracted_years:
            payload["fiscal_year"] = extracted_years[0]
            logger.debug(
                f"Enriched payload with fiscal_year: {extracted_years[0]}",
                extra={"tool_name": tool_name}
            )

        return payload

