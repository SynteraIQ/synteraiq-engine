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

        # Build selection prompt with system instructions
        system_prompt = self._build_selection_prompt(tool_descriptions, context)

        # Combine system prompt and user message for LLM
        # The execute method will handle this correctly
        full_prompt = f"{system_prompt}\n\nUser Request: {message}"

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

            # Build messages for function calling
            messages = [
                LLMMessage(role="system", content=system_prompt),
                LLMMessage(role="user", content=message)
            ]

            # Use direct LLM request with function calling
            # Force function call by using tools API (newer, more reliable)
            from ai_platform.llm_gateway.types import LLMRequest
            llm_request = LLMRequest(
                messages=messages,
                model="gpt-4o-mini",  # Use fast model for tool selection
                temperature=0.1,  # Low temperature for consistent tool selection
                functions=[function_schema],
                max_tokens=500,
                metadata={"force_function_call": True}  # Signal to force function call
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
                # No function call - this shouldn't happen if we forced it
                logger.warning(
                    "🔍 TOOL_SELECTOR: No function call in response (expected when forced)",
                    extra={
                        "content": response.content,
                        "finish_reason": getattr(response, "finish_reason", None),
                    }
                )
                # No function call - LLM chose not to select a tool
                result = {
                    "success": True,
                    "content": response.content,
                    "parsed": {
                        "tool_name": None,
                        "payload": {},
                        "confidence": 0.0,
                        "reasoning": "No tool selected - function call not returned"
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
            confidence = selection_data.get("confidence", 0.5)
            reasoning = selection_data.get("reasoning", "")

            # Skip if confidence too low
            if confidence < 0.5:
                logger.info(
                    f"Tool selection confidence too low: {confidence}",
                    extra={
                        "tool_name": tool_name,
                        "confidence": confidence,
                        "reasoning": reasoning,
                        "user_id": str(context.user_id),
                    }
                )
                return None

            # Validate tool exists
            tool = next((t for t in available_tools if t.name == tool_name), None)
            if not tool:
                logger.warning(
                    f"LLM selected unknown tool: {tool_name}",
                    extra={
                        "selected_tool": tool_name,
                        "available_tools": [t.name for t in available_tools],
                        "user_id": str(context.user_id),
                        "reasoning": reasoning,
                    }
                )
                return None

            # Validate payload against tool's input schema
            try:
                validated_payload = tool.input_model.model_validate(payload)
                # Use validated payload (handles defaults, type coercion, etc.)
                payload = validated_payload.model_dump(exclude_unset=True)
            except Exception as e:
                logger.warning(
                    f"Tool payload validation failed: {e}",
                    extra={
                        "tool_name": tool_name,
                        "payload": payload,
                        "error": str(e),
                        "user_id": str(context.user_id),
                        "input_schema": tool.input_model.model_json_schema(),
                    }
                )
                # Try to fix common issues
                # If validation fails, log but still try to proceed with original payload
                # The tool's run() method will handle validation errors
                pass

            logger.info(
                f"✅ LLM selected tool: {tool_name}",
                extra={
                    "tool_name": tool_name,
                    "confidence": confidence,
                    "reasoning": reasoning,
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

    def _build_selection_prompt(
        self,
        tool_descriptions: List[Dict[str, Any]],
        context: ToolContext
    ) -> str:
        """Build system prompt for tool selection."""

        # Format tools for prompt
        tools_section = []
        for tool_info in tool_descriptions:
            tools_section.append(
                f"- **{tool_info['name']}**: {tool_info['description']}\n"
                f"  Input schema: {json.dumps(tool_info['input_schema'], indent=2)}"
            )

        tools_text = "\n\n".join(tools_section)

        # Add context hints
        context_hints = []
        if context.workspace_id:
            context_hints.append(f"- Workspace ID: {context.workspace_id}")
        if context.row_context:
            current_module = context.row_context.get("current_module")
            if current_module:
                context_hints.append(f"- Current module: {current_module}")
            agent_type = context.row_context.get("agent_type")
            if agent_type:
                context_hints.append(f"- Agent type: {agent_type}")

        context_text = "\n".join(context_hints) if context_hints else "None"

        prompt = f"""You are a tool selection assistant. Your task is to select the most appropriate tool to handle the user's request.

Available Tools:
{tools_text}

Context:
{context_text}

Instructions:
1. Analyze the user's message semantically (don't rely on exact keyword matches)
2. Select the tool that best matches the intent, even if the wording is different
3. Extract parameters from the message according to the tool's input schema
4. Set confidence score based on how well the tool matches the request (0.0 to 1.0)
5. Provide a brief reasoning for your selection

If no tool matches the request well (confidence < 0.5), return null for tool_name.

CRITICAL: You MUST return ONLY valid JSON. No markdown, no code blocks, no explanatory text. Just the raw JSON object.

Response Format (JSON):
{{
    "tool_name": "name_of_tool" or null,
    "payload": {{"param1": "value1", ...}},
    "confidence": 0.0-1.0,
    "reasoning": "Brief explanation"
}}

Remember: Return ONLY the JSON object, nothing else. Ensure all strings are properly quoted, all commas are present, and all braces are closed.

Examples:
- User: "show me active users" → {{"tool_name": "list_users", "payload": {{"status": "active"}}, "confidence": 0.9}}
- User: "who are the employees in Engineering?" → {{"tool_name": "list_users", "payload": {{"department_name": "Engineering"}}, "confidence": 0.85}}
- User: "what proposals are pending?" → {{"tool_name": "list_proposals", "payload": {{"status": "pending_approval"}}, "confidence": 0.9}}
- User: "hello" → {{"tool_name": null, "payload": {{}}, "confidence": 0.0, "reasoning": "Greeting, no tool needed"}}
"""
        return prompt

