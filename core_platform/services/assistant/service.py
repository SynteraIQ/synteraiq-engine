"""
SynteraIQ Assistant Service

Orchestrates retrieval, response generation, and citation formatting.
Uses pluggable retrieval adapters for knowledge base grounding.
"""

import logging
import asyncio
import uuid
import random
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timezone

# Initialize logger early so it can be used in import blocks
logger = logging.getLogger(__name__)

try:
    import google.genai as genai
    GEMINI_AVAILABLE = True
except ImportError as e:
    GEMINI_AVAILABLE = False
    logger.debug(f"google-genai package not available: {e}")

from .retrieval.base import RetrievalAdapter, RetrievalChunk
from .retrieval.google_file_search import GoogleFileSearchAdapter
from .retrieval.rag_adapter import RAGRetrievalAdapter
from .retrieval.rag_adapter import RAGRetrievalAdapter


def _is_config_available() -> tuple[bool, Optional[Any]]:
    """
    Dynamically check if Gemini config is available.

    Returns:
        Tuple of (is_available: bool, config: Optional[GeminiConfig])
        If config is not available, returns (False, None)
    """
    try:
        from api_gateway.config import gemini_config
        if hasattr(gemini_config, 'gemini_api_key') and gemini_config.gemini_api_key:
            return True, gemini_config
        return False, None
    except (ValueError, ImportError) as e:
        logger.debug(f"Config not available: {e}")
        return False, None

# BeezOps system prompt (same as used in public chat service)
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
- Answer questions using the information provided in the knowledge base context when available.
- If the KB does not contain the answer, use your knowledge about BeezOps services and strategies to provide helpful information.
- If a user expresses interest in a career or business, emphasize the "Agency Building" and "Training Platform" aspects.
- If a user is a client, emphasize "Down-Market Protection," "Tax Optimization," and "Building Net Worth."
- Always encourage users to book a strategy map or consultation with a licensed BeezOps strategist for personalized advice.
- You are an AI, not a licensed agent. Do not give specific legal or financial advice; provide educational context and refer them to a human expert.
- Be helpful, professional, and concise. If you're uncertain, acknowledge the uncertainty rather than guessing."""

# In-memory session storage (ephemeral, for conversation continuity)
_session_history: Dict[str, List[Dict[str, str]]] = {}

# Initialize Gemini client for response generation
_gemini_client = None


def _get_gemini_client():
    """Get or create Gemini client for response generation."""
    global _gemini_client

    if not GEMINI_AVAILABLE:
        raise ImportError("google-genai package not installed")

    # Dynamic config check
    config_available, config = _is_config_available()
    if not config_available or not config or not config.gemini_api_key:
        raise ValueError("Gemini configuration not available")

    if _gemini_client is None:
        # New google.genai package uses Client
        _gemini_client = genai.Client(api_key=config.gemini_api_key)

    return _gemini_client


def _format_citations(chunks: List[RetrievalChunk]) -> List[Dict[str, str]]:
    """
    Format retrieval chunks into citation dictionaries.

    Args:
        chunks: List of RetrievalChunk objects

    Returns:
        List of citation dictionaries with title, snippet, and source
    """
    citations = []
    for chunk in chunks:
        citation = {
            "title": chunk.title,
            "snippet": chunk.snippet[:200] if len(chunk.snippet) > 200 else chunk.snippet,
            "source": chunk.source
        }
        citations.append(citation)
    return citations


