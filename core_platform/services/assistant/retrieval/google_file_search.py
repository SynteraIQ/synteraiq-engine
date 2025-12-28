"""
Google File Search Retrieval Adapter

Implements RetrievalAdapter using Gemini File Search tool.
Uses the new google.genai package which supports File Search.
"""

import logging
import asyncio
from typing import List, Optional, Dict, Any, Tuple

# Initialize logger early so it can be used in import blocks
logger = logging.getLogger(__name__)

try:
    import google.genai as genai
    GEMINI_AVAILABLE = True
except ImportError as e:
    GEMINI_AVAILABLE = False
    logger.debug(f"google-genai package not available: {e}")

from .base import RetrievalAdapter, RetrievalResult, RetrievalChunk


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


class GoogleFileSearchAdapter(RetrievalAdapter):
    """
    Retrieval adapter using Google Gemini File Search tool.

    Uses the File Search store configured via FILE_SEARCH_STORE_NAME
    to retrieve relevant chunks from uploaded documents.
    """

    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        self._gemini_client = None
        self._api_key = None
        self._model_name = None
        self._file_search_store_name = None

        # Dynamic config evaluation at adapter instantiation
        config_available, config = _is_config_available()

        if not GEMINI_AVAILABLE:
            self.logger.warning(
                "google-genai package not installed or not importable. "
                "Install with: pip install google-genai. "
                "If installed, ensure the service is using the correct Python environment.",
                extra={
                    "package": "google-genai",
                    "adapter": "GoogleFileSearchAdapter",
                    "python_executable": __import__("sys").executable,
                    "python_version": __import__("sys").version
                }
            )
            self._gemini_client = None
        elif not config_available:
            self.logger.warning(
                "Gemini configuration not available",
                extra={"config_error": "Config import or validation failed", "adapter": "GoogleFileSearchAdapter"}
            )
            self._gemini_client = None
        elif not config or not config.gemini_api_key:
            self.logger.warning(
                "Gemini API key not set in configuration",
                extra={"has_config_object": config is not None, "adapter": "GoogleFileSearchAdapter"}
            )
            self._gemini_client = None
        else:
            # Set file search store name if available
            self._file_search_store_name = config.file_search_store_name if hasattr(config, 'file_search_store_name') else None

            try:
                self._initialize_client(config)
            except Exception as e:
                self.logger.warning(
                    f"Failed to initialize Gemini client: {e}",
                    exc_info=True,
                    extra={"error_type": type(e).__name__, "adapter": "GoogleFileSearchAdapter"}
                )
                self._gemini_client = None

    def _initialize_client(self, config):
        """Initialize Gemini client and API key."""
        if not GEMINI_AVAILABLE:
            raise ImportError("google-genai package not installed")

        if not config or not config.gemini_api_key:
            raise ValueError("Gemini configuration not available")

        self._api_key = config.gemini_api_key
        self._model_name = config.gemini_model

        # New google.genai package uses Client
        self._gemini_client = genai.Client(api_key=self._api_key)

        self.logger.info(
            "Google File Search adapter initialized",
            extra={
                "model": self._model_name,
                "has_file_search_store": bool(self._file_search_store_name)
            }
        )

    async def resolve_store_name(self, store_name: str) -> str:
        """
        Resolve File Search Store name to the format expected by the API.

        The API expects the full resource name:
        projects/{project}/locations/{location}/fileSearchStores/{store_id}

        For API key authentication, we need to construct this format.
        The default location is usually 'global' and project might be implicit.

        Args:
            store_name: Store name from config (could be full resource name, display name, or store ID)

        Returns:
            Resolved store name in the correct format
        """
        # If it's already a full resource name, use it as-is
        if store_name.startswith("projects/") and "/fileSearchStores/" in store_name:
            self.logger.debug(f"Using full resource name as-is: {store_name}")
            return store_name

        # If it contains fileSearchStores, it might be a partial resource name
        if "/fileSearchStores/" in store_name:
            self.logger.debug(f"Using partial resource name as-is: {store_name}")
            return store_name

        # Try to get the full store name via REST API
        # The correct format is: fileSearchStores/{store_id}
        if self._api_key:
            try:
                import httpx
                async with httpx.AsyncClient() as client:
                    # First, try to list all stores to find a match
                    list_response = await client.get(
                        f"https://generativelanguage.googleapis.com/v1beta/fileSearchStores?key={self._api_key}",
                        headers={"Content-Type": "application/json"},
                        timeout=10.0
                    )
                    if list_response.status_code == 200:
                        data = list_response.json()
                        stores = data.get("fileSearchStores", [])
                        for store in stores:
                            store_name_full = store.get("name", "")
                            store_display = store.get("displayName", "")
                            store_id = store_name_full.replace("fileSearchStores/", "") if store_name_full.startswith("fileSearchStores/") else ""

                            # Match by full name, display name, or store ID
                            if (store_name == store_name_full or
                                store_name == store_display or
                                store_name == store_id or
                                store_name_full.endswith(f"/{store_name}")):
                                self.logger.info(
                                    f"Resolved store name from '{store_name}' to '{store_name_full}' via REST API"
                                )
                                return store_name_full

                    # If not found in list, try direct access
                    # Extract store ID if it's in fileSearchStores/{id} format
                    store_id = store_name.replace("fileSearchStores/", "") if store_name.startswith("fileSearchStores/") else store_name
                    response = await client.get(
                        f"https://generativelanguage.googleapis.com/v1beta/fileSearchStores/{store_id}?key={self._api_key}",
                        headers={"Content-Type": "application/json"},
                        timeout=10.0
                    )
                    if response.status_code == 200:
                        data = response.json()
                        if "name" in data:
                            full_name = data["name"]
                            self.logger.info(
                                f"Resolved store name from '{store_name}' to '{full_name}' via REST API"
                            )
                            return full_name
                    elif response.status_code == 403:
                        # Store doesn't exist or we don't have permission
                        self.logger.warning(
                            f"Store '{store_name}' does not exist or access denied (403). "
                            f"Please create the store first using the bootstrap script or update FILE_SEARCH_STORE_NAME in .env"
                        )
            except Exception as e:
                self.logger.debug(f"Could not resolve store name via REST API: {e}")

        # Construct the resource name in the correct format
        # Format: fileSearchStores/{store_id}
        # If store_name is already in this format, use it as-is
        if store_name.startswith("fileSearchStores/"):
            self.logger.debug(f"Store name already in correct format: {store_name}")
            return store_name

        # Otherwise, construct it
        constructed_name = f"fileSearchStores/{store_name}"
        self.logger.debug(
            f"Constructing store name as: '{constructed_name}'"
        )
        return constructed_name

    async def retrieve(
        self,
        query: str,
        max_results: int = 10,
        **kwargs
    ) -> RetrievalResult:
        """
        Retrieve chunks using Gemini File Search.

        Note: Gemini File Search is integrated into the generate_content call,
        so we use a dummy generation call to trigger retrieval and extract
        grounding metadata.

        Args:
            query: Search query
            max_results: Maximum number of chunks to return (not directly used by Gemini)
            **kwargs: Additional parameters (ignored for now)

        Returns:
            RetrievalResult with chunks extracted from grounding metadata
        """
        if not self.is_available():
            raise RuntimeError("Google File Search adapter is not available")

        try:
            # Use REST API directly for File Search (google.genai SDK may not support it yet)
            # Remove 'models/' prefix if present
            model_name = self._model_name.replace('models/', '') if self._model_name.startswith('models/') else self._model_name
            import httpx

            api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"

            # Resolve store name to ensure correct format
            resolved_store_name = await self.resolve_store_name(self._file_search_store_name)

            payload = {
                "contents": [{
                    "role": "user",
                    "parts": [{"text": query}]
                }],
                "tools": [{
                    "file_search": {
                        "file_search_store_names": [resolved_store_name]
                    }
                }],
                "generation_config": {
                    "temperature": 0.1,
                    "max_output_tokens": 100  # Minimal response, we just want grounding
                }
            }

            async with httpx.AsyncClient() as http_client:
                response_obj = await http_client.post(
                    f"{api_url}?key={self._api_key}",
                    headers={"Content-Type": "application/json"},
                    json=payload,
                    timeout=30.0
                )

                if response_obj.status_code != 200:
                    error_text = response_obj.text
                    self.logger.error(
                        f"Gemini API error: {response_obj.status_code} - {error_text}",
                        extra={
                            "status_code": response_obj.status_code,
                            "store_name": resolved_store_name,
                            "model": model_name
                        }
                    )
                    # Try to parse error message
                    try:
                        error_data = response_obj.json()
                        error_obj = error_data.get("error", {})
                        error_message = error_obj.get("message", error_text)
                        status = error_obj.get("status", "")

                        # Handle rate limit errors (429) gracefully
                        if response_obj.status_code == 429 or status == "RESOURCE_EXHAUSTED":
                            # Extract retry delay if available
                            retry_delay = None
                            details = error_obj.get("details", [])
                            for detail in details:
                                if detail.get("@type") == "type.googleapis.com/google.rpc.RetryInfo":
                                    retry_info = detail.get("retryDelay", "")
                                    if retry_info:
                                        try:
                                            retry_delay = int(float(retry_info.replace("s", "")))
                                        except:
                                            pass

                            self.logger.warning(
                                f"Gemini API rate limit exceeded for retrieval",
                                extra={
                                    "retry_delay_seconds": retry_delay,
                                    "store_name": resolved_store_name
                                }
                            )

                            # Return empty result instead of raising error
                            # This allows the service to continue without retrieval
                            return RetrievalResult(
                                chunks=[],
                                total_count=0,
                                query=query
                            )

                        # Provide helpful message if store doesn't exist
                        if "does not exist" in error_message or "permission" in error_message.lower():
                            error_message += (
                                f"\n\nStore '{resolved_store_name}' may not exist. "
                                f"Please run the bootstrap script to create a store or update FILE_SEARCH_STORE_NAME in .env"
                            )

                        raise ValueError(f"Gemini API error: {error_message}")
                    except ValueError:
                        raise
                    except:
                        raise ValueError(f"Gemini API error: {response_obj.status_code} - {error_text}")

                response_data = response_obj.json()

                # Convert to response-like object for extraction
                class ResponseWrapper:
                    def __init__(self, data):
                        self.data = data
                        self.candidates = data.get("candidates", [])

                response = ResponseWrapper(response_data)

            # Extract chunks from grounding metadata
            chunks = self._extract_chunks_from_response(response)

            return RetrievalResult(
                chunks=chunks[:max_results],
                total_count=len(chunks),
                query=query
            )

        except Exception as e:
            self.logger.error(f"Error retrieving chunks: {e}", exc_info=True)
            raise RuntimeError(f"Retrieval failed: {str(e)}")

    def _extract_chunks_from_rest_response(self, response_data: Dict[str, Any]) -> List[RetrievalChunk]:
        """
        Extract RetrievalChunk objects from Gemini REST API response.

        Args:
            response_data: JSON response from Gemini REST API

        Returns:
            List of RetrievalChunk objects
        """
        chunks = []

        try:
            # Extract grounding_metadata from candidates
            candidates = response_data.get("candidates", [])
            for candidate in candidates:
                grounding_metadata = candidate.get("grounding_metadata")
                if not grounding_metadata:
                    continue

                grounding_chunks = grounding_metadata.get("grounding_chunks", [])
                for chunk_data in grounding_chunks:
                    title = 'Unknown'
                    snippet = ''
                    source = 'Unknown'

                    # Extract title
                    if "title" in chunk_data:
                        title = chunk_data["title"]
                    elif "file" in chunk_data:
                        file_data = chunk_data["file"]
                        if "display_name" in file_data:
                            title = file_data["display_name"]
                        elif "uri" in file_data:
                            uri = file_data["uri"]
                            title = uri.split('/')[-1] if '/' in uri else uri

                    # Extract snippet
                    if "text" in chunk_data:
                        snippet = chunk_data["text"][:500] if len(chunk_data["text"]) > 500 else chunk_data["text"]
                    elif "content" in chunk_data:
                        snippet = chunk_data["content"][:500] if len(chunk_data["content"]) > 500 else chunk_data["content"]

                    # Extract source
                    if "file" in chunk_data and "uri" in chunk_data["file"]:
                        source = chunk_data["file"]["uri"]
                    elif "source" in chunk_data:
                        if isinstance(chunk_data["source"], dict):
                            source = chunk_data["source"].get("uri", "Unknown")
                        else:
                            source = str(chunk_data["source"])

                    # Extract score
                    score = chunk_data.get("score")
                    if score is not None:
                        try:
                            score = float(score)
                        except (ValueError, TypeError):
                            score = None

                    # Extract metadata
                    metadata = {}
                    if "file" in chunk_data:
                        file_data = chunk_data["file"]
                        if "mime_type" in file_data:
                            metadata["mime_type"] = file_data["mime_type"]
                        if "display_name" in file_data:
                            metadata["display_name"] = file_data["display_name"]

                    retrieval_chunk = RetrievalChunk(
                        title=title,
                        snippet=snippet,
                        source=source,
                        score=score,
                        metadata=metadata if metadata else None
                    )
                    chunks.append(retrieval_chunk)

        except Exception as e:
            self.logger.warning(f"Error extracting chunks from REST response: {e}", exc_info=True)

        return chunks

    def _extract_chunks_from_response(self, response) -> List[RetrievalChunk]:
        """
        Extract RetrievalChunk objects from Gemini response grounding metadata.

        Args:
            response: Gemini API response object (new google.genai format)

        Returns:
            List of RetrievalChunk objects
        """
        chunks = []

        try:
            # New google.genai package: Check grounding_metadata on candidates
            if hasattr(response, 'candidates') and response.candidates:
                for candidate in response.candidates:
                    # Check for grounding_metadata in candidate
                    if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                        grounding_metadata = candidate.grounding_metadata

                        # Get grounding_chunks
                        grounding_chunks = None
                        if hasattr(grounding_metadata, 'grounding_chunks'):
                            grounding_chunks = grounding_metadata.grounding_chunks
                        elif hasattr(grounding_metadata, 'chunks'):
                            grounding_chunks = grounding_metadata.chunks

                        if grounding_chunks:
                            for chunk in grounding_chunks:
                                title = 'Unknown'
                                snippet = ''
                                source = 'Unknown'

                                # Extract title
                                if hasattr(chunk, 'title'):
                                    title = chunk.title
                                elif hasattr(chunk, 'file') and hasattr(chunk.file, 'display_name'):
                                    title = chunk.file.display_name
                                elif hasattr(chunk, 'file') and hasattr(chunk.file, 'uri'):
                                    uri = chunk.file.uri
                                    title = uri.split('/')[-1] if '/' in uri else uri

                                # Extract snippet
                                if hasattr(chunk, 'text'):
                                    snippet = chunk.text[:500] if len(chunk.text) > 500 else chunk.text
                                elif hasattr(chunk, 'content'):
                                    snippet = chunk.content[:500] if len(chunk.content) > 500 else chunk.content

                                # Extract source
                                if hasattr(chunk, 'file') and hasattr(chunk.file, 'uri'):
                                    source = chunk.file.uri
                                elif hasattr(chunk, 'source') and isinstance(chunk.source, dict):
                                    source = chunk.source.get('uri', 'Unknown')
                                elif hasattr(chunk, 'source'):
                                    source = str(chunk.source)

                                # Extract score if available
                                score = None
                                if hasattr(chunk, 'score'):
                                    try:
                                        score = float(chunk.score)
                                    except (ValueError, TypeError):
                                        score = None

                                # Extract metadata
                                metadata = {}
                                if hasattr(chunk, 'file'):
                                    if hasattr(chunk.file, 'mime_type'):
                                        metadata['mime_type'] = chunk.file.mime_type
                                    if hasattr(chunk.file, 'display_name'):
                                        metadata['display_name'] = chunk.file.display_name

                                retrieval_chunk = RetrievalChunk(
                                    title=title,
                                    snippet=snippet,
                                    source=source,
                                    score=score,
                                    metadata=metadata if metadata else None
                                )
                                chunks.append(retrieval_chunk)

        except Exception as e:
            self.logger.warning(f"Error extracting chunks from response: {e}", exc_info=True)

        return chunks

    def is_available(self) -> bool:
        """Check if Google File Search is available."""
        # Dynamic check - don't rely on module-level flags
        config_available, config = _is_config_available()
        has_store = (
            config_available and
            config and
            hasattr(config, 'file_search_store_name') and
            config.file_search_store_name is not None
        )

        return (
            GEMINI_AVAILABLE and
            config_available and
            self._gemini_client is not None and
            has_store
        )

    def get_name(self) -> str:
        """Get adapter name."""
        return "google_file_search"

