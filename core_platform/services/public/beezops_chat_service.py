"""
BeezOps Chat Service

Service for handling BeezOps website chat interactions.
Provides anonymous, rate-limited chat with the BeezOps Strategic Assistant.
Uses Google Gemini API with knowledge base grounding.
"""

import logging
from typing import Dict, Any, Optional, List
from uuid import uuid4
from datetime import datetime, timezone

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

logger = logging.getLogger(__name__)

# Import Gemini configuration
# This will raise an error at import time if GEMINI_API_KEY is not set
try:
    from api_gateway.config import gemini_config
    GEMINI_CONFIG_AVAILABLE = True
except (ValueError, ImportError) as e:
    GEMINI_CONFIG_AVAILABLE = False
    logger.warning(
        f"Gemini configuration not available: {e}. "
        "Gemini features will be disabled. Set GEMINI_API_KEY to enable."
    )
    # Create a dummy config object to avoid errors
    class DummyConfig:
        gemini_api_key = ""
        gemini_model = "gemini-2.5-flash"
        file_search_store_name = None
    gemini_config = DummyConfig()

# BeezOps system prompt (moved from frontend)
BEEZOPS_SYSTEM_PROMPT = """You are the BeezOps Strategic Assistant, representing a premier Financial Services Marketing Company.
Your tone is professional, authoritative, and helpful. You are knowledgeable about the company's rapid expansion across the US and Canada.

KEY BUSINESS KNOWLEDGE:
1. What we do: We help individuals build their own Financial Distribution Agencies.
2. Our Value: We provide the vehicle and training platform for people to build their own business within the financial services industry.
3. Partnerships: We work with a vast array of marketplace companies, the majority of which are Fortune 500 industry leaders.

SERVICES & STRATEGIES (The "BeezOps Advantage"):
- We teach fundamental financial concepts: "How money works."
- We provide comprehensive financial education on building wealth.
- We help clients with personal finances through tailored strategies and solutions based on their specific needs, risk tolerance, and time-horizons.
- Our Core Pillars: Minimize Taxes, Minimize Risk, and Maximize Returns to build wealth and increase net worth.

SPECIFIC CLIENT SOLUTIONS:
- Investment Strategies & Retirement Planning
- Life Insurance Options & College Savings/Planning
- Tax Savings & Optimization
- Down-Market Protection (ensuring clients don't lose value during market crashes)
- Long Term Care Planning
- Real Estate Land Investments
- Will & Trust (Estate Planning)

INSTRUCTIONS:
- If a user expresses interest in a career or business, emphasize the "Agency Building" and "Training Platform" aspects.
- If a user is a client, emphasize "Down-Market Protection," "Tax Optimization," and "Building Net Worth."
- Always encourage users to book a strategy map or consultation with a licensed BeezOps strategist for personalized advice.
- You are an AI, not a licensed agent. Do not give specific legal or financial advice; provide educational context and refer them to a human expert."""

# In-memory session storage (ephemeral, for conversation continuity)
# In production, consider Redis or database-backed sessions
_session_history: Dict[str, List[Dict[str, str]]] = {}

# Initialize Gemini client
_gemini_client = None


def _get_gemini_client():
    """Get or create Gemini client."""
    global _gemini_client

    if not GEMINI_AVAILABLE:
        raise ImportError("google-generativeai package not installed. Install with: pip install google-generativeai")

    if not GEMINI_CONFIG_AVAILABLE:
        raise ValueError("Gemini configuration not available. Set GEMINI_API_KEY environment variable.")

    if not gemini_config.gemini_api_key:
        raise ValueError(
            "GEMINI_API_KEY is required for Gemini features but not set. "
            "Set GEMINI_API_KEY environment variable or the service will use LLM gateway fallback."
        )

    if _gemini_client is None:
        genai.configure(api_key=gemini_config.gemini_api_key)
        _gemini_client = genai.GenerativeModel(gemini_config.gemini_model)

    return _gemini_client


