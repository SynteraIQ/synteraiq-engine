"""
Claude (Anthropic) LLM Provider
"""

import asyncio
import time
from typing import Dict, Any, Optional, List, Union

from ..provider_base import BaseLLMProvider
from ..types import LLMRequest, LLMResponse, ModelCapability, ModelSize
from ..errors import ProviderError, RateLimitError


class ClaudeProvider(BaseLLMProvider):
    """Claude/Anthropic provider implementation"""
    
    def __init__(self, api_key: str, config: Optional[Dict[str, Any]] = None):
        super().__init__(api_key, config)
        self.name = "claude"
        
        # Set capabilities
        self.capabilities = [
            ModelCapability.CHAT,
            ModelCapability.COMPLETION,
            ModelCapability.VISION,
            ModelCapability.STREAMING,
        ]
        
        # Model mapping
        self.models = {
            ModelSize.SMALL: "claude-3-haiku-20240307",    # Fastest, cheapest
            ModelSize.MEDIUM: "claude-3-sonnet-20240229",   # Balanced
            ModelSize.LARGE: "claude-3-opus-20240229",      # Best quality
        }
        
        # Default model
        self.default_model = self.config.get(
            "default_model", 
            self.models[ModelSize.MEDIUM]
        )
        
        # Initialize client (lazy loading)
        self._client = None
        
    @property
    def client(self):
        """Lazy load Anthropic client"""
        if self._client is None:
            try:
                from anthropic import AsyncAnthropic
                self._client = AsyncAnthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError(
                    "anthropic package not installed. "
                    "Install with: pip install anthropic"
                )
        return self._client
    
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Generate completion using Claude"""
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
                "max_tokens": request.max_tokens or 1000,
                "temperature": request.temperature,
            }
            
            if request.top_p != 1.0:
                params["top_p"] = request.top_p
            
            if request.stop:
                params["stop_sequences"] = request.stop
            
            # Make API call
            response = await self.client.messages.create(**params)
            
            # Process response
            content = response.content[0].text if response.content else ""
            
            return LLMResponse(
                content=content,
                model=response.model,
                provider=self.name,
                usage={
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
                },
                response_time=time.time() - start_time,
                finish_reason=response.stop_reason,
                metadata={
                    "message_id": response.id,
                    "stop_sequence": response.stop_sequence,
                }
            )
            
        except Exception as e:
            if "rate_limit" in str(e).lower():
                raise RateLimitError(f"Claude rate limit exceeded: {e}")
            raise ProviderError(f"Claude API error: {e}")
    
    def _prepare_messages(self, request: LLMRequest) -> List[Dict[str, str]]:
        """Prepare messages for Claude API"""
        messages = []
        
        # Handle system prompt
        system_prompt = None
        if request.system_prompt:
            system_prompt = request.system_prompt
        
        # Convert messages
        if request.messages:
            for msg in request.messages:
                if msg.role == "system":
                    # Claude handles system differently
                    system_prompt = msg.content
                else:
                    messages.append({
                        "role": msg.role,
                        "content": msg.content
                    })
        elif request.prompt:
            messages.append({
                "role": "user",
                "content": request.prompt
            })
        
        # Add system prompt to first user message if needed
        if system_prompt and messages:
            if messages[0]["role"] == "user":
                messages[0]["content"] = f"{system_prompt}\n\n{messages[0]['content']}"
        
        return messages
    
    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        """Claude doesn't provide embeddings directly"""
        raise NotImplementedError(
            "Claude does not provide embedding API. "
            "Use OpenAI or a dedicated embedding service."
        )
    
    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str = None) -> float:
        """Estimate cost for Claude models (as of March 2024)"""
        model = model or self.default_model
        
        # Pricing per 1M tokens (approximate)
        pricing = {
            "claude-3-haiku-20240307": {"input": 0.25, "output": 1.25},
            "claude-3-sonnet-20240229": {"input": 3.0, "output": 15.0},
            "claude-3-opus-20240229": {"input": 15.0, "output": 75.0},
        }
        
        if model in pricing:
            input_cost = (input_tokens / 1_000_000) * pricing[model]["input"]
            output_cost = (output_tokens / 1_000_000) * pricing[model]["output"]
            return input_cost + output_cost
        
        return 0.0