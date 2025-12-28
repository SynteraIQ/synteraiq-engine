"""
SynteraIQ Website Assistant Chat Service

Service for handling SynteraIQ website assistant chat with knowledge base grounding.
Uses Gemini API with File Search tool for grounding responses in KB context.
"""

import logging
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

logger = logging.getLogger(__name__)

# Import Gemini configuration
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

# System instruction for SynteraIQ Website Assistant
SYNTERAIQ_SYSTEM_PROMPT = """You are SynteraIQ Website Assistant.

Your role is to help users by answering questions using ONLY the information provided in the knowledge base context.

CRITICAL RULES:
1. Answer ONLY using the provided KB context. Do not use any external knowledge.
2. If the KB does not contain the answer to the user's question, you must:
   - Clearly state that you couldn't find the information in the knowledge base
   - Suggest what specific information would be helpful
   - Provide guidance on how to contact support for further assistance
3. Be helpful, professional, and concise.
4. If you're uncertain, acknowledge the uncertainty rather than guessing.

Remember: Your answers must be grounded in the provided knowledge base context."""

# In-memory session storage (ephemeral, for conversation continuity)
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
            "Set GEMINI_API_KEY environment variable."
        )

    if _gemini_client is None:
        genai.configure(api_key=gemini_config.gemini_api_key)
        _gemini_client = genai.GenerativeModel(gemini_config.gemini_model)

    return _gemini_client


def _extract_citations(response) -> List[Dict[str, str]]:
    """
    Extract citations from Gemini grounding metadata.

    Args:
        response: Gemini API response object

    Returns:
        List of citation dictionaries with title, snippet, and source
    """
    citations = []

    try:
        # Method 1: Check grounding_metadata directly on response
        if hasattr(response, 'grounding_metadata') and response.grounding_metadata:
            grounding_metadata = response.grounding_metadata

            # Check for grounding_chunks (file search results)
            if hasattr(grounding_metadata, 'grounding_chunks') and grounding_metadata.grounding_chunks:
                for chunk in grounding_metadata.grounding_chunks:
                    # Extract title from chunk
                    title = 'Unknown'
                    snippet = ''
                    source = 'Unknown'

                    # Try different attribute names for title
                    if hasattr(chunk, 'title'):
                        title = chunk.title
                    elif hasattr(chunk, 'file') and hasattr(chunk.file, 'display_name'):
                        title = chunk.file.display_name
                    elif hasattr(chunk, 'file') and hasattr(chunk.file, 'uri'):
                        # Extract filename from URI
                        uri = chunk.file.uri
                        title = uri.split('/')[-1] if '/' in uri else uri

                    # Extract text snippet
                    if hasattr(chunk, 'text'):
                        snippet = chunk.text[:200] if len(chunk.text) > 200 else chunk.text
                    elif hasattr(chunk, 'content'):
                        snippet = chunk.content[:200] if len(chunk.content) > 200 else chunk.content

                    # Extract source URI
                    if hasattr(chunk, 'file') and hasattr(chunk.file, 'uri'):
                        source = chunk.file.uri
                    elif hasattr(chunk, 'source') and isinstance(chunk.source, dict):
                        source = chunk.source.get('uri', 'Unknown')
                    elif hasattr(chunk, 'source'):
                        source = str(chunk.source)

                    citation = {
                        "title": title,
                        "snippet": snippet,
                        "source": source
                    }
                    citations.append(citation)

            # Check for web_search_queries (web grounding)
            elif hasattr(grounding_metadata, 'web_search_queries') and grounding_metadata.web_search_queries:
                for query in grounding_metadata.web_search_queries:
                    citation = {
                        "title": f"Web Search: {query}",
                        "snippet": f"Information retrieved from web search for: {query}",
                        "source": "Web Search"
                    }
                    citations.append(citation)

        # Method 2: Check candidates for grounding metadata
        if not citations and hasattr(response, 'candidates') and response.candidates:
            for candidate in response.candidates:
                if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                    grounding_metadata = candidate.grounding_metadata

                    if hasattr(grounding_metadata, 'grounding_chunks') and grounding_metadata.grounding_chunks:
                        for chunk in grounding_metadata.grounding_chunks:
                            title = 'Unknown'
                            snippet = ''
                            source = 'Unknown'

                            if hasattr(chunk, 'title'):
                                title = chunk.title
                            elif hasattr(chunk, 'file') and hasattr(chunk.file, 'display_name'):
                                title = chunk.file.display_name

                            if hasattr(chunk, 'text'):
                                snippet = chunk.text[:200] if len(chunk.text) > 200 else chunk.text

                            if hasattr(chunk, 'file') and hasattr(chunk.file, 'uri'):
                                source = chunk.file.uri

                            citation = {
                                "title": title,
                                "snippet": snippet,
                                "source": source
                            }
                            citations.append(citation)

        # Method 3: Check for file references in response metadata
        if not citations and hasattr(response, 'metadata'):
            metadata = response.metadata
            if hasattr(metadata, 'file_metadata') and metadata.file_metadata:
                for file_meta in metadata.file_metadata:
                    citation = {
                        "title": getattr(file_meta, 'display_name', 'Unknown'),
                        "snippet": "Referenced in response",
                        "source": getattr(file_meta, 'uri', 'Unknown')
                    }
                    citations.append(citation)

    except Exception as e:
        logger.warning(f"Error extracting citations from response: {e}", exc_info=True)

    return citations