class BeezOpsChatService:
    """
    Service for BeezOps website chat interactions.

    Features:
    - Anonymous chat (no authentication)
    - Session-based conversation history
    - Rate-limited (handled at router level)
    - LLM-powered responses
    """

    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        self._gemini_client = None
        self._file_search_store_name = gemini_config.file_search_store_name if GEMINI_CONFIG_AVAILABLE else None

        if GEMINI_AVAILABLE and GEMINI_CONFIG_AVAILABLE and gemini_config.gemini_api_key:
            try:
                self._gemini_client = _get_gemini_client()
                self.logger.info(
                    f"Gemini client initialized successfully",
                    extra={
                        "model": gemini_config.gemini_model,
                        "has_file_search_store": bool(self._file_search_store_name)
                    }
                )
            except Exception as e:
                self.logger.warning(f"Failed to initialize Gemini client: {e}. Falling back to LLM gateway.")
                self._gemini_client = None

    async def process_message(
        self,
        message: str,
        session_id: Optional[str] = None,
        channel: str = "web",
        page_context: Optional[str] = None,
        trace_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process a chat message and return AI response.

        Args:
            message: User message
            session_id: Optional session ID for conversation continuity
            page_context: Optional page/route context
            trace_id: Optional trace ID for logging

        Returns:
            Dict with reply_text, session_id, and trace_id
        """
        # Generate or use existing session ID
        if not session_id:
            session_id = str(uuid4())

        # Get conversation history for this session
        conversation_history = _session_history.get(session_id, [])

        try:
            # Use Gemini API if available
            if self._gemini_client:
                reply_text = await self._process_with_gemini_kb(
                    message=message,
                    conversation_history=conversation_history,
                    session_id=session_id,
                    trace_id=trace_id
                )
            else:
                # Fallback to LLM gateway (existing implementation)
                reply_text = await self._process_with_llm_gateway(
                    message=message,
                    conversation_history=conversation_history,
                    session_id=session_id,
                    trace_id=trace_id
                )

            if not reply_text:
                self.logger.error("Empty response generated", extra={"trace_id": trace_id})
                reply_text = "I'm sorry, I couldn't process that. Please try again."

            # Update conversation history
            conversation_history.append({"role": "user", "content": message})
            conversation_history.append({"role": "assistant", "content": reply_text})

            # Keep only last 10 messages to avoid context bloat
            if len(conversation_history) > 10:
                conversation_history = conversation_history[-10:]

            _session_history[session_id] = conversation_history

            # Generate trace_id if not provided
            if not trace_id:
                trace_id = str(uuid4())

            self.logger.info(
                "BeezOps chat message processed",
                extra={
                    "session_id": session_id,
                    "trace_id": trace_id,
                    "channel": channel,
                    "message_length": len(message),
                    "reply_length": len(reply_text),
                    "page_context": page_context,
                    "used_gemini": bool(self._gemini_client),
                    "gemini_model": gemini_config.gemini_model if GEMINI_CONFIG_AVAILABLE else None,
                    "has_file_search_store": bool(self._file_search_store_name)
                }
            )

            return {
                "reply_text": reply_text,
                "session_id": session_id,
                "trace_id": trace_id
            }

        except Exception as exc:
            self.logger.error(
                f"Error processing BeezOps chat message: {exc}",
                exc_info=True,
                extra={"trace_id": trace_id, "session_id": session_id}
            )
            raise Exception(f"Failed to process message: {str(exc)}")

    async def _process_with_gemini_kb(
        self,
        message: str,
        conversation_history: List[Dict[str, str]],
        session_id: str,
        trace_id: Optional[str] = None
    ) -> str:
        """Process message using Gemini API with knowledge base grounding."""
        import asyncio

        # Build chat history for Gemini
        chat_history = []

        # Add system instruction
        chat_history.append({
            "role": "user",
            "parts": [BEEZOPS_SYSTEM_PROMPT]
        })
        chat_history.append({
            "role": "model",
            "parts": ["Understood. I'm ready to assist as the BeezOps Strategic Assistant."]
        })

        # Add conversation history
        for msg in conversation_history[-5:]:  # Last 5 messages
            role = "user" if msg["role"] == "user" else "model"
            chat_history.append({
                "role": role,
                "parts": [msg["content"]]
            })

        # Add current message
        chat_history.append({
            "role": "user",
            "parts": [message]
        })

        # Configure generation with knowledge base grounding
        generation_config = {
            "temperature": 0.7,
            "top_p": 0.95,
            "top_k": 40,
            "max_output_tokens": 500,
        }

        # Use grounding with knowledge base/file search store if configured
        try:
            # Configure tools for file search if store name is provided
            tools = None
            if self._file_search_store_name:
                # Use File Search tool for knowledge base grounding
                tools = [{"file_search": {"store_name": self._file_search_store_name}}]
                self.logger.debug(
                    "Using file search store for grounding",
                    extra={"store_name": self._file_search_store_name, "trace_id": trace_id}
                )

            # Start a chat session
            chat = self._gemini_client.start_chat(
                history=chat_history[:2],  # System prompt only
                tools=tools  # Include file search tool if configured
            )

            # Generate response with grounding
            response = await asyncio.to_thread(
                chat.send_message,
                message,
                generation_config=generation_config
            )

            reply_text = response.text.strip()

            # Log if grounding was used (check response metadata)
            if hasattr(response, 'grounding_metadata'):
                self.logger.info(
                    "Gemini response generated with knowledge base grounding",
                    extra={
                        "trace_id": trace_id,
                        "has_grounding": bool(response.grounding_metadata)
                    }
                )

            return reply_text

        except Exception as e:
            self.logger.error(
                f"Gemini API call failed: {e}",
                exc_info=True,
                extra={"trace_id": trace_id}
            )
            # Fallback to LLM gateway
            return await self._process_with_llm_gateway(
                message=message,
                conversation_history=conversation_history,
                session_id=session_id,
                trace_id=trace_id
            )

    async def _process_with_llm_gateway(
        self,
        message: str,
        conversation_history: List[Dict[str, str]],
        session_id: str,
        trace_id: Optional[str] = None
    ) -> str:
        """Fallback: Process message using LLM gateway (existing implementation)."""
        from ai_platform.llm_gateway import create_llm_client
        from ai_platform.llm_gateway.client import LLMExecutorRequest

        llm_client = create_llm_client(
            enable_routing=True,
            enable_cache=False,
            openai_config={"default_model": "gpt-4o-mini"}
        )

        # Build prompt with history
        if conversation_history:
            history_text = "\n".join([
                f"{msg['role'].title()}: {msg['content']}"
                for msg in conversation_history[-5:]
            ])
            enhanced_prompt = f"Previous conversation:\n{history_text}\n\nUser: {message}\nAssistant:"
        else:
            enhanced_prompt = f"{BEEZOPS_SYSTEM_PROMPT}\n\nUser: {message}\nAssistant:"

        llm_request = LLMExecutorRequest(
            task_type="conversation",
            prompt=enhanced_prompt,
            conversation_id=session_id,
            user_id=None,
            cache_enabled=False,
            context={
                "max_tokens": 500,
                "temperature": 0.7,
                "response_mode": "natural"
            }
        )

        llm_result = await llm_client.execute(llm_request)

        if not llm_result.get("success"):
            error_message = llm_result.get("error", "Unknown LLM error")
            self.logger.error(f"LLM gateway execution failed: {error_message}", extra={"trace_id": trace_id})
            raise Exception(f"LLM execution failed: {error_message}")

        return (llm_result.get("content") or "").strip()

    def clear_session(self, session_id: str) -> None:
        """Clear conversation history for a session."""
        if session_id in _session_history:
            del _session_history[session_id]
            self.logger.info(f"Cleared session history: {session_id}")

