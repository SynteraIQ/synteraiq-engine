"""
OpenAI (GPT) LLM Provider
"""

import asyncio
import time
from typing import Dict, Any, Optional, List, Union
import json

from ..base import (
    BaseLLMProvider,
    LLMRequest,
    LLMResponse,
    ModelCapability,
    ModelSize,
    ProviderError,
    RateLimitError,
)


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
        
        # Model mapping
        self.models = {
            ModelSize.SMALL: "gpt-3.5-turbo",           # Fast, cheap
            ModelSize.MEDIUM: "gpt-4-turbo-preview",     # Balanced
            ModelSize.LARGE: "gpt-4-turbo-preview",      # Best (same as medium for now)
        }
        
        # Default model
        self.default_model = self.config.get(
            "default_model", 
            self.models[ModelSize.MEDIUM]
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
    
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Generate completion using OpenAI"""
        start_time = time.time()
        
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
            }
            
            if request.max_tokens:
                params["max_tokens"] = request.max_tokens
            
            if request.top_p != 1.0:
                params["top_p"] = request.top_p
            
            if request.stop:
                params["stop"] = request.stop
            
            # Function calling
            if request.functions:
                params["functions"] = request.functions
                params["function_call"] = "auto"
            
            # Response format (JSON mode)
            if request.response_format:
                params["response_format"] = request.response_format
            
            # Make API call
            response = await self.client.chat.completions.create(**params)
            
            # Process response
            choice = response.choices[0]
            content = choice.message.content or ""
            
            # Handle function calling
            function_call = None
            if choice.message.function_call:
                function_call = {
                    "name": choice.message.function_call.name,
                    "arguments": json.loads(choice.message.function_call.arguments)
                }
            
            return LLMResponse(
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
            
        except Exception as e:
            if "rate_limit" in str(e).lower():
                raise RateLimitError(f"OpenAI rate limit exceeded: {e}")
            raise ProviderError(f"OpenAI API error: {e}")
    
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
            
            # Return single or list
            return embeddings[0] if single else embeddings
            
        except Exception as e:
            raise ProviderError(f"OpenAI embedding error: {e}")
    
    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str = None) -> float:
        """Estimate cost for OpenAI models (as of March 2024)"""
        model = model or self.default_model
        
        # Pricing per 1M tokens (approximate)
        pricing = {
            "gpt-3.5-turbo": {"input": 0.5, "output": 1.5},
            "gpt-4": {"input": 30.0, "output": 60.0},
            "gpt-4-turbo-preview": {"input": 10.0, "output": 30.0},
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