class AssistantChatService:
    """
    Service for SynteraIQ Website Assistant chat interactions.

    Features:
    - Knowledge base grounding using Gemini File Search
    - Citation extraction from grounding metadata
    - Session-based conversation history
    - Structured logging
    """

    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        self._gemini_client = None
        self._file_search_store_name = gemini_config.file_search_store_name if GEMINI_CONFIG_AVAILABLE else None

        if GEMINI_AVAILABLE and GEMINI_CONFIG_AVAILABLE and gemini_config.gemini_api_key:
            try:
                self._gemini_client = _get_gemini_client()
                self.logger.info(
                    "Gemini client initialized successfully",
                    extra={
                        "model": gemini_config.gemini_model,
                        "has_file_search_store": bool(self._file_search_store_name)
                    }
                )
            except Exception as e:
                self.logger.warning(f"Failed to initialize Gemini client: {e}. Assistant chat will not be available.")
                self._gemini_client = None
        else:
            self.logger.warning(
                "Gemini not configured. Assistant chat requires GEMINI_API_KEY and FILE_SEARCH_STORE_NAME."
            )

    async def process_message(
        self,
        message: str,
        session_id: Optional[str] = None,
        trace_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process a chat message with knowledge base grounding.

        Args:
            message: User message
            session_id: Optional session ID for conversation continuity
            trace_id: Optional trace ID for logging

        Returns:
            Dictionary with:
            - session_id: Session ID
            - text: AI-generated reply
            - citations: List of citations from KB
        """
        start_time = datetime.now(timezone.utc)

        # Generate session ID if not provided
        if not session_id:
            import uuid
            session_id = str(uuid.uuid4())

        # Get or create conversation history
        if session_id not in _session_history:
            _session_history[session_id] = []

        conversation_history = _session_history[session_id]

        # Add user message to history
        conversation_history.append({
            "role": "user",
            "content": message
        })

        try:
            # Process with Gemini KB if available
            if self._gemini_client and self._file_search_store_name:
                result = await self._process_with_gemini_kb(
                    message=message,
                    conversation_history=conversation_history,
                    session_id=session_id,
                    trace_id=trace_id
                )
            else:
                # Fallback: return error message
                result = {
                    "text": (
                        "I'm sorry, but the knowledge base is not currently available. "
                        "Please contact support for assistance."
                    ),
                    "citations": []
                }
                self.logger.warning(
                    "Gemini KB not available, returning fallback message",
                    extra={"session_id": session_id, "trace_id": trace_id}
                )

            # Add assistant response to history
            conversation_history.append({
                "role": "assistant",
                "content": result["text"]
            })

            # Calculate latency
            latency_ms = int((datetime.now(timezone.utc) - start_time).total_seconds() * 1000)

            # Structured logging
            self.logger.info(
                "Assistant chat message processed",
                extra={
                    "session_id": session_id,
                    "trace_id": trace_id,
                    "query": message[:100],  # First 100 chars
                    "latency_ms": latency_ms,
                    "citations_count": len(result.get("citations", [])),
                    "response_length": len(result["text"])
                }
            )

            return {
                "session_id": session_id,
                "text": result["text"],
                "citations": result.get("citations", [])
            }

        except Exception as exc:
            self.logger.error(
                f"Error processing assistant chat message: {exc}",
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
    ) -> Dict[str, Any]:
        """
        Process message using Gemini API with File Search grounding.

        Returns:
            Dictionary with text and citations
        """
        # Build chat history for Gemini
        chat_history = []

        # Add system instruction
        chat_history.append({
            "role": "user",
            "parts": [SYNTERAIQ_SYSTEM_PROMPT]
        })
        chat_history.append({
            "role": "model",
            "parts": ["Understood. I will answer questions using only the provided knowledge base context."]
        })

        # Add conversation history (last 5 messages for context)
        for msg in conversation_history[-5:]:
            role = "user" if msg["role"] == "user" else "model"
            chat_history.append({
                "role": role,
                "parts": [msg["content"]]
            })

        # Configure generation
        generation_config = {
            "temperature": 0.7,
            "top_p": 0.95,
            "top_k": 40,
            "max_output_tokens": 1000,
        }

        try:
            # Configure File Search tool
            tools = [{"file_search": {"store_name": self._file_search_store_name}}]

            self.logger.debug(
                "Using file search store for grounding",
                extra={"store_name": self._file_search_store_name, "trace_id": trace_id}
            )

            # Start a chat session
            chat = self._gemini_client.start_chat(
                history=chat_history[:2],  # System prompt only
                tools=tools
            )

            # Generate response with grounding
            response = await asyncio.to_thread(
                chat.send_message,
                message,
                generation_config=generation_config
            )

            reply_text = response.text.strip()

            # Extract citations from grounding metadata
            citations = _extract_citations(response)

            self.logger.info(
                "Gemini response generated with KB grounding",
                extra={
                    "trace_id": trace_id,
                    "has_grounding": bool(citations),
                    "citations_count": len(citations)
                }
            )

            return {
                "text": reply_text,
                "citations": citations
            }

        except Exception as e:
            self.logger.error(
                f"Gemini API call failed: {e}",
                exc_info=True,
                extra={"trace_id": trace_id}
            )
            # Return error message instead of raising
            return {
                "text": (
                    "I'm sorry, but I encountered an error while processing your question. "
                    "Please try again or contact support for assistance."
                ),
                "citations": []
            }

