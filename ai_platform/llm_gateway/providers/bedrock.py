"""AWS Bedrock provider adapter for the LLM gateway."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, List, Optional, Union

from ..provider_base import BaseLLMProvider
from ..types import LLMRequest, LLMResponse, ModelCapability, ModelSize
from ..errors import ProviderError, RateLimitError


class BedrockProvider(BaseLLMProvider):
    """Amazon Bedrock implementation using langchain-aws."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        # Bedrock relies on AWS credentials rather than a traditional API key.
        super().__init__(api_key="bedrock", config=config)
        self.name = "bedrock"

        self.capabilities = [
            ModelCapability.CHAT,
            ModelCapability.COMPLETION,
            ModelCapability.EMBEDDING,
            ModelCapability.STREAMING,
        ]

        self.models = {
            ModelSize.SMALL: "anthropic.claude-3-haiku-20240307-v1:0",
            ModelSize.MEDIUM: "anthropic.claude-3-sonnet-20240229-v1:0",
            ModelSize.LARGE: "anthropic.claude-3-opus-20240229-v1:0",
        }

        self.default_model = self.config.get(
            "default_model", "anthropic.claude-3-sonnet-20240229-v1:0"
        )
        self.embedding_model = self.config.get(
            "embedding_model", "amazon.titan-embed-text-v1"
        )
        self.region = self.config.get("region", "us-east-1")

        self._llm = None
        self._embeddings = None

    # ------------------------------------------------------------------
    # Lazy initialisation helpers

    def _aws_config(self) -> Dict[str, Any]:
        config: Dict[str, Any] = {}
        for key in ("aws_access_key_id", "aws_secret_access_key", "aws_session_token"):
            if self.config.get(key):
                config[key] = self.config[key]
        return config

    @property
    def llm(self):
        if self._llm is None:
            try:
                from langchain_aws import ChatBedrock

                self._llm = ChatBedrock(
                    model_id=self.default_model,
                    region_name=self.region,
                    **self._aws_config(),
                )
            except ImportError as exc:
                raise ImportError(
                    "langchain-aws package not installed. Install with: pip install langchain-aws"
                ) from exc
        return self._llm

    @property
    def embeddings(self):
        if self._embeddings is None:
            try:
                from langchain_aws import BedrockEmbeddings

                self._embeddings = BedrockEmbeddings(
                    model_id=self.embedding_model,
                    region_name=self.region,
                    **self._aws_config(),
                )
            except ImportError as exc:
                raise ImportError(
                    "langchain-aws package not installed. Install with: pip install langchain-aws"
                ) from exc
        return self._embeddings

    # ------------------------------------------------------------------

    async def _rate_limit(self):
        await asyncio.sleep(0.01)

    async def _complete_impl(self, request: LLMRequest) -> LLMResponse:
        start = time.time()
        import logging

        logger = logging.getLogger(__name__)
        logger.info(
            "🤖 MAKING BEDROCK API CALL",
            extra={
                "provider": self.name,
                "model": request.model or self.default_model,
                "prompt_length": len(request.prompt or ""),
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "external_service": "bedrock",
            },
        )

        await self._rate_limit()

        try:
            messages = self._prepare_messages(request)
            model_id = request.model or self.default_model

            if model_id != self.default_model:
                from langchain_aws import ChatBedrock

                llm = ChatBedrock(
                    model_id=model_id,
                    region_name=self.region,
                    **self._aws_config(),
                )
            else:
                llm = self.llm

            generation_kwargs: Dict[str, Any] = {"temperature": request.temperature}
            if request.max_tokens:
                generation_kwargs["max_tokens"] = request.max_tokens
            if request.top_p != 1.0:
                generation_kwargs["top_p"] = request.top_p
            if request.stop:
                generation_kwargs["stop_sequences"] = request.stop

            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, lambda: llm.invoke(messages, **generation_kwargs))

            content = response.content if hasattr(response, "content") else str(response)
            usage = {}
            metadata = getattr(response, "response_metadata", {}) or {}
            usage = {
                "prompt": metadata.get("input_tokens", 0),
                "completion": metadata.get("output_tokens", 0),
                "total_tokens": metadata.get("total_tokens", 0),
            }

            estimated_cost = self.estimate_cost(
                model=model_id,
                prompt_tokens=usage["prompt"],
                completion_tokens=usage["completion"],
            )

            finish = metadata.get("stop_reason", "stop")

            llm_response = LLMResponse(
                content=content,
                model=model_id,
                provider=self.name,
                usage=usage,
                response_time=time.time() - start,
                finish_reason=finish,
                metadata={"response_metadata": metadata},
                cost_usd=estimated_cost,
            )

            logger.info(
                "✅ BEDROCK API CALL COMPLETED",
                extra={
                    "provider": self.name,
                    "model": model_id,
                    "input_tokens": usage["prompt"],
                    "output_tokens": usage["completion"],
                    "total_tokens": usage["total_tokens"],
                    "estimated_cost_usd": round(estimated_cost, 6),
                    "response_time_seconds": round(llm_response.response_time, 3),
                    "finish_reason": finish,
                    "external_service": "bedrock",
                },
            )

            return llm_response
        except Exception as exc:
            logger.error(
                "❌ BEDROCK API CALL FAILED",
                extra={
                    "provider": self.name,
                    "model": request.model or self.default_model,
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                    "external_service": "bedrock",
                },
            )
            message = str(exc)
            lowered = message.lower()
            if "throttling" in lowered or "rate" in lowered:
                raise RateLimitError(f"Bedrock rate limit exceeded: {exc}") from exc
            raise ProviderError(f"Bedrock API error: {exc}") from exc

    def _prepare_messages(self, request: LLMRequest) -> List[Dict[str, str]]:
        messages: List[Dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        for message in request.messages or []:
            messages.append({"role": message.role, "content": message.content})
        if not request.messages and request.prompt:
            messages.append({"role": "user", "content": request.prompt})
        return messages

    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        import logging

        logger = logging.getLogger(__name__)
        data = text if isinstance(text, list) else [text]
        logger.info(
            "🔍 MAKING BEDROCK EMBEDDING API CALL",
            extra={
                "provider": self.name,
                "model": self.embedding_model,
                "text_count": len(data),
                "total_text_length": sum(len(t) for t in data),
                "external_service": "bedrock",
                "operation": "embedding",
            },
        )
        await self._rate_limit()

        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, lambda: self.embeddings.embed_documents(data))
        logger.info(
            "✅ BEDROCK EMBEDDING API CALL COMPLETED",
            extra={
                "provider": self.name,
                "model": self.embedding_model,
                "embeddings_count": len(result),
                "embedding_dimensions": len(result[0]) if result else 0,
                "external_service": "bedrock",
                "operation": "embedding",
            },
        )
        if isinstance(text, str):
            return result[0]
        return result

    def estimate_cost(self, *, model: Optional[str], prompt_tokens: int, completion_tokens: int) -> float:
        pricing = {
            "anthropic.claude-3-haiku-20240307-v1:0": {"input": 0.25, "output": 1.25},
            "anthropic.claude-3-sonnet-20240229-v1:0": {"input": 3.0, "output": 15.0},
            "anthropic.claude-3-opus-20240229-v1:0": {"input": 15.0, "output": 75.0},
            "amazon.titan-text-v1": {"input": 0.8, "output": 0.8},
            "amazon.titan-embed-text-v1": {"input": 0.1, "output": 0.0},
        }
        if not model:
            model = self.default_model
        matched = next((key for key in pricing if key in model), None)
        if not matched:
            return 0.0
        info = pricing[matched]
        return (prompt_tokens / 1_000_000) * info.get("input", 0.0) + (
            completion_tokens / 1_000_000
        ) * info.get("output", 0.0)