class AssistantService:
    """
    SynteraIQ Website Assistant service.

    Orchestrates:
    1. Retrieval: Get relevant chunks from KB using retrieval adapter
    2. Response Generation: Generate grounded response using Gemini
    3. Citation Formatting: Format retrieval chunks as citations
    """

    def __init__(self, retrieval_adapter: Optional[RetrievalAdapter] = None):
        """
        Initialize assistant service.

        Args:
            retrieval_adapter: Retrieval adapter to use. If None, selected based on environment variables:
                - PINECONE_API_KEY set → RAG (Pinecone + OpenAI embeddings)
                - GEMINI_API_KEY set (no PINECONE_API_KEY) → Google File Search
                - Neither set → Auto-detect (tries RAG first, then Google File Search)
        """
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")

        # Use provided adapter or select based on environment variables
        if retrieval_adapter is None:
            import os

            # Check environment variables to determine which adapter to use
            pinecone_api_key = os.getenv("PINECONE_API_KEY")
            gemini_api_key = os.getenv("GEMINI_API_KEY")

            if pinecone_api_key:
                # PINECONE_API_KEY is set - use RAG adapter
                from .retrieval.rag_adapter import RAGRetrievalAdapter
                rag_adapter = RAGRetrievalAdapter()

                if rag_adapter.is_available():
                    retrieval_adapter = rag_adapter
                    self.logger.info(
                        "Using RAG retrieval adapter (Pinecone + OpenAI embeddings)",
                        extra={"selected_by": "PINECONE_API_KEY env var"}
                    )
                else:
                    # RAG not available despite API key - log warning and fallback
                    self.logger.warning(
                        "PINECONE_API_KEY is set but RAG adapter is not available. "
                        "Check PINECONE_ENVIRONMENT and OPENAI_API_KEY. Falling back to Google File Search.",
                        extra={"pinecone_api_key_set": bool(pinecone_api_key)}
                    )
                    if gemini_api_key:
                        retrieval_adapter = GoogleFileSearchAdapter()
                        self.logger.info("Using Google File Search adapter (fallback)")
                    else:
                        # No adapters available
                        retrieval_adapter = GoogleFileSearchAdapter()  # Will fail gracefully if not configured
                        self.logger.warning("No retrieval adapters available - Google File Search may not work")
            elif gemini_api_key:
                # GEMINI_API_KEY is set but no PINECONE_API_KEY - use Google File Search
                retrieval_adapter = GoogleFileSearchAdapter()
                self.logger.info(
                    "Using Google File Search adapter",
                    extra={"selected_by": "GEMINI_API_KEY env var (PINECONE_API_KEY not set)"}
                )
            else:
                # Neither API key is set - try RAG first (might have other config), then Google
                from .retrieval.rag_adapter import RAGRetrievalAdapter
                rag_adapter = RAGRetrievalAdapter()

                if rag_adapter.is_available():
                    retrieval_adapter = rag_adapter
                    self.logger.info(
                        "Using RAG retrieval adapter (auto-detected, no env vars set)",
                        extra={"selected_by": "auto-detection"}
                    )
                else:
                    retrieval_adapter = GoogleFileSearchAdapter()
                    self.logger.warning(
                        "No PINECONE_API_KEY or GEMINI_API_KEY set. "
                        "Trying Google File Search adapter (may not work without GEMINI_API_KEY)",
                        extra={"selected_by": "fallback"}
                    )

        self.retrieval_adapter = retrieval_adapter
        self._gemini_client = None

        # Dynamic config evaluation at service instantiation
        config_available, config = _is_config_available()

        # Initialize Gemini client for response generation
        if not GEMINI_AVAILABLE:
            self.logger.warning(
                "google-genai package not installed or not importable. "
                "Install with: pip install google-genai. "
                "If installed, ensure the service is using the correct Python environment.",
                extra={
                    "package": "google-genai",
                    "python_executable": __import__("sys").executable,
                    "python_version": __import__("sys").version
                }
            )
            self._gemini_client = None
        elif not config_available:
            self.logger.warning(
                "Gemini configuration not available",
                extra={"config_error": "Config import or validation failed"}
            )
            self._gemini_client = None
        elif not config or not config.gemini_api_key:
            self.logger.warning(
                "Gemini API key not set in configuration",
                extra={"has_config_object": config is not None}
            )
            self._gemini_client = None
        else:
            try:
                self._gemini_client = _get_gemini_client()
                self.logger.info(
                    "Assistant service initialized with Gemini client",
                    extra={
                        "retrieval_adapter": self.retrieval_adapter.get_name(),
                        "retrieval_available": self.retrieval_adapter.is_available(),
                        "model": config.gemini_model,
                        "has_file_search_store": bool(config.file_search_store_name)
                    }
                )
            except Exception as e:
                self.logger.warning(
                    f"Failed to initialize Gemini client: {e}",
                    exc_info=True,
                    extra={"error_type": type(e).__name__}
                )
                self._gemini_client = None

    async def process_message(
        self,
        message: str,
        session_id: Optional[str] = None,
        trace_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process a chat message with knowledge base grounding.

        Orchestration flow:
        1. Retrieve relevant chunks from KB
        2. Generate grounded response using Gemini
        3. Format citations from retrieved chunks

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
            # Step 1: Retrieve relevant chunks from KB
            retrieval_result = None
            citations = []

            if self.retrieval_adapter.is_available():
                try:
                    retrieval_result = await self.retrieval_adapter.retrieve(
                        query=message,
                        max_results=10
                    )
                    # Format chunks as citations (filter out corrupted chunks)
                    valid_chunks = [
                        chunk for chunk in retrieval_result.chunks
                        if chunk.snippet and len(chunk.snippet.strip()) > 10
                        and not (chunk.snippet.count('0') > len(chunk.snippet) * 0.5)  # Filter out mostly zeros
                    ]
                    citations = _format_citations(valid_chunks)
                    self.logger.debug(
                        f"Retrieved {len(retrieval_result.chunks)} chunks, {len(valid_chunks)} valid after filtering",
                        extra={"trace_id": trace_id, "query": message[:50]}
                    )
                    # Update retrieval_result with filtered chunks
                    if len(valid_chunks) < len(retrieval_result.chunks):
                        retrieval_result.chunks = valid_chunks
                except Exception as e:
                    self.logger.warning(
                        f"Retrieval failed: {e}",
                        extra={"trace_id": trace_id},
                        exc_info=True
                    )
                    # Continue without retrieval - will generate response without KB context

            # Step 2: Generate grounded response
            # If using RAG adapter, prefer LLM gateway (OpenAI/Claude) over Gemini
            # If using Google File Search, use Gemini (it has built-in File Search integration)
            use_llm_gateway = (
                isinstance(self.retrieval_adapter, RAGRetrievalAdapter)
                and retrieval_result
                and len(retrieval_result.chunks) > 0
            )

            if use_llm_gateway:
                # Use LLM gateway when RAG provides context (more flexible, can use OpenAI/Claude)
                self.logger.debug(
                    "Using LLM gateway for response generation (RAG context available)",
                    extra={"trace_id": trace_id, "chunks_count": len(retrieval_result.chunks)}
                )
                response_text = await self._fallback_to_llm_gateway(
                    message=message,
                    conversation_history=conversation_history,
                    retrieval_result=retrieval_result,
                    trace_id=trace_id
                )
            elif self._gemini_client:
                # Use Gemini when using Google File Search or when RAG has no results
                response_text = await self._generate_grounded_response(
                    message=message,
                    conversation_history=conversation_history,
                    retrieval_result=retrieval_result,
                    trace_id=trace_id
                )
            else:
                # Fallback: return error message
                response_text = (
                    "I'm sorry, but the assistant is not currently available. "
                    "Please contact support for assistance."
                )
                self.logger.warning(
                    "Gemini client not available, returning fallback message",
                    extra={"session_id": session_id, "trace_id": trace_id}
                )

            # Add assistant response to history
            conversation_history.append({
                "role": "assistant",
                "content": response_text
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
                    "citations_count": len(citations),
                    "response_length": len(response_text),
                    "retrieval_adapter": self.retrieval_adapter.get_name()
                }
            )

            return {
                "session_id": session_id,
                "text": response_text,
                "citations": citations
            }

        except Exception as exc:
            self.logger.error(
                f"Error processing assistant chat message: {exc}",
                exc_info=True,
                extra={"trace_id": trace_id, "session_id": session_id}
            )
            raise Exception(f"Failed to process message: {str(exc)}")

    async def _generate_grounded_response(
        self,
        message: str,
        conversation_history: List[Dict[str, str]],
        retrieval_result: Optional[Any],
        trace_id: Optional[str] = None
    ) -> str:
        """
        Generate grounded response using Gemini.

        Args:
            message: User message
            conversation_history: Conversation history
            retrieval_result: Optional retrieval result (for context)
            trace_id: Optional trace ID

        Returns:
            Generated response text
        """
        # Build chat history for Gemini
        chat_history = []

        # Add system instruction
        chat_history.append({
            "role": "user",
            "parts": [BEEZOPS_SYSTEM_PROMPT]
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

        # Import gemini_config at method level (needed for both File Search and fallback paths)
        try:
            from api_gateway.config import gemini_config
        except (ImportError, ValueError) as e:
            self.logger.warning(f"Gemini config not available: {e}")
            gemini_config = None

        try:
            # Use new google.genai package with File Search support
            if isinstance(self.retrieval_adapter, GoogleFileSearchAdapter) and gemini_config:

                if gemini_config.file_search_store_name:
                    # Resolve store name using the retrieval adapter's method
                    resolved_store_name = await self.retrieval_adapter.resolve_store_name(
                        gemini_config.file_search_store_name
                    )

                    # Build contents from conversation history
                    contents = []
                    for msg in chat_history[-5:]:  # Last 5 messages for context
                        role = "user" if msg["role"] == "user" else "model"
                        contents.append({
                            "role": role,
                            "parts": [{"text": msg["parts"][0]}]
                        })

                    # Add current message
                    contents.append({
                        "role": "user",
                        "parts": [{"text": message}]
                    })

                    # Use REST API directly for File Search (google.genai SDK may not support it yet)
                    # Remove 'models/' prefix if present
                    model_name = gemini_config.gemini_model.replace('models/', '') if gemini_config.gemini_model.startswith('models/') else gemini_config.gemini_model
                    import httpx

                    api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"

                    payload = {
                        "contents": contents,
                        "tools": [{
                            "file_search": {
                                "file_search_store_names": [resolved_store_name]
                            }
                        }],
                        "generation_config": {
                            "temperature": generation_config.get("temperature", 0.7),
                            "top_p": generation_config.get("top_p", 0.95),
                            "top_k": generation_config.get("top_k", 40),
                            "max_output_tokens": generation_config.get("max_output_tokens", 1000),
                        },
                        "system_instruction": {
                            "parts": [{"text": BEEZOPS_SYSTEM_PROMPT}]
                        }
                    }

                    # Retry logic with exponential backoff for rate limits
                    max_retries = 3
                    base_delay = 1.0  # Start with 1 second
                    last_error = None
                    response_data = None
                    response_obj = None

                    for attempt in range(max_retries):
                        async with httpx.AsyncClient() as http_client:
                            try:
                                response_obj = await http_client.post(
                                    f"{api_url}?key={gemini_config.gemini_api_key}",
                                    headers={"Content-Type": "application/json"},
                                    json=payload,
                                    timeout=60.0
                                )

                                if response_obj.status_code == 200:
                                    # Success - parse and break out of retry loop
                                    response_data = response_obj.json()
                                    break

                                # Handle errors
                                error_text = response_obj.text
                                error_data = None
                                error_message = error_text
                                status = ""

                                try:
                                    error_data = response_obj.json()
                                    error_obj = error_data.get("error", {})
                                    error_message = error_obj.get("message", error_text)
                                    status = error_obj.get("status", "")
                                except:
                                    pass

                                # Check if it's a rate limit error
                                is_rate_limit = response_obj.status_code == 429 or status == "RESOURCE_EXHAUSTED"

                                if is_rate_limit and attempt < max_retries - 1:
                                    # Extract retry delay if available
                                    retry_delay = None
                                    if error_data:
                                        details = error_data.get("error", {}).get("details", [])
                                        for detail in details:
                                            if detail.get("@type") == "type.googleapis.com/google.rpc.RetryInfo":
                                                retry_info = detail.get("retryDelay", "")
                                                if retry_info:
                                                    try:
                                                        retry_delay = int(float(retry_info.replace("s", "")))
                                                    except:
                                                        pass

                                    # Use provided retry delay or exponential backoff
                                    delay = retry_delay if retry_delay else (base_delay * (2 ** attempt) + random.uniform(0, 1))

                                    self.logger.warning(
                                        f"Gemini API rate limit exceeded (attempt {attempt + 1}/{max_retries}), retrying in {delay:.1f}s",
                                        extra={
                                            "retry_delay_seconds": delay,
                                            "attempt": attempt + 1,
                                            "max_retries": max_retries,
                                            "model": model_name,
                                            "trace_id": trace_id
                                        }
                                    )

                                    await asyncio.sleep(delay)
                                    last_error = None
                                    continue

                                # Non-retryable error or max retries reached
                                last_error = ValueError(f"Gemini API error: {error_message}")
                                if not is_rate_limit:
                                    # Non-rate-limit error - don't retry
                                    break

                            except httpx.TimeoutException as e:
                                last_error = ValueError(f"Gemini API timeout: {str(e)}")
                                if attempt < max_retries - 1:
                                    delay = base_delay * (2 ** attempt)
                                    self.logger.warning(
                                        f"Gemini API timeout (attempt {attempt + 1}/{max_retries}), retrying in {delay:.1f}s",
                                        extra={"attempt": attempt + 1, "trace_id": trace_id}
                                    )
                                    await asyncio.sleep(delay)
                                    continue
                                break
                            except Exception as e:
                                last_error = ValueError(f"Gemini API request failed: {str(e)}")
                                if attempt < max_retries - 1:
                                    delay = base_delay * (2 ** attempt)
                                    await asyncio.sleep(delay)
                                    continue
                                break

                    # Check if we have a successful response
                    if response_data is None:
                        # All retries exhausted or non-retryable error - fallback to LLM gateway
                        self.logger.warning(
                            f"Gemini API failed after {max_retries} attempts, falling back to LLM gateway",
                            extra={
                                "model": model_name,
                                "trace_id": trace_id,
                                "last_error": str(last_error) if last_error else "Unknown"
                            }
                        )
                        return await self._fallback_to_llm_gateway(
                            message=message,
                            conversation_history=conversation_history,
                            retrieval_result=retrieval_result,
                            trace_id=trace_id
                        )

                    # Process successful response
                    # Extract text from response
                    if "candidates" in response_data and len(response_data["candidates"]) > 0:
                        candidate = response_data["candidates"][0]
                        if "content" in candidate and "parts" in candidate["content"]:
                            parts = candidate["content"]["parts"]
                            if parts and "text" in parts[0]:
                                reply_text = parts[0]["text"].strip()
                            else:
                                reply_text = "I'm sorry, I couldn't generate a response."
                        else:
                            reply_text = "I'm sorry, I couldn't generate a response."
                    else:
                        reply_text = "I'm sorry, I couldn't generate a response."

                    return reply_text

            # Fallback: Use SDK without File Search (for non-File Search adapters or when File Search not configured)
            # Only proceed if we have Gemini client and config
            if not self._gemini_client or not gemini_config:
                # No Gemini available - fallback to LLM gateway
                self.logger.warning(
                    "Gemini client or config not available, falling back to LLM gateway",
                    extra={"trace_id": trace_id}
                )
                return await self._fallback_to_llm_gateway(
                    message=message,
                    conversation_history=conversation_history,
                    retrieval_result=retrieval_result,
                    trace_id=trace_id
                )

            # Build contents from conversation history
            contents = []
            for msg in chat_history[-5:]:  # Last 5 messages for context
                role = "user" if msg["role"] == "user" else "model"
                contents.append({
                    "role": role,
                    "parts": [{"text": msg["parts"][0]}]
                })

            # Add current message
            contents.append({
                "role": "user",
                "parts": [{"text": message}]
            })

            # Remove 'models/' prefix if present
            model_name = gemini_config.gemini_model.replace('models/', '') if gemini_config.gemini_model.startswith('models/') else gemini_config.gemini_model

            # Generate response using new SDK
            # Note: System instruction is already included in chat_history (lines 357-364)
            # but we're only taking last 5 messages, so we need to prepend it
            # Build full contents with system instruction first
            system_contents = [
                {
                    "role": "user",
                    "parts": [{"text": BEEZOPS_SYSTEM_PROMPT}]
                },
                {
                    "role": "model",
                    "parts": [{"text": "Understood. I will answer questions using only the provided knowledge base context."}]
                }
            ]

            # Combine system instruction with conversation contents
            full_contents = system_contents + contents

            # Use REST API directly to avoid SDK retry mechanism issues with threading
            # This is more reliable than using the SDK's generate_content from a thread executor
            import httpx

            api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            headers = {
                "Content-Type": "application/json",
                "x-goog-api-key": gemini_config.gemini_api_key
            }

            payload = {
                "contents": full_contents,
                "generationConfig": {
                    "temperature": generation_config.get("temperature", 0.7),
                    "topP": generation_config.get("top_p", 0.95),
                    "topK": generation_config.get("top_k", 40),
                    "maxOutputTokens": generation_config.get("max_output_tokens", 1000),
                }
            }

            # Retry logic with exponential backoff
            max_retries = 3
            base_delay = 1.0
            last_error = None

            for attempt in range(max_retries):
                async with httpx.AsyncClient(timeout=30.0) as http_client:
                    try:
                        response_obj = await http_client.post(
                            api_url,
                            headers=headers,
                            json=payload
                        )
                        response_obj.raise_for_status()
                        response_data = response_obj.json()
                        break  # Success
                    except httpx.HTTPStatusError as e:
                        if e.response.status_code == 429:  # Rate limit
                            if attempt < max_retries - 1:
                                delay = base_delay * (2 ** attempt) + random.uniform(0, 1)
                                self.logger.warning(
                                    f"Gemini API rate limit (attempt {attempt + 1}/{max_retries}), retrying in {delay:.1f}s",
                                    extra={"trace_id": trace_id}
                                )
                                await asyncio.sleep(delay)
                                last_error = e
                                continue
                        # Non-retryable error or max retries reached
                        self.logger.error(
                            f"Gemini API error: {e.response.status_code} - {e.response.text}",
                            extra={"trace_id": trace_id}
                        )
                        raise
                    except (httpx.TimeoutException, httpx.ConnectError) as e:
                        if attempt < max_retries - 1:
                            delay = base_delay * (2 ** attempt)
                            self.logger.warning(
                                f"Gemini API timeout/connection error (attempt {attempt + 1}/{max_retries}), retrying in {delay:.1f}s",
                                extra={"trace_id": trace_id}
                            )
                            await asyncio.sleep(delay)
                            last_error = e
                            continue
                        raise
                    except Exception as e:
                        self.logger.error(f"Unexpected error calling Gemini API: {e}", exc_info=True, extra={"trace_id": trace_id})
                        raise
            else:
                # All retries exhausted
                if last_error:
                    raise last_error
                raise Exception("Failed to call Gemini API after retries")

            # Parse response
            if "candidates" in response_data and len(response_data["candidates"]) > 0:
                candidate = response_data["candidates"][0]
                if "content" in candidate and "parts" in candidate["content"]:
                    parts = candidate["content"]["parts"]
                    if parts and len(parts) > 0 and "text" in parts[0]:
                        reply_text = parts[0]["text"].strip()
                    else:
                        reply_text = "I'm sorry, I couldn't generate a response."
                else:
                    reply_text = "I'm sorry, I couldn't generate a response."
            else:
                reply_text = "I'm sorry, I couldn't generate a response."

            # Create a simple response object for compatibility
            class SimpleResponse:
                def __init__(self, text):
                    self.text = text
                    self.candidates = []

            response = SimpleResponse(reply_text)

            # Extract text from response
            if hasattr(response, 'text') and response.text:
                reply_text = response.text.strip()
            elif hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                if hasattr(candidate, 'content') and hasattr(candidate.content, 'parts'):
                    parts = candidate.content.parts
                    if parts and hasattr(parts[0], 'text'):
                        reply_text = parts[0].text.strip()
                    else:
                        reply_text = "I'm sorry, I couldn't generate a response."
            else:
                reply_text = "I'm sorry, I couldn't generate a response."

            self.logger.debug(
                "Generated grounded response",
                extra={
                    "trace_id": trace_id,
                    "response_length": len(reply_text)
                }
            )

            return reply_text

        except Exception as e:
            self.logger.error(
                f"Error generating response: {e}",
                exc_info=True,
                extra={"trace_id": trace_id}
            )
            # Return error message instead of raising
            return (
                "I'm sorry, but I encountered an error while processing your question. "
                "Please try again or contact support for assistance."
            )

    async def _fallback_to_llm_gateway(
        self,
        message: str,
        conversation_history: List[Dict[str, str]],
        retrieval_result: Optional[Any] = None,
        trace_id: Optional[str] = None
    ) -> str:
        """
        Use LLM gateway for response generation (OpenAI/Claude/etc).
        Can be used as primary method when RAG provides context, or as fallback when Gemini fails.

        Args:
            message: User message
            conversation_history: Conversation history
            retrieval_result: Optional retrieval result with RAG context
            trace_id: Optional trace ID

        Returns:
            Generated response text
        """
        try:
            from ai_platform.llm_gateway.client import LLMClient, LLMExecutorRequest

            # Create LLM client
            llm_client = LLMClient()

            # Build prompt with RAG context if available
            prompt_parts = [BEEZOPS_SYSTEM_PROMPT]

            # Add RAG context if available
            if retrieval_result and retrieval_result.chunks:
                prompt_parts.append("\n## Knowledge Base Context:")
                for i, chunk in enumerate(retrieval_result.chunks[:5], 1):  # Top 5 chunks
                    prompt_parts.append(f"\n[Source {i}: {chunk.title}]")
                    prompt_parts.append(chunk.snippet[:300])  # Limit snippet length
                prompt_parts.append("\n## Instructions:")
                prompt_parts.append("Use the knowledge base context above to answer the user's question.")
                prompt_parts.append("If the context doesn't contain the answer, use your general knowledge about BeezOps.")

            # Add conversation history
            prompt_parts.append("\n## Conversation History:")
            for msg in conversation_history[-5:]:
                role_label = "User" if msg["role"] == "user" else "Assistant"
                prompt_parts.append(f"{role_label}: {msg['content']}")

            prompt_parts.append(f"\nUser: {message}")
            prompt_parts.append("Assistant:")

            request = LLMExecutorRequest(
                task_type="conversation",
                prompt="\n\n".join(prompt_parts),
                context={
                    "temperature": 0.7,
                    "max_tokens": 1000
                },
                cache_enabled=False
            )

            # Execute via LLM gateway
            result = await llm_client.execute(request)

            if result.get("success") and result.get("content"):
                response_text = result["content"].strip()
                self.logger.info(
                    "Successfully used LLM gateway fallback",
                    extra={
                        "trace_id": trace_id,
                        "provider": result.get("provider", "unknown"),
                        "model": result.get("model", "unknown")
                    }
                )
                return response_text
            else:
                error_msg = result.get("error", "Unknown LLM gateway error")
                self.logger.error(
                    f"LLM gateway fallback failed: {error_msg}",
                    extra={"trace_id": trace_id}
                )
                return (
                    "I'm sorry, but I'm experiencing technical difficulties. "
                    "Please try again in a moment or contact support for assistance."
                )

        except ImportError:
            self.logger.error(
                "LLM gateway not available for fallback",
                extra={"trace_id": trace_id},
                exc_info=True
            )
            return (
                "I'm sorry, but I'm experiencing technical difficulties. "
                "Please try again in a moment or contact support for assistance."
            )
        except Exception as e:
            self.logger.error(
                f"LLM gateway fallback error: {e}",
                extra={"trace_id": trace_id},
                exc_info=True
            )
            return (
                "I'm sorry, but I'm experiencing technical difficulties. "
                "Please try again in a moment or contact support for assistance."
            )

