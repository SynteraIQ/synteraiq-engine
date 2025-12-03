"""
OpenAI (GPT) LLM Provider
"""

import asyncio
import time
from typing import Dict, Any, Optional, List, Union
import json

from ..provider_base import BaseLLMProvider
from ..types import LLMRequest, LLMResponse, ModelCapability, ModelSize
from ..errors import ProviderError, RateLimitError


class OpenAIProvider(BaseLLMProvider):
    """OpenAI/GPT provider implementation"""

    def __init__(self, api_key: str, config: Optional[Dict[str, Any]] = None):
        super().__init__(api_key, config)
        self.name = "openai"

        # Set capabilities
        self.capabilities = [
            ModelCapability.CHAT,
            ModelCapability.COMPLETION,
            ModelCapability.EMBEDDING,
            ModelCapability.FUNCTION_CALLING,
            ModelCapability.VISION,
            ModelCapability.STREAMING,
        ]

        # Model mapping - using available models
        self.models = {
            ModelSize.SMALL: "gpt-3.5-turbo",           # Fast, cheap
            ModelSize.MEDIUM: "gpt-4o-mini",            # Balanced, available
            ModelSize.LARGE: "gpt-4o",                   # Best
        }

        # Default model - use gpt-4o-mini (best cost/performance balance)
        # gpt-4o-mini: 128K context, $0.15/$0.60 per 1M tokens (70% cheaper than gpt-3.5-turbo)
        self.default_model = self.config.get(
            "default_model",
            "gpt-4o-mini"
        )

        # Embedding model
        self.embedding_model = self.config.get(
            "embedding_model",
            "text-embedding-3-small"
        )

        # Initialize client (lazy loading)
        self._client = None

    @property
    def client(self):
        """Lazy load OpenAI client"""
        if self._client is None:
            try:
                from openai import AsyncOpenAI
                self._client = AsyncOpenAI(api_key=self.api_key)
            except ImportError:
                raise ImportError(
                    "openai package not installed. "
                    "Install with: pip install openai"
                )
        return self._client

    async def _rate_limit(self):
        """Simple rate limiting - can be enhanced with TokenBucket later"""
        # For now, just add a small delay to avoid hitting rate limits
        import asyncio
        await asyncio.sleep(0.01)  # 10ms delay

    async def _complete_impl(self, request: LLMRequest) -> LLMResponse:
        """Implementation of completion call for OpenAI"""
        start_time = time.time()

        import logging
        logger = logging.getLogger(__name__)

        # Log the LLM API call
        logger.info(
            "🤖 MAKING OPENAI API CALL",
            extra={
                "provider": "openai",
                "model": request.model or self.default_model,
                "prompt_length": len(request.prompt or ""),
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "api_call": True,
                "external_service": "openai"
            }
        )

        # Rate limiting (simple implementation)
        await self._rate_limit()

        try:
            # Prepare messages
            messages = self._prepare_messages(request)

            # Prepare request parameters
            params = {
                "model": request.model or self.default_model,
                "messages": messages,
                "temperature": request.temperature,
            }

            if request.max_tokens:
                params["max_tokens"] = request.max_tokens

            if request.top_p != 1.0:
                params["top_p"] = request.top_p

            if request.stop:
                params["stop"] = request.stop

            # Function calling with flexible tool usage control
            if request.functions:
                # Use new tools format (preferred over deprecated functions parameter)
                params["tools"] = [{"type": "function", "function": f} for f in request.functions]

                # Determine tool choice behavior from request.tool_choice or metadata
                tool_choice = request.tool_choice or request.metadata.get("tool_choice", "auto")

                if tool_choice == "required":
                    # Force tool usage (replaces old force_function_call=True behavior)
                    params["tool_choice"] = "required"
                elif tool_choice == "none":
                    # Disable tools for this call - allow pure natural response
                    params.pop("tools", None)
                else:
                    # Let LLM decide (default) - most flexible mode
                    params["tool_choice"] = "auto"

            # Response format (JSON mode)
            if request.response_format:
                params["response_format"] = request.response_format

            # Make API call
            response = await self.client.chat.completions.create(**params)

            # Process response
            choice = response.choices[0]
            content = choice.message.content or ""

            # Handle function calling - support both old function_call and new tool_calls format
            function_call = None
            if hasattr(choice.message, 'tool_calls') and choice.message.tool_calls:
                # New tools format - take first tool call
                from ..types import FunctionCall
                tool_call = choice.message.tool_calls[0]
                function_call = FunctionCall(
                    name=tool_call.function.name,
                    arguments=json.loads(tool_call.function.arguments)
                )
            elif hasattr(choice.message, 'function_call') and choice.message.function_call:
                # Old function_call format (backward compatibility)
                from ..types import FunctionCall
                function_call = FunctionCall(
                    name=choice.message.function_call.name,
                    arguments=json.loads(choice.message.function_call.arguments)
                )

            # Calculate cost
            estimated_cost = self.estimate_cost(
                response.usage.prompt_tokens,
                response.usage.completion_tokens,
                response.model
            )

            response_obj = LLMResponse(
                content=content,
                model=response.model,
                provider=self.name,
                usage={
                    "input_tokens": response.usage.prompt_tokens,
                    "output_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                },
                response_time=time.time() - start_time,
                finish_reason=choice.finish_reason,
                function_call=function_call,
                metadata={
                    "response_id": response.id,
                    "created": response.created,
                }
            )

            # Log the successful API response
            logger.info(
                "✅ OPENAI API CALL COMPLETED",
                extra={
                    "provider": "openai",
                    "model": response.model,
                    "input_tokens": response.usage.prompt_tokens,
                    "output_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                    "estimated_cost_usd": round(estimated_cost, 6),
                    "response_time_seconds": round(time.time() - start_time, 3),
                    "finish_reason": choice.finish_reason,
                    "response_id": response.id,
                    "api_call": True,
                    "external_service": "openai"
                }
            )

            return response_obj

        except Exception as e:
            # Log the error
            logger.error(
                "❌ OPENAI API CALL FAILED",
                extra={
                    "provider": "openai",
                    "model": request.model or self.default_model,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "api_call": True,
                    "external_service": "openai"
                }
            )

            if "rate_limit" in str(e).lower():
                raise RateLimitError(f"OpenAI rate limit exceeded: {e}")
            raise ProviderError(f"OpenAI API error: {e}")

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Public interface for completion - calls the implementation"""
        return await self._complete_impl(request)

    async def _stream_impl(self, request: LLMRequest):
        """Implementation of streaming completion for OpenAI"""
        import logging
        logger = logging.getLogger(__name__)

        logger.info(
            "🌊 MAKING OPENAI STREAMING API CALL",
            extra={
                "provider": "openai",
                "model": request.model or self.default_model,
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "api_call": True,
                "external_service": "openai"
            }
        )

        # Rate limiting
        await self._rate_limit()

        try:
            # Prepare messages
            messages = self._prepare_messages(request)

            # Prepare request parameters
            params = {
                "model": request.model or self.default_model,
                "messages": messages,
                "temperature": request.temperature,
                "stream": True,  # Enable streaming
            }

            if request.max_tokens:
                params["max_tokens"] = request.max_tokens

            if request.top_p != 1.0:
                params["top_p"] = request.top_p

            if request.stop:
                params["stop"] = request.stop

            # Response format (JSON mode)
            if request.response_format:
                params["response_format"] = request.response_format

            # Make streaming API call
            stream = await self.client.chat.completions.create(**params)

            # Stream the response
            async for chunk in stream:
                if chunk.choices and len(chunk.choices) > 0:
                    delta = chunk.choices[0].delta
                    if delta.content:
                        yield delta.content

            logger.info(
                "✅ OPENAI STREAMING API CALL COMPLETED",
                extra={
                    "provider": "openai",
                    "model": request.model or self.default_model,
                    "api_call": True,
                    "external_service": "openai"
                }
            )

        except Exception as e:
            logger.error(
                "❌ OPENAI STREAMING API CALL FAILED",
                extra={
                    "provider": "openai",
                    "model": request.model or self.default_model,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "api_call": True,
                    "external_service": "openai"
                }
            )

            if "rate_limit" in str(e).lower():
                raise RateLimitError(f"OpenAI rate limit exceeded: {e}")
            raise ProviderError(f"OpenAI streaming API error: {e}")

    def _prepare_messages(self, request: LLMRequest) -> List[Dict[str, str]]:
        """Prepare messages for OpenAI API"""
        messages = []

        # Handle system prompt
        if request.system_prompt:
            messages.append({
                "role": "system",
                "content": request.system_prompt
            })

        # Convert messages
        if request.messages:
            for msg in request.messages:
                messages.append({
                    "role": msg.role,
                    "content": msg.content
                })
        elif request.prompt:
            messages.append({
                "role": "user",
                "content": request.prompt
            })

        return messages

    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        """Generate embeddings using OpenAI"""
        import logging
        logger = logging.getLogger(__name__)

        # Log the embedding API call
        text_list = text if isinstance(text, list) else [text]
        logger.info(
            "🔍 MAKING OPENAI EMBEDDING API CALL",
            extra={
                "provider": "openai",
                "model": self.embedding_model,
                "text_count": len(text_list),
                "total_text_length": sum(len(t) for t in text_list),
                "api_call": True,
                "external_service": "openai",
                "operation": "embedding"
            }
        )

        await self._rate_limit()

        try:
            # Handle single text
            if isinstance(text, str):
                text = [text]
                single = True
            else:
                single = False

            # Make API call
            response = await self.client.embeddings.create(
                model=self.embedding_model,
                input=text
            )

            # Extract embeddings
            embeddings = [item.embedding for item in response.data]

            # Log successful response
            logger.info(
                "✅ OPENAI EMBEDDING API CALL COMPLETED",
                extra={
                    "provider": "openai",
                    "model": self.embedding_model,
                    "embeddings_count": len(embeddings),
                    "embedding_dimensions": len(embeddings[0]) if embeddings else 0,
                    "api_call": True,
                    "external_service": "openai",
                    "operation": "embedding"
                }
            )

            # Return single or list
            return embeddings[0] if single else embeddings

        except Exception as e:
            # Log the error
            logger.error(
                "❌ OPENAI EMBEDDING API CALL FAILED",
                extra={
                    "provider": "openai",
                    "model": self.embedding_model,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "api_call": True,
                    "external_service": "openai",
                    "operation": "embedding"
                }
            )
            raise ProviderError(f"OpenAI embedding error: {e}")

    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str = None) -> float:
        """Estimate cost for OpenAI models (as of January 2025)"""
        model = model or self.default_model

        # Pricing per 1M tokens (as of January 2025)
        # Source: https://openai.com/api/pricing/
        pricing = {
            # Legacy models
            "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
            "gpt-4": {"input": 30.0, "output": 60.0},
            "gpt-4-turbo": {"input": 10.0, "output": 30.0},

            # Current generation (GPT-4o family) - Recommended
            "gpt-4o": {"input": 2.50, "output": 10.0},        # Latest, most capable
            "gpt-4o-mini": {"input": 0.15, "output": 0.60},   # Best cost/performance (Default)

            # Batch pricing (50% discount if using batch API)
            "gpt-4o-batch": {"input": 1.25, "output": 5.0},
            "gpt-4o-mini-batch": {"input": 0.075, "output": 0.30},
        }

        # Find matching model
        model_key = None
        for key in pricing:
            if key in model:
                model_key = key
                break

        if model_key:
            input_cost = (input_tokens / 1_000_000) * pricing[model_key]["input"]
            output_cost = (output_tokens / 1_000_000) * pricing[model_key]["output"]
            return input_cost + output_cost

        return 0.0
