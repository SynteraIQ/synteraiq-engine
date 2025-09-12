"""
AWS Bedrock LLM Provider using LangChain AWS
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


class BedrockProvider(BaseLLMProvider):
    """AWS Bedrock provider implementation using LangChain AWS"""
    
    def __init__(self, api_key: str = None, config: Optional[Dict[str, Any]] = None):
        # For Bedrock, we don't use api_key but AWS credentials
        super().__init__(api_key or "bedrock", config)
        self.name = "bedrock"
        
        # Set capabilities
        self.capabilities = [
            ModelCapability.CHAT,
            ModelCapability.COMPLETION,
            ModelCapability.EMBEDDING,
            ModelCapability.STREAMING,
        ]
        
        # Model mapping - using available Bedrock models
        self.models = {
            ModelSize.SMALL: "anthropic.claude-3-haiku-20240307-v1:0",     # Fast, cheap
            ModelSize.MEDIUM: "anthropic.claude-3-sonnet-20240229-v1:0",   # Balanced
            ModelSize.LARGE: "anthropic.claude-3-opus-20240229-v1:0",      # Best quality
        }
        
        # Default model
        self.default_model = self.config.get(
            "default_model", 
            "anthropic.claude-3-sonnet-20240229-v1:0"
        )
        
        # Embedding model
        self.embedding_model = self.config.get(
            "embedding_model",
            "amazon.titan-embed-text-v1"
        )
        
        # AWS region
        self.region = self.config.get("region", "us-east-1")
        
        # Initialize LangChain clients (lazy loading)
        self._llm = None
        self._embeddings = None
    
    @property
    def llm(self):
        """Lazy load LangChain Bedrock LLM"""
        if self._llm is None:
            try:
                from langchain_aws import ChatBedrock
                
                # Configure AWS credentials
                aws_config = {}
                if self.config.get('aws_access_key_id'):
                    aws_config['aws_access_key_id'] = self.config['aws_access_key_id']
                if self.config.get('aws_secret_access_key'):
                    aws_config['aws_secret_access_key'] = self.config['aws_secret_access_key']
                if self.config.get('aws_session_token'):
                    aws_config['aws_session_token'] = self.config['aws_session_token']
                
                self._llm = ChatBedrock(
                    model_id=self.default_model,
                    region_name=self.region,
                    **aws_config
                )
            except ImportError:
                raise ImportError(
                    "langchain-aws package not installed. "
                    "Install with: pip install langchain-aws"
                )
        return self._llm
    
    @property
    def embeddings(self):
        """Lazy load LangChain Bedrock Embeddings"""
        if self._embeddings is None:
            try:
                from langchain_aws import BedrockEmbeddings
                
                # Configure AWS credentials
                aws_config = {}
                if self.config.get('aws_access_key_id'):
                    aws_config['aws_access_key_id'] = self.config['aws_access_key_id']
                if self.config.get('aws_secret_access_key'):
                    aws_config['aws_secret_access_key'] = self.config['aws_secret_access_key']
                if self.config.get('aws_session_token'):
                    aws_config['aws_session_token'] = self.config['aws_session_token']
                
                self._embeddings = BedrockEmbeddings(
                    model_id=self.embedding_model,
                    region_name=self.region,
                    **aws_config
                )
            except ImportError:
                raise ImportError(
                    "langchain-aws package not installed. "
                    "Install with: pip install langchain-aws"
                )
        return self._embeddings
    
    async def _rate_limit(self):
        """Simple rate limiting - can be enhanced with TokenBucket later"""
        # For now, just add a small delay to avoid hitting rate limits
        import asyncio
        await asyncio.sleep(0.01)  # 10ms delay
    
    async def _complete_impl(self, request: LLMRequest) -> LLMResponse:
        """Implementation of completion call for Bedrock using LangChain"""
        start_time = time.time()
        
        import logging
        logger = logging.getLogger(__name__)
        
        # Log the LLM API call
        logger.info(
            "🤖 MAKING BEDROCK API CALL (LangChain)",
            extra={
                "provider": "bedrock",
                "model": request.model or self.default_model,
                "prompt_length": len(request.prompt or ""),
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "api_call": True,
                "external_service": "bedrock"
            }
        )
        
        # Rate limiting (simple implementation)
        await self._rate_limit()
        
        try:
            # Prepare messages for LangChain
            messages = self._prepare_langchain_messages(request)
            
            # Get the model ID
            model_id = request.model or self.default_model
            
            # Update the LLM model if different from default
            if model_id != self.default_model:
                from langchain_aws import ChatBedrock
                
                # Configure AWS credentials
                aws_config = {}
                if self.config.get('aws_access_key_id'):
                    aws_config['aws_access_key_id'] = self.config['aws_access_key_id']
                if self.config.get('aws_secret_access_key'):
                    aws_config['aws_secret_access_key'] = self.config['aws_secret_access_key']
                if self.config.get('aws_session_token'):
                    aws_config['aws_session_token'] = self.config['aws_session_token']
                
                llm = ChatBedrock(
                    model_id=model_id,
                    region_name=self.region,
                    **aws_config
                )
            else:
                llm = self.llm
            
            # Prepare generation parameters
            generation_kwargs = {
                "temperature": request.temperature,
            }
            
            if request.max_tokens:
                generation_kwargs["max_tokens"] = request.max_tokens
            
            if request.top_p != 1.0:
                generation_kwargs["top_p"] = request.top_p
            
            if request.stop:
                generation_kwargs["stop_sequences"] = request.stop
            
            # Make the API call using LangChain
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: llm.invoke(messages, **generation_kwargs)
            )
            
            # Extract content and metadata
            content = response.content if hasattr(response, 'content') else str(response)
            
            # Get usage information if available
            usage = {}
            if hasattr(response, 'response_metadata'):
                metadata = response.response_metadata
                usage = {
                    "input_tokens": metadata.get('input_tokens', 0),
                    "output_tokens": metadata.get('output_tokens', 0),
                    "total_tokens": metadata.get('total_tokens', 0),
                }
            
            # Calculate cost
            estimated_cost = self.estimate_cost(
                usage.get('input_tokens', 0),
                usage.get('output_tokens', 0),
                model_id
            )
            
            # Get finish reason
            finish_reason = "stop"
            if hasattr(response, 'response_metadata'):
                finish_reason = response.response_metadata.get('stop_reason', 'stop')
            
            response_obj = LLMResponse(
                content=content,
                model=model_id,
                provider=self.name,
                usage=usage,
                response_time=time.time() - start_time,
                finish_reason=finish_reason,
                metadata={
                    "langchain_provider": "bedrock",
                    "model_id": model_id,
                },
                cost_usd=estimated_cost
            )
            
            # Log the successful API response
            logger.info(
                "✅ BEDROCK API CALL COMPLETED (LangChain)",
                extra={
                    "provider": "bedrock",
                    "model": model_id,
                    "input_tokens": usage.get('input_tokens', 0),
                    "output_tokens": usage.get('output_tokens', 0),
                    "total_tokens": usage.get('total_tokens', 0),
                    "estimated_cost_usd": round(estimated_cost, 6),
                    "response_time_seconds": round(time.time() - start_time, 3),
                    "finish_reason": finish_reason,
                    "api_call": True,
                    "external_service": "bedrock"
                }
            )
            
            return response_obj
            
        except Exception as e:
            # Log the error
            logger.error(
                "❌ BEDROCK API CALL FAILED (LangChain)",
                extra={
                    "provider": "bedrock",
                    "model": request.model or self.default_model,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "api_call": True,
                    "external_service": "bedrock"
                }
            )
            
            if "throttling" in str(e).lower() or "rate" in str(e).lower():
                raise RateLimitError(f"Bedrock rate limit exceeded: {e}")
            raise ProviderError(f"Bedrock API error: {e}")
    
    def _prepare_langchain_messages(self, request: LLMRequest) -> List[Dict[str, str]]:
        """Prepare messages for LangChain Bedrock"""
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
    
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Public interface for completion - calls the implementation"""
        return await self._complete_impl(request)
    
    def _prepare_messages(self, request: LLMRequest) -> List[Dict[str, str]]:
        """Prepare messages for Bedrock API (legacy compatibility)"""
        return self._prepare_langchain_messages(request)
    
    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        """Generate embeddings using LangChain Bedrock"""
        import logging
        logger = logging.getLogger(__name__)
        
        # Log the embedding API call
        text_list = text if isinstance(text, list) else [text]
        logger.info(
            "🔍 MAKING BEDROCK EMBEDDING API CALL (LangChain)",
            extra={
                "provider": "bedrock",
                "model": self.embedding_model,
                "text_count": len(text_list),
                "total_text_length": sum(len(t) for t in text_list),
                "api_call": True,
                "external_service": "bedrock",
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
            
            # Make API call using LangChain
            embeddings = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.embeddings.embed_documents(text)
            )
            
            # Log successful response
            logger.info(
                "✅ BEDROCK EMBEDDING API CALL COMPLETED (LangChain)",
                extra={
                    "provider": "bedrock",
                    "model": self.embedding_model,
                    "embeddings_count": len(embeddings) if isinstance(embeddings, list) else 1,
                    "embedding_dimensions": len(embeddings[0]) if embeddings and len(embeddings) > 0 else 0,
                    "api_call": True,
                    "external_service": "bedrock",
                    "operation": "embedding"
                }
            )
            
            # Return single or list
            return embeddings[0] if single else embeddings
            
        except Exception as e:
            # Log the error
            logger.error(
                "❌ BEDROCK EMBEDDING API CALL FAILED (LangChain)",
                extra={
                    "provider": "bedrock",
                    "model": self.embedding_model,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "api_call": True,
                    "external_service": "bedrock",
                    "operation": "embedding"
                }
            )
            raise ProviderError(f"Bedrock embedding error: {e}")
    
    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str = None) -> float:
        """Estimate cost for Bedrock models (as of 2024)"""
        model = model or self.default_model
        
        # Pricing per 1M tokens (approximate as of 2024)
        pricing = {
            "anthropic.claude-3-haiku-20240307-v1:0": {"input": 0.25, "output": 1.25},
            "anthropic.claude-3-sonnet-20240229-v1:0": {"input": 3.0, "output": 15.0},
            "anthropic.claude-3-opus-20240229-v1:0": {"input": 15.0, "output": 75.0},
            "amazon.titan-text-v1": {"input": 0.8, "output": 0.8},
            "amazon.titan-embed-text-v1": {"input": 0.1, "output": 0.0},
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