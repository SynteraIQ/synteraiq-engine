"""
OpenAI LLM Provider using LangChain
"""

import time
from typing import Dict, Any, Optional, AsyncGenerator
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.outputs import LLMResult

from ..base_llm import BaseLLM, LLMRequest, LLMResponse


class StreamingCallbackHandler(AsyncCallbackHandler):
    """Callback handler for streaming responses"""
    
    def __init__(self):
        self.tokens = []
    
    async def on_llm_new_token(self, token: str, **kwargs) -> None:
        """Called when a new token is generated"""
        self.tokens.append(token)
    
    def get_tokens(self) -> list:
        """Get all collected tokens"""
        return self.tokens


class OpenAILLM(BaseLLM):
    """
    OpenAI LLM Provider using LangChain
    """
    
    def __init__(self, api_key: str = "", config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.api_key = api_key
        
        self.default_model = self.config.get("model", "gpt-3.5-turbo")
        self.default_temperature = self.config.get("temperature", 0.7)
        self.default_max_tokens = self.config.get("max_tokens", 1000)
        
        # LiteLLM server configuration
        self.base_url = self.config.get("base_url", None)  # For LiteLLM server
        
        self.llm = ChatOpenAI(
            api_key=self.api_key,
            model=self.default_model,
            temperature=self.default_temperature,
            max_tokens=self.default_max_tokens,
            streaming=True, 
            base_url=self.base_url, 
        )
    
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Generate a single response from OpenAI.
        """
        start_time = time.time()
        
        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))
        
        model = request.model or self.default_model
        temperature = request.temperature if request.temperature is not None else self.default_temperature
        max_tokens = request.max_tokens or self.default_max_tokens
        
        llm = ChatOpenAI(
            api_key=self.api_key,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=False, 
            base_url=self.base_url, 
        )
        
        try:
            response = await llm.ainvoke(messages)
            
            response_time = time.time() - start_time
            
            usage = {}
            if hasattr(response, 'response_metadata') and 'token_usage' in response.response_metadata:
                token_usage = response.response_metadata['token_usage']
                usage = {
                    "prompt_tokens": token_usage.get('prompt_tokens', 0),
                    "completion_tokens": token_usage.get('completion_tokens', 0),
                    "total_tokens": token_usage.get('total_tokens', 0)
                }
            
            return LLMResponse(
                content=response.content,
                model=model,
                usage=usage,
                response_time=response_time,
                finish_reason="stop",
                metadata=request.metadata
            )
            
        except Exception as e:
            raise Exception(f"OpenAI generation failed: {str(e)}")
    
    async def stream_generate(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """
        Stream generate responses from OpenAI.
        """
        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))
        
        model = request.model or self.default_model
        temperature = request.temperature if request.temperature is not None else self.default_temperature
        max_tokens = request.max_tokens or self.default_max_tokens
        
        llm = ChatOpenAI(
            api_key=self.api_key,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=True,  
            base_url=self.base_url,  
        )
        
        try:
            # Stream response
            async for chunk in llm.astream(messages):
                if hasattr(chunk, 'content') and chunk.content:
                    yield chunk.content
                    
        except Exception as e:
            raise Exception(f"OpenAI streaming failed: {str(e)}")
