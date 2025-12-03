"""
Chat Service

Production-ready service for handling chat interactions with AI assistants.
Provides context-aware responses for business workflows and data queries.
"""

import json
import logging
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple, Type
from datetime import datetime, timezone
from uuid import UUID, uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger
from ai_platform.agents.tools import ToolContext, ToolExecutionError, ToolRegistry
from ai_platform.agents.playbook_agent import PlaybookAgentRegistry
from ai_platform.agents.playbooks import CapExPlaybookAgent
from ai_platform.agents.unified_agent import UnifiedAgent
from ai_platform.llm_gateway import create_llm_client
from ai_platform.llm_gateway.client import LLMClient, LLMExecutorRequest

logger = get_logger(__name__)

_chat_llm_client_cache: Optional[LLMClient] = None


class ContextBudgetManager:
    """
    Manages token budget for LLM context with adaptive allocation.

    Philosophy: NEVER truncate critical context. Instead:
    1. Prioritize by relevance
    2. Compress less important context
    3. Gracefully degrade if needed
    4. Always ensure LLM can answer the question
    """

    # Base token budgets (total: ~8000 tokens for most models)
    # Conservative limits to leave room for response generation
    MAX_CONTEXT_TOKENS = 6000  # Reserve 2000 tokens for response

    # Flexible allocation by priority
    PRIORITY_BUDGETS = {
        "critical": {
            # These MUST be included fully
            "system_prompt": 600,
            "current_context": 300,
            "user_message": 400,
        },
        "high": {
            # Include these, compress if needed
            "entity_context": 800,
            "recent_history": 1000,  # Last 3-5 turns
        },
        "medium": {
            # Include if budget allows, compress aggressively
            "middle_history": 1500,  # Turns 6-15
            "tool_descriptions": 800,
        },
        "low": {
            # Summarize or skip if budget tight
            "old_history": 600,  # Turns 16+
        }
    }

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """
        Estimate token count for text.
        Rule of thumb: 1 token ≈ 4 characters for English text
        """
        if not text:
            return 0
        return max(1, len(text) // 4)

    @staticmethod
    def compress_text(text: str, target_tokens: int, preserve_start: bool = True) -> str:
        """
        Compress text to fit target token budget.

        Args:
            text: Text to compress
            target_tokens: Target token count
            preserve_start: If True, keep beginning; if False, keep end

        Returns:
            Compressed text that fits within budget
        """
        current_tokens = ContextBudgetManager.estimate_tokens(text)

        if current_tokens <= target_tokens:
            return text

        # Calculate character limit (conservative: use 90% of budget)
        char_limit = int(target_tokens * 4 * 0.9)

        if preserve_start:
            # Keep the beginning (system prompts, entity context)
            return text[:char_limit] + "\n...[content compressed for brevity]"
        else:
            # Keep the ending (conversation history - recent is more important)
            return "[earlier content compressed]...\n" + text[-char_limit:]

    @staticmethod
    def allocate_budget(
        context_pieces: Dict[str, str],
        priorities: Dict[str, str]
    ) -> Dict[str, Tuple[str, int]]:
        """
        Allocate token budget across context pieces by priority.

        Args:
            context_pieces: Dict of {piece_name: content}
            priorities: Dict of {piece_name: priority_level}

        Returns:
            Dict of {piece_name: (content, allocated_tokens)}
        """
        result = {}
        total_allocated = 0

        # Phase 1: Allocate critical context (must fit)
        for name, content in context_pieces.items():
            priority = priorities.get(name, "low")

            if priority == "critical":
                tokens = ContextBudgetManager.estimate_tokens(content)
                budget = ContextBudgetManager.PRIORITY_BUDGETS["critical"].get(name, tokens)

                if tokens > budget:
                    # Even critical context must fit budget
                    content = ContextBudgetManager.compress_text(content, budget, preserve_start=True)
                    tokens = budget

                result[name] = (content, tokens)
                total_allocated += tokens

        # Phase 2: Allocate high-priority context (compress if needed)
        remaining_budget = ContextBudgetManager.MAX_CONTEXT_TOKENS - total_allocated

        for name, content in context_pieces.items():
            priority = priorities.get(name, "low")

            if priority == "high":
                tokens = ContextBudgetManager.estimate_tokens(content)
                budget = ContextBudgetManager.PRIORITY_BUDGETS["high"].get(name, tokens)

                # Check if we have budget
                if total_allocated + budget <= ContextBudgetManager.MAX_CONTEXT_TOKENS:
                    # Full budget available
                    if tokens > budget:
                        content = ContextBudgetManager.compress_text(content, budget, preserve_start=False)
                        tokens = budget
                else:
                    # Limited budget - use what's left
                    available = max(200, remaining_budget // 2)  # At least 200 tokens
                    content = ContextBudgetManager.compress_text(content, available, preserve_start=False)
                    tokens = available

                result[name] = (content, tokens)
                total_allocated += tokens
                remaining_budget = ContextBudgetManager.MAX_CONTEXT_TOKENS - total_allocated

        # Phase 3: Allocate medium-priority context (if budget allows)
        for name, content in context_pieces.items():
            priority = priorities.get(name, "low")

            if priority == "medium" and remaining_budget > 500:
                tokens = ContextBudgetManager.estimate_tokens(content)
                budget = min(
                    ContextBudgetManager.PRIORITY_BUDGETS["medium"].get(name, tokens),
                    remaining_budget - 300  # Keep reserve
                )

                if budget > 100:  # Only include if meaningful
                    content = ContextBudgetManager.compress_text(content, budget, preserve_start=True)
                    result[name] = (content, budget)
                    total_allocated += budget
                    remaining_budget = ContextBudgetManager.MAX_CONTEXT_TOKENS - total_allocated

        # Phase 4: Low-priority context (summarize or skip)
        for name, content in context_pieces.items():
            priority = priorities.get(name, "low")

            if priority == "low" and remaining_budget > 300:
                budget = min(300, remaining_budget - 100)

                # For low priority, create a summary instead of compression
                if "history" in name:
                    summary = f"[Earlier conversation covered general CapEx topics - {ContextBudgetManager.estimate_tokens(content)} tokens omitted for brevity]"
                    result[name] = (summary, ContextBudgetManager.estimate_tokens(summary))
                else:
                    content = ContextBudgetManager.compress_text(content, budget, preserve_start=True)
                    result[name] = (content, budget)

                total_allocated += result[name][1]
                remaining_budget = ContextBudgetManager.MAX_CONTEXT_TOKENS - total_allocated

        return result


class ChatServiceError(Exception):
    """Exception raised by ChatService for errors during chat processing."""

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.code = code or "CHAT_SERVICE_ERROR"
        self.details = details or {}


def _get_default_chat_llm_client() -> LLMClient:
    global _chat_llm_client_cache
    if _chat_llm_client_cache is None:
        _chat_llm_client_cache = create_llm_client(
            enable_routing=True,
            enable_cache=True,
            openai_config={"default_model": "gpt-4o-mini"}
        )
    return _chat_llm_client_cache


class ChatMessage:
    """Represents a chat message"""
    def __init__(
        self,
        content: str,
        role: str = "user",
        timestamp: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.content = content
        self.role = role  # "user", "assistant", "system"
        self.timestamp = timestamp or datetime.now(timezone.utc)
        self.metadata = metadata or {}


class ChatResponse:
    """Represents a chat response"""
    def __init__(
        self,
        message: str,
        suggestions: Optional[List[str]] = None,
        actions: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        dynamic_components: Optional[List[Dict[str, Any]]] = None,
    ):
        self.message = message
        self.suggestions = suggestions or []
        self.actions = actions or []
        self.metadata = metadata or {}
        self.dynamic_components = dynamic_components or []


class ChatService(BaseService):
    """
    Production-ready chat service for business AI interactions.

    Features:
    - Context-aware responses
    - Business data integration
    - Workflow assistance
    - Multi-tenant support
    - Audit logging
    """

    def __init__(self, session: AsyncSession, current_user_id: Optional[UUID] = None, request_id: Optional[str] = None, llm_client: Optional[LLMClient] = None):
        super().__init__(session, current_user_id, request_id)
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")
        self._llm_client = llm_client
        self._playbook_agents: Optional[PlaybookAgentRegistry] = None
        self._tool_registry: Optional[ToolRegistry] = None
        self._unified_agent: Optional[UnifiedAgent] = None

        # Add ChatSessionService for database persistence
        from core_platform.services.chat.chat_session_service import ChatSessionService
        self.chat_session_service = ChatSessionService(
            session=session,
            current_user_id=current_user_id,
            request_id=request_id
        )

    def _get_llm_client(self) -> LLMClient:
        if self._llm_client is None:
            self._llm_client = _get_default_chat_llm_client()
        return self._llm_client

    def _get_tool_registry(self) -> ToolRegistry:
        if self._tool_registry is None:
            self._tool_registry = ToolRegistry(self.session)
        return self._tool_registry

    def _get_playbook_agents(self) -> PlaybookAgentRegistry:
        if self._playbook_agents is None:
            registry = PlaybookAgentRegistry(self._get_tool_registry())
            registry.register(CapExPlaybookAgent(self._get_tool_registry()))
            self._playbook_agents = registry
        return self._playbook_agents

    def _get_unified_agent(self) -> UnifiedAgent:
        """Get or create UnifiedAgent instance."""
        if self._unified_agent is None:
            self._unified_agent = UnifiedAgent(self._get_tool_registry())
        return self._unified_agent

    def _build_tool_context(
        self,
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        *,
        playbook_id: Optional[UUID] = None,
        locale: Optional[str] = None
    ) -> ToolContext:
        return ToolContext(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            request_id=self.request_id,
            locale=locale,
        )

    async def _get_accessible_tools(
        self,
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID],
        *,
        playbook_id: Optional[UUID] = None,
        locale: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        try:
            tool_context = self._build_tool_context(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id,
                locale=locale,
            )
            registry = self._get_tool_registry()
            return await registry.list_accessible_tools(tool_context)
        except Exception as exc:  # pragma: no cover - defensive logging
            self.logger.error("Failed to build tool catalog", exc_info=True, extra={"error": str(exc)})
            return []

    def _format_tool_instructions(self, tools: List[Dict[str, Any]]) -> str:
        if not tools:
            return ""

        instructions: List[str] = [
            "The following tools are available. Call a tool only when it is necessary to answer the user's request.",
            "Tool payloads must be valid JSON that matches the provided input schema.",
        ]

        for tool in tools:
            instructions.append(f"- {tool['name']}: {tool['description']}")
            instructions.append(
                "  Input Schema: " + json.dumps(tool["input_schema"], indent=2, sort_keys=True)
            )
            instructions.append(
                "  Output Schema: " + json.dumps(tool["output_schema"], indent=2, sort_keys=True)
            )

        return "\n".join(instructions)

    def _extract_entities(self, message: str) -> Dict[str, Any]:
        """
        Extract key entities from the message (fiscal years, amounts, departments, etc.).

        Returns:
            Dictionary with extracted entities:
            - fiscal_years: List of FY identifiers (e.g., ["FY2026", "FY2027"])
            - amounts: List of budget amounts mentioned
            - departments: List of department mentions
            - entity_types: Types of entities mentioned (project, proposal, budget, etc.)
        """
        import re

        entities = {
            "fiscal_years": [],
            "amounts": [],
            "departments": [],
            "entity_types": [],
            "date_ranges": []
        }

        message_lower = message.lower()

        # Extract fiscal years: FY2026, FY 2026, fiscal year 2026, 2026-27, etc.
        fy_patterns = [
            r'\bfy\s*(\d{4})\b',           # FY2026, FY 2026
            r'\bfiscal\s*year\s*(\d{4})\b', # fiscal year 2026
            r'\b(\d{4})-(\d{2,4})\b',      # 2026-27, 2026-2027
            r'\bfy(\d{2})\b'               # FY26
        ]

        for pattern in fy_patterns:
            matches = re.finditer(pattern, message_lower)
            for match in matches:
                if len(match.groups()) == 1:
                    year = match.group(1)
                    if len(year) == 2:
                        year = f"20{year}"
                    entities["fiscal_years"].append(f"FY{year}")
                elif len(match.groups()) == 2:
                    # Handle range: 2026-27
                    start_year = match.group(1)
                    end_year = match.group(2)
                    if len(end_year) == 2:
                        end_year = start_year[:2] + end_year
                    entities["fiscal_years"].extend([f"FY{start_year}", f"FY{end_year}"])

        # Extract amounts: $1M, 1 million, 1000000, 1.5M, etc.
        amount_patterns = [
            r'\$\s*(\d+(?:\.\d+)?)\s*([kmb]?)',           # $1M, $1.5M, $1000
            r'\b(\d+(?:\.\d+)?)\s*(million|lakh|crore)\b', # 1 million, 5 lakh
            r'\b(\d{1,3}(?:,\d{3})+(?:\.\d+)?)\b'         # 1,000,000
        ]

        for pattern in amount_patterns:
            matches = re.finditer(pattern, message_lower)
            for match in matches:
                entities["amounts"].append(match.group(0))

        # Extract entity types
        entity_type_keywords = {
            "project": ["project", "projects"],
            "proposal": ["proposal", "proposals", "capex request"],
            "budget": ["budget", "budgets", "allocation", "allocations"],
            "department": ["department", "dept", "division"],
            "approval": ["approval", "approvals", "workflow"],
            "aop": ["aop", "annual operating plan"]
        }

        for entity_type, keywords in entity_type_keywords.items():
            if any(keyword in message_lower for keyword in keywords):
                entities["entity_types"].append(entity_type)

        # Remove duplicates
        entities["fiscal_years"] = list(set(entities["fiscal_years"]))
        entities["amounts"] = list(set(entities["amounts"]))
        entities["entity_types"] = list(set(entities["entity_types"]))

        return entities

    def _is_approval_query(self, message_lower: str, entities: Dict[str, Any]) -> bool:
        """
        Detect if this is an approval-related query that needs tool execution.

        Approval queries contain:
        - Keywords: "approval", "approvals", "approve"
        - Context: "my", "pending", "awaiting", "assigned to me", "queue", "inbox"

        Examples:
        - "What are my pending approvals?" → True
        - "Show me approvals" → True
        - "Pending approvals for me" → True
        - "What is an approval?" → False (definition, not data query)
        """
        # Check for approval keywords
        approval_keywords = ["approval", "approvals", "approve"]
        has_approval = any(kw in message_lower for kw in approval_keywords)

        if not has_approval:
            return False

        # Check if it's a definition question (conversational)
        definition_patterns = [
            "what is an approval",
            "what are approvals",
            "explain approval",
            "define approval",
            "approval process",  # Process explanation
            "how does approval work",
            "approval workflow"  # Workflow explanation
        ]

        if any(pattern in message_lower for pattern in definition_patterns):
            # Exception: "how to approve" is a data query (needs to show approval UI)
            if "how to approve" in message_lower or "how do i approve" in message_lower:
                return True
            return False

        # Check for data query indicators
        data_query_indicators = [
            "my", "pending", "awaiting", "assigned", "queue", "inbox",
            "show", "list", "get", "find", "display", "fetch",
            "how many", "how much", "count"
        ]

        has_data_query = any(indicator in message_lower for indicator in data_query_indicators)

        # Also check if entity extraction found "approval" entity type
        if "approval" in entities.get("entity_types", []):
            return True

        return has_data_query

    def _is_proposal_query(self, message_lower: str, entities: Dict[str, Any]) -> bool:
        """
        Detect if this is a proposal-related data query.

        Examples:
        - "Show me proposals" → True
        - "Pending proposals" → True
        - "What is a proposal?" → False (definition)
        """
        proposal_keywords = ["proposal", "proposals", "capex request"]
        has_proposal = any(kw in message_lower for kw in proposal_keywords)

        if not has_proposal:
            return False

        # Check for definition patterns
        definition_patterns = [
            "what is a proposal",
            "what are proposals",
            "explain proposal",
            "define proposal"
        ]

        if any(pattern in message_lower for pattern in definition_patterns):
            return False

        # Check for data query indicators
        data_query_indicators = [
            "my", "pending", "show", "list", "get", "find", "display",
            "status", "approved", "rejected", "draft", "submitted",
            "how many", "count"
        ]

        has_data_query = any(indicator in message_lower for indicator in data_query_indicators)

        # Check entity detection
        if "proposal" in entities.get("entity_types", []):
            return True

        # Check for fiscal year mentions (strongly indicates data query)
        if entities.get("fiscal_years"):
            return True

        return has_data_query

    def _is_project_query(self, message_lower: str, entities: Dict[str, Any]) -> bool:
        """
        Detect if this is a project-related data query.

        Examples:
        - "Show me projects for FY2026" → True
        - "List active projects" → True
        - "What is a project?" → False (definition)
        """
        project_keywords = ["project", "projects"]
        has_project = any(kw in message_lower for kw in project_keywords)

        if not has_project:
            return False

        # Check for definition patterns
        definition_patterns = [
            "what is a project",
            "what are projects",
            "explain project",
            "define project"
        ]

        if any(pattern in message_lower for pattern in definition_patterns):
            return False

        # Check for data query indicators
        data_query_indicators = [
            "show", "list", "get", "find", "display",
            "active", "completed", "pending", "budget",
            "how many", "count", "for fy", "fiscal year"
        ]

        has_data_query = any(indicator in message_lower for indicator in data_query_indicators)

        # Check entity detection
        if "project" in entities.get("entity_types", []):
            return True

        # Check for fiscal year mentions
        if entities.get("fiscal_years"):
            return True

        return has_data_query

    async def _classify_intent_with_llm(
        self,
        message: str,
        entities: Dict[str, Any]
    ) -> str:
        """
        Use LLM to classify message intent when pattern matching is unclear.
        Uses a fast, cheap model (gpt-3.5-turbo) for quick classification.

        Returns:
            "conversational" or "tool_needed"
        """
        classification_prompt = f"""You are an intent classifier for a CapEx management system.

Classify the following user message as either "conversational" or "tool_needed":

- "conversational": User is asking for definitions, explanations, or general information that doesn't require database queries
- "tool_needed": User wants specific data, calculations, or information that requires database access

User message: "{message}"

Detected entities:
- Fiscal years: {entities.get('fiscal_years', [])}
- Entity types: {entities.get('entity_types', [])}
- Amounts: {entities.get('amounts', [])}

Respond with ONLY the classification label: "conversational" or "tool_needed"
"""

        try:
            from ai_platform.llm_gateway.types import LLMRequest

            llm_request = LLMRequest(
                prompt=classification_prompt,
                model="gpt-3.5-turbo",  # Fast and cheap
                temperature=0.0,  # Deterministic
                max_tokens=10,
                metadata={"intent_classification": True}
            )

            # Use the LLM gateway router
            from ai_platform.llm_gateway.router import LLMRouter
            router = LLMRouter()
            response = await router.route(llm_request)

            classification = response.content.strip().lower()

            if "tool_needed" in classification or "tool" in classification:
                return "tool_needed"
            elif "conversational" in classification:
                return "conversational"
            else:
                # Default to unclear if LLM gives unexpected response
                return "unclear"

        except Exception as e:
            self.logger.warning(f"LLM intent classification failed: {e}, defaulting to unclear")
            return "unclear"

    async def _detect_message_intent(
        self,
        message: str,
        session: Optional[Any] = None,
        use_llm_fallback: bool = True
    ) -> str:
        """
        Detect if message needs tools or can be handled conversationally.
        Uses hybrid approach: pattern matching + entity extraction + optional LLM classification.

        Args:
            message: User's message
            session: Optional chat session context
            use_llm_fallback: If True, use LLM to classify unclear intents (default: True)

        Returns:
            "conversational" - Simple question, no tools needed
            "tool_needed" - Likely needs data/computation from tools
            "unclear" - Not sure, use auto mode
        """
        message_lower = message.lower()

        # Extract entities first
        entities = self._extract_entities(message)

        # ═══════════════════════════════════════════════════════════════
        # HIGH-PRIORITY RULES: These override general patterns
        # ═══════════════════════════════════════════════════════════════
        # These rules ensure that specific entity queries (approvals, proposals, projects)
        # always reach the tool selector, even if they contain conversational language

        # Rule 1: Approval queries ALWAYS need tools (they query database)
        if self._is_approval_query(message_lower, entities):
            self.logger.info("Intent: tool_needed (approval query detected)")
            return "tool_needed"

        # Rule 2: Proposal queries with specific filters ALWAYS need tools
        if self._is_proposal_query(message_lower, entities):
            self.logger.info("Intent: tool_needed (proposal query detected)")
            return "tool_needed"

        # Rule 3: Project queries with specific filters ALWAYS need tools
        if self._is_project_query(message_lower, entities):
            self.logger.info("Intent: tool_needed (project query detected)")
            return "tool_needed"

        # ═══════════════════════════════════════════════════════════════
        # GENERAL PATTERN MATCHING: Fallback logic for non-specific queries
        # ═══════════════════════════════════════════════════════════════

        # Domain-specific CapEx patterns for common queries
        capex_conversational_patterns = {
            # Definitions and explanations
            "what is": ["what is", "what are", "what does"],
            "how does": ["how does", "how do", "how can"],
            "explain": ["explain", "describe", "tell me about"],
            "difference": ["difference between", "what's the difference"],
            "help": ["help me understand", "can you explain"],

            # Process questions
            "process": ["what is the process", "how to", "steps to", "procedure for"],
            "workflow": ["workflow for", "approval process", "how to approve"],
        }

        capex_tool_patterns = {
            # Data retrieval
            "show": ["show me", "display", "view", "see"],
            "get": ["get", "fetch", "retrieve", "pull up"],
            "find": ["find", "search", "look up", "locate"],
            "list": ["list", "show all", "give me all"],

            # Analysis and computation
            "calculate": ["calculate", "compute", "sum", "total"],
            "compare": ["compare", "comparison", "versus", "vs"],
            "analyze": ["analyze", "analysis", "breakdown"],

            # Specific data queries
            "how much": ["how much", "how many", "what is the total", "what's the amount"],
            "status": ["status of", "progress of", "state of"],
            "pending": ["pending", "awaiting", "waiting for"],
        }

        # Check for domain-specific conversational patterns
        is_conversational = False
        for category, patterns in capex_conversational_patterns.items():
            if any(pattern in message_lower for pattern in patterns):
                is_conversational = True
                break

        # Check for domain-specific tool patterns
        is_tool_needed = False
        for category, patterns in capex_tool_patterns.items():
            if any(pattern in message_lower for pattern in patterns):
                is_tool_needed = True
                break

        # Entity-based intent detection
        has_specific_entities = (
            len(entities["fiscal_years"]) > 0 or
            len(entities["amounts"]) > 0 or
            len(entities["entity_types"]) > 0
        )

        # Decision logic with priority
        # 1. If asking for specific data (entities + tool patterns) -> tool_needed
        if has_specific_entities and is_tool_needed:
            self.logger.info(
                f"Intent: tool_needed (entities detected: {entities['entity_types']}, FYs: {entities['fiscal_years']})"
            )
            return "tool_needed"

        # 2. If conversational patterns without specific entities -> conversational
        if is_conversational and not has_specific_entities:
            self.logger.info("Intent: conversational (definition/explanation query)")
            return "conversational"

        # 3. If tool patterns detected -> tool_needed
        if is_tool_needed:
            self.logger.info("Intent: tool_needed (data retrieval pattern detected)")
            return "tool_needed"

        # 4. If conversational patterns but also has entities -> use LLM to decide
        if is_conversational and has_specific_entities and use_llm_fallback:
            self.logger.info("Intent: unclear (conversational + entities) - using LLM classifier")
            llm_intent = await self._classify_intent_with_llm(message, entities)
            if llm_intent in ("conversational", "tool_needed"):
                self.logger.info(f"LLM classified as: {llm_intent}")
                return llm_intent
            return "unclear"

        # 5. No clear pattern -> use LLM classifier if enabled
        if use_llm_fallback:
            self.logger.info("Intent: unclear (no pattern match) - using LLM classifier")
            llm_intent = await self._classify_intent_with_llm(message, entities)
            if llm_intent in ("conversational", "tool_needed"):
                self.logger.info(f"LLM classified as: {llm_intent}")
                return llm_intent

        # Final fallback
        self.logger.info("Intent: unclear (no pattern match, LLM inconclusive)")
        return "unclear"

    def _build_conversational_system_prompt(self, session: Optional[Any] = None) -> str:
        """Build a natural conversational system prompt without rigid tool requirements."""

        prompts = [
            "You are a helpful AI assistant for a capital expenditure (CapEx) management system.",
            "You can answer questions about budgets, proposals, projects, and financial planning.",
            "",
            "Key Capabilities:",
            "- Answer general questions about CapEx concepts and processes",
            "- Explain budget allocations, approval workflows, and project tracking",
            "- Provide insights about fiscal years and financial planning",
            "- Help users understand the system features and capabilities",
            "",
            "Guidelines:",
            "- Respond naturally and conversationally",
            "- If you need to retrieve specific data, you can use available tools",
            "- If the user asks a general question, answer directly without using tools",
            "- Be helpful, clear, and concise",
            "- Use simple language and avoid jargon when possible",
        ]

        return "\n".join(prompts)

    async def _get_compressed_conversation_history(
        self,
        conversation_id: str,
        max_recent_turns: int = 5
    ) -> Tuple[str, str, str]:
        """
        Get conversation history split by recency for smart compression.

        Returns:
            Tuple of (recent_history, middle_history, old_history)
            - recent_history: Last N turns (full detail)
            - middle_history: Middle turns (can be compressed)
            - old_history: Old turns (can be summarized)
        """
        chat_history = await self._get_chat_history(conversation_id)

        if not chat_history:
            return ("", "", "")

        # Split by recency
        # Each "turn" = user message + assistant response (2 messages)
        recent_count = max_recent_turns * 2
        middle_count = 20  # 10 turns

        recent_messages = chat_history[-recent_count:] if len(chat_history) >= recent_count else chat_history
        middle_messages = chat_history[-middle_count:-recent_count] if len(chat_history) > recent_count else []
        old_messages = chat_history[:-middle_count] if len(chat_history) > middle_count else []

        # Format recent messages (full detail)
        recent_lines = []
        for entry in recent_messages:
            role = "User" if entry.get("role") == "human" else "Assistant"
            content = entry.get("content", "").strip()
            if content:
                recent_lines.append(f"{role}: {content}")
        recent_history = "\n".join(recent_lines) if recent_lines else ""

        # Format middle messages (moderate detail)
        middle_lines = []
        for entry in middle_messages:
            role = "User" if entry.get("role") == "human" else "Assistant"
            content = entry.get("content", "").strip()
            if content:
                # Truncate long messages in middle history
                if len(content) > 200:
                    content = content[:200] + "..."
                middle_lines.append(f"{role}: {content}")
        middle_history = "\n".join(middle_lines) if middle_lines else ""

        # Summarize old messages (minimal detail)
        if old_messages:
            # Simple topic extraction without LLM call
            topics = set()
            for entry in old_messages:
                content = entry.get("content", "").lower()
                if "approval" in content:
                    topics.add("approvals")
                if "proposal" in content:
                    topics.add("proposals")
                if "project" in content:
                    topics.add("projects")
                if "budget" in content:
                    topics.add("budgets")

            if topics:
                old_history = f"[Earlier conversation ({len(old_messages)} messages) covered: {', '.join(sorted(topics))}]"
            else:
                old_history = f"[Earlier conversation ({len(old_messages)} messages) about CapEx system]"
        else:
            old_history = ""

        return (recent_history, middle_history, old_history)

    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "ChatService"

    async def process_message(
        self,
        message: str,
        user_id: UUID,
        workspace_id: Optional[UUID],
        account_id: UUID,
        context: Optional[Dict[str, Any]] = None,
        session_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Process a chat message and return AI response.

        Args:
            message: User's message
            user_id: ID of the user sending the message
            workspace_id: Optional workspace context (None for account-level)
            account_id: Account for multi-tenant isolation
            context: Additional context (current page, entity data, etc.)
            session_id: Optional chat session ID for persistence

        Returns:
            Dictionary with AI-generated response content and metadata
        """
        self.logger.info(
            "Processing chat message",
            extra={
                "user_id": str(user_id),
                "workspace_id": str(workspace_id) if workspace_id else None,
                "account_id": str(account_id),
                "session_id": str(session_id) if session_id else None,
                "message_length": len(message)
            }
        )

        # Build context for AI
        ai_context = await self._build_context(
            user_id=user_id,
            workspace_id=workspace_id,
            account_id=account_id,
            additional_context=context
        )

        # Process message with AI
        response = await self._process_with_ai(
            message=message,
            context=ai_context
        )

        # Log interaction for audit (with session_id if provided)
        await self._log_interaction(
            session=self.session,
            user_id=user_id,
            workspace_id=workspace_id,
            message=message,
            response=response.message,
            session_id=session_id
        )

        # Return format expected by the router
        base_metadata = response.metadata if isinstance(response.metadata, dict) else {}
        response_metadata = dict(base_metadata)
        # Extract dynamic_components from response attribute, not metadata
        dynamic_components = response.dynamic_components or response_metadata.pop("dynamic_components", [])

        response_metadata.update({
            "suggestions": response.suggestions,
            "actions": response.actions
        })

        result = {
            "content": response.message,
            "metadata": response_metadata,
            "dynamic_components": dynamic_components,
        }

        return result

    async def process_message_stream(
        self,
        message: str,
        user_id: UUID,
        workspace_id: Optional[UUID],
        account_id: UUID,
        context: Optional[Dict[str, Any]] = None,
        session_id: Optional[UUID] = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Process a chat message and stream response chunks.

        This is the streaming version of process_message that yields chunks
        as they're generated instead of waiting for the complete response.

        Yields chunks with types:
        - content: Partial text content
        - tool_start: Tool execution starting
        - tool_result: Tool result with dynamic components
        - suggestions: Follow-up suggestions
        - done: Stream completion signal

        Args:
            message: User's message
            user_id: ID of the user sending the message
            workspace_id: Optional workspace context
            account_id: Account for multi-tenant isolation
            context: Additional context
            session_id: Optional chat session ID

        Yields:
            Dictionary chunks for SSE streaming
        """
        self.logger.info(
            "Processing streaming chat message",
            extra={
                "user_id": str(user_id),
                "workspace_id": str(workspace_id) if workspace_id else None,
                "session_id": str(session_id) if session_id else None,
            }
        )

        # Build context for AI
        ai_context = await self._build_context(
            user_id=user_id,
            workspace_id=workspace_id,
            account_id=account_id,
            additional_context=context
        )

        # Try tool execution first (fast path)
        agent = self._resolve_agent(ai_context)

        # Yield tool start notification
        tool_response = await self._auto_execute_tool_from_intent(message, ai_context, agent)

        if tool_response:
            # Tool handled the request - yield result
            yield {
                "type": "tool_result",
                "dynamic_components": tool_response.dynamic_components,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

            # Yield the text content
            if tool_response.message:
                yield {
                    "type": "content",
                    "chunk": tool_response.message,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }

            # Yield suggestions if available
            if tool_response.suggestions:
                yield {
                    "type": "suggestions",
                    "suggestions": tool_response.suggestions,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }

            # Log interaction
            await self._log_interaction(
                session=self.session,
                user_id=user_id,
                workspace_id=workspace_id,
                message=message,
                response=tool_response.message,
                session_id=session_id
            )

            # Yield done signal
            yield {
                "type": "done",
                "session_id": str(session_id) if session_id else None,
                "message_id": str(uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            return

        # Fall back to LLM streaming
        self.logger.info(
            "Streaming via LLM gateway",
            extra={"user_id": str(user_id), "workspace_id": str(workspace_id)}
        )

        # Build the prompt (same as _process_with_llm)
        conversation_id = f"chat_{user_id}_{workspace_id}"
        chat_history = await self._get_chat_history(conversation_id)

        history_lines: List[str] = []
        for entry in chat_history[-10:]:
            role = "User" if entry.get("role") == "human" else "Assistant"
            content = entry.get("content", "").strip()
            if content:
                history_lines.append(f"{role}: {content}")
        history_text = "\n".join(history_lines) if history_lines else "(No prior conversation.)"

        tool_section = self._format_tool_instructions(ai_context.get("tool_catalog", []))

        prompt_parts = [
            "You are SynteraIQ's virtual assistant. Provide concise, actionable answers grounded in "
            "enterprise workflow and CapEx knowledge. Cite system capabilities when relevant.",
        ]

        if hasattr(agent, "get_system_prompt"):
            system_prompt = agent.get_system_prompt()
            if system_prompt:
                prompt_parts.extend(system_prompt)

        if tool_section:
            prompt_parts.append(f"Available Tools:\n{tool_section}")

        prompt_parts.append(f"Conversation History:\n{history_text}")
        prompt_parts.append(f"User: {message}\nAssistant:")

        prompt = "\n\n".join(prompt_parts)

        # Create streaming LLM request
        from ai_platform.llm_gateway.types import LLMRequest, LLMMessage
        from ai_platform.llm_gateway.router import RoutingCriteria

        llm_client = self._get_llm_client()

        # Check if the client has router with streaming support
        if hasattr(llm_client, 'router') and llm_client.router:
            try:
                criteria = RoutingCriteria(
                    task_type="conversation",
                    max_latency_ms=30000,
                )

                llm_request = LLMRequest(
                    messages=[LLMMessage(role="user", content=prompt)],
                    max_tokens=900,
                    temperature=0.3,
                    stream=True
                )

                full_response = ""
                async for chunk in llm_client.router.stream(criteria, llm_request):
                    full_response += chunk
                    yield {
                        "type": "content",
                        "chunk": chunk,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }

                # Save the interaction
                await self._save_chat_interaction(conversation_id, message, full_response)

                # Log interaction
                await self._log_interaction(
                    session=self.session,
                    user_id=user_id,
                    workspace_id=workspace_id,
                    message=message,
                    response=full_response,
                    session_id=session_id
                )

            except Exception as exc:
                self.logger.error(f"Streaming LLM failed: {exc}", exc_info=True)
                # Fall back to non-streaming
                fallback_response = await self._process_rule_based(message, ai_context)
                yield {
                    "type": "content",
                    "chunk": fallback_response.message,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
        else:
            # No streaming support, use regular execution and yield as single chunk
            llm_request = LLMExecutorRequest(
                task_type="conversation",
                prompt=prompt,
                conversation_id=conversation_id,
                user_id=str(user_id),
                cache_enabled=False,
                context={"max_tokens": 900, "temperature": 0.3}
            )

            try:
                llm_result = await llm_client.execute(llm_request)
                output_message = (llm_result.get("content") or "").strip()

                if output_message:
                    yield {
                        "type": "content",
                        "chunk": output_message,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    await self._save_chat_interaction(conversation_id, message, output_message)
                else:
                    fallback = await self._process_rule_based(message, ai_context)
                    yield {
                        "type": "content",
                        "chunk": fallback.message,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
            except Exception as exc:
                self.logger.error(f"LLM execution failed: {exc}", exc_info=True)
                fallback = await self._process_rule_based(message, ai_context)
                yield {
                    "type": "content",
                    "chunk": fallback.message,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }

        # Yield done signal
        yield {
            "type": "done",
            "session_id": str(session_id) if session_id else None,
            "message_id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    async def get_suggestions(
        self,
        user_id: UUID,
        workspace_id: UUID,
        context: Optional[Dict[str, Any]] = None
    ) -> List[str]:
        """Get contextual suggestions for the user"""

        suggestions = []

        # Context-based suggestions
        if context and context.get("page") == "capex":
            suggestions.extend([
                "How do I create a new CapEx proposal?",
                "What's the approval process for my proposals?",
                "Show me my pending approvals",
                "What are the spending thresholds for approval?"
            ])
        elif context and context.get("page") == "workflow":
            suggestions.extend([
                "How do I check workflow status?",
                "What workflows are available?",
                "Why is my workflow stuck?",
                "How do I approve pending tasks?"
            ])
        else:
            # General suggestions
            suggestions.extend([
                "How can I help you today?",
                "Show me my dashboard",
                "What tasks need my attention?",
                "Help me with CapEx proposals"
            ])

        return suggestions[:5]  # Limit to top 5 suggestions

    async def _build_context(
        self,
        user_id: UUID,
        workspace_id: UUID,
        account_id: UUID,
        additional_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build comprehensive context for AI processing"""

        context = {
            "user_id": str(user_id),
            "workspace_id": str(workspace_id) if workspace_id is not None else None,
            "account_id": str(account_id),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "capabilities": [
                "capex_proposals",
                "workflow_management",
                "approvals",
                "data_queries",
                "help_guidance"
            ]
        }

        # Add user context (role, permissions, etc.)
        user_context = await self._get_user_context(user_id, workspace_id)
        context.update(user_context)

        playbook_id = additional_context.get("playbook_id") if additional_context else None
        locale = additional_context.get("locale") if additional_context else None
        accessible_tools = await self._get_accessible_tools(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
        )
        if accessible_tools:
            context["tool_catalog"] = accessible_tools

        # Add additional context if provided
        if additional_context:
            context["page_context"] = additional_context

        return context

    async def _get_user_context(
        self,
        user_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """Get user-specific context (role, permissions, recent activity)"""

        try:
            from core_platform.repositories.core.user import UserRepository
            from core_platform.repositories.core.user_role import UserRoleRepository

            user_repo = UserRepository(self.session)
            user_role_repo = UserRoleRepository(self.session)

            # Get user details
            user = await user_repo.get_by_id(user_id)
            if not user:
                return {
                    "user_role": "guest",
                    "permissions": [],
                    "recent_activity": []
                }

            # Get user roles
            user_roles = await user_role_repo.get_user_roles(user_id)
            role_names: List[str] = []
            for role_entry in user_roles:
                if hasattr(role_entry, "role") and role_entry.role:
                    role_names.append(role_entry.role.name)
                elif hasattr(role_entry, "name"):
                    role_names.append(role_entry.name)

            return {
                "user_name": f"{user.first_name} {user.last_name}".strip() if user.first_name else user.email,
                "user_role": role_names[0] if role_names else "member",
                "all_roles": role_names,
                "email": user.email,
                "permissions": []  # Could be extended to fetch actual permissions
            }
        except Exception as e:
            self.logger.error(f"Error fetching user context: {e}", exc_info=True)
            return {
                "user_role": "member",
                "permissions": [],
                "recent_activity": []
            }

    async def _process_with_ai(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> ChatResponse:
        """Process message with AI/LLM integration"""

        # Check if we should use LLM or rule-based responses
        # Always try LLM first, fall back to rule-based if it fails
        use_llm = context.get("use_llm", True)  # Default to True

        if use_llm:
            return await self._process_with_llm(message, context)
        else:
            return await self._process_rule_based(message, context)

    async def execute_tool(
        self,
        *,
        tool_name: str,
        payload: Dict[str, Any],
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID],
        playbook_id: Optional[UUID] = None,
        locale: Optional[str] = None
    ) -> Dict[str, Any]:
        """Execute a registered tool on behalf of the chat agent."""

        tool_context = self._build_tool_context(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
        )

        try:
            result = await self._get_tool_registry().execute(tool_name, payload, tool_context)
        except ToolExecutionError as exc:
            self.logger.warning(
                "Tool execution failed",
                extra={
                    "tool": tool_name,
                    "code": exc.code,
                    "details": exc.details,
                    "user_id": str(user_id),
                    "workspace_id": str(workspace_id) if workspace_id else None,
                },
            )
            return {
                "success": False,
                "error": str(exc),
                "code": exc.code,
                "details": exc.details,
            }
        except Exception as exc:  # pragma: no cover - unexpected failure path
            self.logger.exception(
                "Unexpected tool execution error",
                extra={
                    "tool": tool_name,
                    "user_id": str(user_id),
                    "workspace_id": str(workspace_id) if workspace_id else None,
                },
            )
            return {
                "success": False,
                "error": "Unexpected error during tool execution",
                "code": "UNEXPECTED_TOOL_ERROR",
                "details": {"error": str(exc)},
            }

        return {"success": True, "result": result}

    async def list_accessible_tools(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID],
        playbook_id: Optional[UUID] = None,
        locale: Optional[str] = None
    ) -> Dict[str, Any]:
        tools = await self._get_accessible_tools(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
        )
        return {"tools": tools}

    async def _auto_execute_tool_from_intent(
        self,
        message: str,
        context: Dict[str, Any],
        agent,
    ) -> Optional[ChatResponse]:
        parsed_user = _parse_uuid(context.get("user_id")) or self.current_user_id
        parsed_account = _parse_uuid(context.get("account_id"))
        parsed_workspace = _parse_uuid(context.get("workspace_id"))

        if not parsed_user or not parsed_account:
            return None

        self.logger.debug(
            "CHAT: Attempting playbook agent intent handling",
            extra={
                "user_id": str(parsed_user),
                "account_id": str(parsed_account),
                "workspace_id": str(parsed_workspace) if parsed_workspace else None,
                "playbook_id": context.get("playbook_id"),
            },
        )

        # Extract row_context for page/entity disambiguation
        # agent_type and context contain page information
        row_context = context.get("row_context") or {}
        agent_type = context.get("agent_type", "general")

        # Enhance row_context with agent_type and page metadata from context
        # Frontend passes: context.current_page, context.current_module, agent_type
        enhanced_row_context = dict(row_context)
        if agent_type:
            enhanced_row_context["agent_type"] = agent_type
        # Extract page info from context (frontend passes current_page, current_module)
        if context.get("current_page"):
            enhanced_row_context["current_page"] = context.get("current_page")
        if context.get("current_module"):
            enhanced_row_context["current_module"] = context.get("current_module")
        # Also check for page_type if frontend passes it
        if context.get("page_type"):
            enhanced_row_context["page_type"] = context.get("page_type")

        # Handle UnifiedAgent vs PlaybookAgent
        if isinstance(agent, UnifiedAgent):
            agent_result = await agent.handle(
                message,
                user_id=parsed_user,
                account_id=parsed_account,
                workspace_id=parsed_workspace,  # Typically None for account-level
                locale=context.get("locale"),
                request_id=self.request_id,
                row_context=enhanced_row_context,
            )
        else:
            # PlaybookAgent
            agent_result = await agent.maybe_handle(
                message,
                user_id=parsed_user,
                account_id=parsed_account,
                workspace_id=parsed_workspace,
                playbook_id=_parse_uuid(context.get("playbook_id")),
                locale=context.get("locale"),
                request_id=self.request_id,
                row_context=enhanced_row_context,
            )
        if agent_result:
            self.logger.info(
                "🛠️ CHAT: Playbook agent matched intent and executed a tool",
                extra={
                    "user_id": str(parsed_user),
                    "account_id": str(parsed_account),
                    "workspace_id": str(parsed_workspace) if parsed_workspace else None,
                    "playbook_id": context.get("playbook_id"),
                    "auto_tool": agent_result.metadata.get("tools") if agent_result.metadata else None,
                }
            )
        else:
            self.logger.debug(
                "CHAT: Playbook agent did not handle the message; continuing",
                extra={
                    "user_id": str(parsed_user),
                    "account_id": str(parsed_account),
                    "workspace_id": str(parsed_workspace) if parsed_workspace else None,
                    "playbook_id": context.get("playbook_id"),
                }
            )
        if agent_result:
            metadata = agent_result.metadata or {}

            return ChatResponse(
                message=agent_result.message,
                metadata=metadata,
                dynamic_components=agent_result.dynamic_components or [],
            )
        return None

    def _resolve_agent(self, context: Dict[str, Any]):
        """
        Resolve the appropriate agent based on playbook_id.

        Playbooks are at the account level and define which agent handles queries.

        Returns:
            UnifiedAgent for account-level queries (no playbook_id)
            PlaybookAgent for playbook-scoped queries (playbook_id set)
        """
        workspace_id = _parse_uuid(context.get("workspace_id"))
        playbook_id = context.get("playbook_id")

        # If no workspace and no playbook, use UnifiedAgent (account-level)
        if workspace_id is None and not playbook_id:
            return self._get_unified_agent()

        # Use playbook_id to determine the agent
        # playbook_id can be: "capex", "platform", or a UUID string
        agent_registry = self._get_playbook_agents()

        if playbook_id:
            # Normalize playbook_id - it could be a string identifier or UUID
            if isinstance(playbook_id, str) and playbook_id.lower() in ("capex", "platform"):
                return agent_registry.get(playbook_id.lower())

        # Default to CapEx for workspaces without explicit playbook
        # (This platform is CapEx-focused, so this is the sensible default)
        return agent_registry.get("capex")

    def _resolve_playbook_agent(self, context: Dict[str, Any]):
        """
        Legacy method for backward compatibility.

        Deprecated: Use _resolve_agent() instead.
        """
        return self._resolve_agent(context)

    async def _process_with_llm(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> ChatResponse:
        """Process message using the shared LLM gateway client with natural conversation support."""

        self.logger.debug(
            "🔎 CHAT: Evaluating playbook agent before invoking LLM",
            extra={
                "user_id": context.get("user_id"),
                "workspace_id": context.get("workspace_id"),
                "playbook_id": context.get("playbook_id"),
            }
        )

        # NEW: Detect message intent and extract entities
        intent = await self._detect_message_intent(message)
        entities = self._extract_entities(message)

        self.logger.info(
            f"💡 CHAT: Detected intent '{intent}' for message",
            extra={
                "intent": intent,
                "message_preview": message[:100],
                "entities": entities
            }
        )

        conversation_id = f"chat_{context.get('user_id')}_{context.get('workspace_id')}"

        # Get compressed conversation history (split by recency)
        recent_history, middle_history, old_history = await self._get_compressed_conversation_history(
            conversation_id,
            max_recent_turns=5
        )

        # Build system prompt based on intent
        agent = self._resolve_agent(context)

        if intent == "conversational":
            system_prompt = self._build_conversational_system_prompt()
        else:
            base_prompt = [
                "You are SynteraIQ's virtual assistant. Provide concise, actionable answers grounded in "
                "enterprise workflow and CapEx knowledge. Cite system capabilities when relevant.",
            ]
            # Add agent-specific prompt if available
            if hasattr(agent, "get_system_prompt"):
                agent_prompt = agent.get_system_prompt()
                if agent_prompt:
                    if isinstance(agent_prompt, list):
                        base_prompt.extend(agent_prompt)
                    else:
                        base_prompt.append(agent_prompt)
            system_prompt = "\n".join(base_prompt)

        # Build current context (user, role, page)
        current_context = f"""User: {context.get('user_name', 'User')}
Role: {context.get('user_role', 'Member')}
Current Page: {context.get('current_page', 'Unknown')}"""

        # Build entity hints
        entity_context = ""
        if entities and any(entities.values()):
            entity_hints = []
            if entities.get("fiscal_years"):
                entity_hints.append(f"Fiscal Years: {', '.join(entities['fiscal_years'])}")
            if entities.get("entity_types"):
                entity_hints.append(f"Entities: {', '.join(entities['entity_types'])}")
            if entities.get("amounts"):
                entity_hints.append(f"Amounts: {', '.join(entities['amounts'])}")
            entity_context = "Context Hints:\n" + "\n".join(entity_hints)

        # Build tool descriptions
        tool_section = ""
        if intent != "conversational":
            tool_section = self._format_tool_instructions(context.get("tool_catalog", []))

        # Assemble all context pieces
        context_pieces = {
            "system_prompt": system_prompt,
            "current_context": current_context,
            "user_message": message,
        }

        # Set priorities
        priorities = {
            "system_prompt": "critical",
            "current_context": "critical",
            "user_message": "critical",
        }

        # Add entity context if present
        if entity_context:
            context_pieces["entity_context"] = entity_context
            priorities["entity_context"] = "high"

        # Add conversation history by recency
        if recent_history:
            context_pieces["recent_history"] = recent_history
            priorities["recent_history"] = "high"

        if middle_history:
            context_pieces["middle_history"] = middle_history
            priorities["middle_history"] = "medium"

        if old_history:
            context_pieces["old_history"] = old_history
            priorities["old_history"] = "low"

        # Add tool descriptions
        if tool_section:
            context_pieces["tool_descriptions"] = f"Available Tools:\n{tool_section}"
            priorities["tool_descriptions"] = "medium"

        # Use ContextBudgetManager to allocate budget
        allocated_context = ContextBudgetManager.allocate_budget(context_pieces, priorities)

        # Build final prompt from allocated context
        prompt_parts = []

        # Add in priority order
        if "system_prompt" in allocated_context:
            prompt_parts.append(allocated_context["system_prompt"][0])

        if "current_context" in allocated_context:
            prompt_parts.append(allocated_context["current_context"][0])

        if "entity_context" in allocated_context:
            prompt_parts.append(allocated_context["entity_context"][0])

        if "tool_descriptions" in allocated_context:
            prompt_parts.append(allocated_context["tool_descriptions"][0])

        # Add history (old → middle → recent for chronological order)
        if "old_history" in allocated_context:
            prompt_parts.append(allocated_context["old_history"][0])

        if "middle_history" in allocated_context:
            prompt_parts.append(allocated_context["middle_history"][0])

        if "recent_history" in allocated_context:
            prompt_parts.append(f"Recent Conversation:\n{allocated_context['recent_history'][0]}")

        # User message always last
        if "user_message" in allocated_context:
            prompt_parts.append(f"User: {allocated_context['user_message'][0]}\nAssistant:")

        prompt = "\n\n".join(prompt_parts)

        # Log token usage
        total_tokens = sum(tokens for _, tokens in allocated_context.values())
        self.logger.info(
            f"📊 Context budget: {total_tokens}/{ContextBudgetManager.MAX_CONTEXT_TOKENS} tokens",
            extra={
                "total_tokens": total_tokens,
                "context_pieces": list(allocated_context.keys()),
                "intent": intent
            }
        )

        auto_tool_response = await self._auto_execute_tool_from_intent(
            message, context, agent
        )
        if auto_tool_response:
            self.logger.info(
                "✅ CHAT: Playbook agent satisfied the request via tool, skipping LLM",
                extra={
                    "user_id": context.get("user_id"),
                    "workspace_id": context.get("workspace_id"),
                    "playbook_id": context.get("playbook_id"),
                }
            )
            return auto_tool_response

        self.logger.info(
            "🤖 CHAT: Falling back to LLM gateway",
            extra={
                "message_length": len(message),
                "user_id": context.get("user_id"),
                "workspace_id": context.get("workspace_id"),
                "playbook_id": context.get("playbook_id"),
                "llm_used": True,
                "response_type": "llm_gateway"
            }
        )

        # NEW: Add tool_choice and response_mode based on detected intent
        llm_context = {
            "max_tokens": 900,
            "temperature": 0.3,
            "tool_choice": "auto",  # Let LLM decide whether to use tools
            "response_mode": "natural" if intent == "conversational" else "auto"
        }

        llm_request = LLMExecutorRequest(
            task_type="conversation",
            prompt=prompt,
            conversation_id=conversation_id,
            user_id=str(context.get("user_id")) if context.get("user_id") else None,
            cache_enabled=False,
            context=llm_context
        )

        try:
            llm_result = await self._get_llm_client().execute(llm_request)
        except Exception as exc:
            self.logger.error(f"LLM gateway execution failed: {exc}", exc_info=True)
            return await self._process_rule_based(message, context)

        if not llm_result.get("success"):
            error_message = llm_result.get("error", "Unknown LLM gateway error")
            self.logger.error(f"LLM gateway returned error: {error_message}")
            return await self._process_rule_based(message, context)

        output_message = (llm_result.get("content") or "").strip()
        if not output_message:
            self.logger.warning("LLM gateway returned empty response; falling back to rule-based answer")
            return await self._process_rule_based(message, context)

        await self._save_chat_interaction(conversation_id, message, output_message)

        suggestions = await self._generate_llm_suggestions(message, context)

        metadata = {
            "llm_used": True,
            "model": llm_result.get("model"),
            "provider": llm_result.get("provider"),
            "tokens": llm_result.get("tokens", {}),
            "response_type": "llm_gateway",
            "conversation_id": conversation_id
        }

        return ChatResponse(
            message=output_message,
            suggestions=suggestions,
            actions=[],
            metadata=metadata
        )

    async def _process_rule_based(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> ChatResponse:
        """Process message with rule-based responses (fallback)"""

        # Log that we're using rule-based responses, not LLM
        self.logger.info(
            "📝 CHAT: Using rule-based response (NO LLM call)",
            extra={
                "message_length": len(message),
                "user_id": context.get("user_id"),
                "llm_used": False,
                "response_type": "rule_based"
            }
        )

        message_lower = message.lower()

        if any(word in message_lower for word in ["workflow", "pending"]):
            return ChatResponse(
                message="I can help you with workflow management and approvals. You can check workflow status, approve pending items, or get help with stuck workflows.",
                suggestions=[
                    "Show pending approvals",
                    "Check workflow status",
                    "Help with stuck workflow"
                ],
                actions=[
                    {"type": "navigate", "target": "/workflows/pending"},
                    {"type": "query", "entity": "pending_approvals"}
                ]
            )

        elif any(word in message_lower for word in ["help", "how", "what"]):
            return ChatResponse(
                message="I'm here to help! I can assist with CapEx proposals, workflow management, approvals, and general navigation. What would you like to learn about?",
                suggestions=[
                    "CapEx proposal help",
                    "Workflow help",
                    "Approval process help",
                    "System navigation help"
                ]
            )

        else:
            return ChatResponse(
                message="I understand you're looking for help. I specialize in CapEx proposals, workflow management, and approvals. Could you tell me more about what you need assistance with?",
                suggestions=[
                    "Help with CapEx proposals",
                    "Help with workflows",
                    "Help with approvals",
                    "General system help"
                ]
            )

    async def _generate_llm_suggestions(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> List[str]:
        """Generate contextual suggestions based on LLM understanding"""

        # For now, return default suggestions
        # In the future, this could use a separate LLM call to generate suggestions
        suggestions = []

        message_lower = message.lower()

        if any(word in message_lower for word in ["capex", "proposal", "capital"]):
            suggestions = [
                "Create a new CapEx proposal",
                "Check my proposal status",
                "View approval thresholds",
                "Help with proposal workflow"
            ]
        elif any(word in message_lower for word in ["workflow", "approval", "pending"]):
            suggestions = [
                "Show pending approvals",
                "Check workflow status",
                "Help with stuck workflow",
                "View my tasks"
            ]
        else:
            suggestions = [
                "Help with CapEx proposals",
                "Help with workflows",
                "System navigation help",
                "View my dashboard"
            ]

        return suggestions[:4]  # Limit to 4 suggestions

    @transactional()
    async def _log_interaction(
        self,
        session: AsyncSession,
        user_id: UUID,
        workspace_id: Optional[UUID],
        message: str,
        response: str,
        session_id: Optional[UUID] = None
    ) -> None:
        """Log chat interaction for audit and analytics"""

        try:
            # Save to database via ChatSessionService for long-term persistence
            if session_id:
                from core_platform.entities.chat.chat_message import MessageRole

                # Save user message
                await self.chat_session_service.add_message(
                    session_id=session_id,
                    role=MessageRole.USER,
                    content=message
                )

                # Save assistant response
                await self.chat_session_service.add_message(
                    session_id=session_id,
                    role=MessageRole.ASSISTANT,
                    content=response
                )

                self.logger.info(
                    "Chat interaction logged to database",
                    extra={
                        "user_id": str(user_id),
                        "workspace_id": str(workspace_id),
                        "session_id": str(session_id),
                        "message_length": len(message),
                        "response_length": len(response)
                    }
                )
            else:
                self.logger.info(
                    "Chat interaction logged (no session_id)",
                    extra={
                        "user_id": str(user_id),
                        "workspace_id": str(workspace_id),
                        "message_length": len(message),
                        "response_length": len(response)
                    }
                )
        except Exception as e:
            self.logger.error(f"Failed to log interaction to database: {e}", exc_info=True)
            # Don't fail the chat if logging fails

    # ============= Clean Architecture Methods =============

    async def process_message_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Process a chat message and return AI response (clean architecture method).

        Args:
            data: Request data containing message, agent_type, user_id, etc.

        Returns:
            ServiceResult containing AI-generated response
        """
        try:
            # Extract and validate required fields
            message = data.get("message", "").strip()
            agent_type = data.get("agent_type", "general")
            user_id_str = data.get("user_id")
            workspace_id_str = data.get("workspace_id")
            account_id_str = data.get("account_id")
            context = data.get("context")

            # Validate required fields
            if not message:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Message content is required",
                    errors=["Missing message"]
                )

            if not user_id_str or not workspace_id_str or not account_id_str:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID, Workspace ID, and Account ID are required",
                    errors=["Missing required IDs"]
                )

            # Parse UUIDs
            try:
                user_id = UUID(user_id_str)
                workspace_id = UUID(workspace_id_str)
                account_id = UUID(account_id_str)
            except ValueError as e:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid UUID format",
                    errors=[str(e)]
                )

            # Process the message
            response = await self.process_message(
                message=message,
                agent_type=agent_type,
                user_id=user_id,
                workspace_id=workspace_id,
                account_id=account_id,
                context=context
            )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Message processed successfully",
                data=response
            )

        except Exception as e:
            logger.error(f"Unexpected error in process_message_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to process message",
                errors=["Internal server error"]
            )

    async def get_suggestions_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get contextual suggestions for the user (clean architecture method).

        Args:
            data: Request data containing user_id, workspace_id, and optional context

        Returns:
            ServiceResult containing suggestions
        """
        try:
            # Extract required fields
            user_id_str = data.get("user_id")
            workspace_id_str = data.get("workspace_id")
            context = data.get("context")

            # Validate required fields
            if not user_id_str or not workspace_id_str:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID and Workspace ID are required",
                    errors=["Missing required IDs"]
                )

            # Parse UUIDs
            try:
                user_id = UUID(user_id_str)
                workspace_id = UUID(workspace_id_str)
            except ValueError as e:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid UUID format",
                    errors=[str(e)]
                )

            # Get suggestions
            suggestions = await self.get_suggestions(
                user_id=user_id,
                workspace_id=workspace_id,
                context=context
            )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Suggestions retrieved successfully",
                data={
                    "suggestions": suggestions,
                    "count": len(suggestions)
                }
            )

        except Exception as e:
            logger.error(f"Unexpected error in get_suggestions_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to retrieve suggestions",
                errors=["Internal server error"]
            )

    async def get_chat_history_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get chat history for a user (clean architecture method).

        Args:
            data: Request data containing user_id, workspace_id, limit, offset

        Returns:
            ServiceResult containing chat history
        """
        try:
            # Extract fields
            user_id_str = data.get("user_id")
            workspace_id_str = data.get("workspace_id")
            limit = data.get("limit", 50)
            offset = data.get("offset", 0)

            # Validate required fields
            if not user_id_str or not workspace_id_str:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID and Workspace ID are required",
                    errors=["Missing required IDs"]
                )

            # Parse UUIDs
            try:
                user_id = UUID(user_id_str)
                workspace_id = UUID(workspace_id_str)
            except ValueError as e:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid UUID format",
                    errors=[str(e)]
                )

            # Validate pagination
            try:
                limit = min(int(limit), 100)  # Max 100 items
                offset = max(int(offset), 0)
            except (ValueError, TypeError):
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid pagination parameters",
                    errors=["limit and offset must be integers"]
                )

            # Get sessions from database via ChatSessionService
            sessions = await self.chat_session_service.list_user_sessions(
                user_id=user_id,
                workspace_id=workspace_id,
                limit=limit,
                offset=offset
            )

            # Build history response with messages for each session
            history = []
            for session_obj in sessions:
                # Get messages for each session
                messages = await self.chat_session_service.get_messages_for_session(session_obj.id)

                history.append({
                    "session_id": str(session_obj.id),
                    "title": session_obj.title or "Untitled Chat",
                    "created_at": session_obj.created_at.isoformat() if session_obj.created_at else None,
                    "updated_at": session_obj.updated_at.isoformat() if session_obj.updated_at else None,
                    "message_count": len(messages),
                    "messages": [
                        {
                            "role": msg.role.value if hasattr(msg.role, 'value') else str(msg.role),
                            "content": msg.content,
                            "created_at": msg.created_at.isoformat() if msg.created_at else None
                        }
                        for msg in messages[-5:]  # Last 5 messages per session for preview
                    ]
                })

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Chat history retrieved successfully",
                data={
                    "history": history,
                    "total": len(sessions),
                    "limit": limit,
                    "offset": offset
                }
            )

        except Exception as e:
            logger.error(f"Unexpected error in get_chat_history_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to retrieve chat history",
                errors=["Internal server error"]
            )

    async def clear_chat_history_clean(
        self,
        data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Clear chat history for a user (clean architecture method).

        Args:
            data: Request data containing user_id and workspace_id

        Returns:
            ServiceResult indicating success or failure
        """
        try:
            # Extract required fields
            user_id_str = data.get("user_id")
            workspace_id_str = data.get("workspace_id")

            # Validate required fields
            if not user_id_str or not workspace_id_str:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID and Workspace ID are required",
                    errors=["Missing required IDs"]
                )

            # Parse UUIDs
            try:
                user_id = UUID(user_id_str)
                workspace_id = UUID(workspace_id_str)
            except ValueError as e:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Invalid UUID format",
                    errors=[str(e)]
                )

            # Get all user sessions from database
            sessions = await self.chat_session_service.list_user_sessions(
                user_id=user_id,
                workspace_id=workspace_id,
                limit=1000  # Get all sessions
            )

            # Delete each session
            deleted_count = 0
            for session_obj in sessions:
                try:
                    deleted = await self.chat_session_service.delete_session(
                        session_id=session_obj.id,
                        user_id=user_id
                    )
                    if deleted:
                        deleted_count += 1
                except Exception as e:
                    self.logger.error(f"Failed to delete session {session_obj.id}: {e}")
                    continue

            self.logger.info(
                "Chat history cleared",
                extra={
                    "user_id": str(user_id),
                    "workspace_id": str(workspace_id),
                    "sessions_deleted": deleted_count
                }
            )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message=f"Chat history cleared successfully. Deleted {deleted_count} session(s)",
                data={
                    "user_id": str(user_id),
                    "workspace_id": str(workspace_id),
                    "deleted_count": deleted_count,
                    "cleared_at": datetime.now(timezone.utc).isoformat()
                }
            )

        except Exception as e:
            logger.error(f"Unexpected error in clear_chat_history_clean: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to clear chat history",
                errors=["Internal server error"]
            )

    async def _get_chat_history(self, conversation_id: str) -> List[Dict[str, str]]:
        """Get chat history for a conversation using Redis context service"""
        try:
            from core_platform.services.redis import LLMContextService

            context_service = LLMContextService()
            await context_service.initialize()

            # Get conversation context
            context = await context_service.get_conversation_context(conversation_id)

            if not context:
                await context_service.close()
                return []

            # Convert context messages to LangChain format
            chat_history = []
            for msg in context.messages:
                if msg.role == "user":
                    chat_history.append({"role": "human", "content": msg.content})
                elif msg.role == "assistant":
                    chat_history.append({"role": "ai", "content": msg.content})

            await context_service.close()
            self.logger.info(f"💾 CHAT: Retrieved {len(chat_history)} messages from Redis for {conversation_id}")
            return chat_history

        except Exception as e:
            self.logger.error(f"Error getting chat history for {conversation_id}: {e}")
            return []

    async def _save_chat_interaction(self, conversation_id: str, user_message: str, assistant_response: str):
        """Save chat interaction to Redis for conversation continuity"""
        try:
            from core_platform.services.redis import LLMContextService

            context_service = LLMContextService()
            await context_service.initialize()

            # Save the interaction
            success = await context_service.update_conversation_context(
                conversation_id=conversation_id,
                user_message=user_message,
                assistant_response=assistant_response,
                system_prompt="You are a helpful business assistant for SynteraIQ."
            )

            await context_service.close()

            if success:
                self.logger.info(f"💾 CHAT: Saved interaction to Redis for {conversation_id}")
            else:
                self.logger.error(f"❌ CHAT: Failed to save interaction to Redis for {conversation_id}")

        except Exception as e:
            self.logger.error(f"Error saving chat interaction for {conversation_id}: {e}")


def _auto_execute_tool_from_intent(message: str, context: Dict[str, Any]) -> Optional[ChatResponse]:
    """
    Attempts to automatically execute a tool based on the user's message intent.
    This is a simplified example; in a real system, you'd use a more sophisticated
    intent recognition model and tool registry metadata.
    """
    tool_registry = ToolRegistry(context["session"]) # Assuming session is available in context

    # Example: If the message contains "pending approval", try to list proposals
    if _contains_pending_phrase(message):
        try:
            tool_context = ToolContext(
                user_id=context["user_id"],
                account_id=context["account_id"],
                workspace_id=context["workspace_id"],
                playbook_id=context.get("playbook_id"),
                request_id=context["request_id"],
                locale=context.get("locale"),
            )
            result = tool_registry.execute("list_proposals", {"status": "pending_approval"}, tool_context)
            if result.get("success") and result.get("result"):
                proposals = result["result"].get("items", [])
                if proposals:
                    summary_lines = [
                        "Here are the pending proposals I found:",
                        ""
                    ]
                    for proposal in proposals[:10]:
                        summary_lines.append(
                            f"• {proposal.get('proposal_no', 'N/A')} – {proposal.get('name', 'Unnamed')}"
                        )
                    return ChatResponse(
                        message="\n".join(summary_lines),
                        metadata={
                            "tool": "list_proposals",
                            "auto_generated": True,
                        },
                    )
        except ToolExecutionError as exc:
            self.logger.warning(
                "Tool execution failed during auto-intent",
                extra={
                    "tool": "list_proposals",
                    "code": exc.code,
                    "details": exc.details,
                    "user_id": str(context.get("user_id")),
                    "workspace_id": str(context.get("workspace_id")) if context.get("workspace_id") else None,
                },
            )
        except Exception as exc:  # pragma: no cover - unexpected failure path
            self.logger.exception(
                "Unexpected error during auto-intent tool execution",
                extra={
                    "tool": "list_proposals",
                    "user_id": str(context.get("user_id")),
                    "workspace_id": str(context.get("workspace_id")) if context.get("workspace_id") else None,
                },
            )

    return None


def _contains_pending_phrase(text: str) -> bool:
    lower_text = text.lower()
    return any(phrase in lower_text for phrase in [
        "pending proposal",
        "pending approval",
        "pending proposals",
        "waiting for approval",
        "on hold proposals",
    ])


def _parse_uuid(value: Optional[str]) -> Optional[UUID]:
    if not value:
        return None
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None
