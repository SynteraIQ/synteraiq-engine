"""
LiteLLM LLM Provider using LangChain
"""

import time
from typing import Dict, Any, Optional, AsyncGenerator
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from ..base_llm import BaseLLM, LLMRequest, LLMResponse


class LiteLLM(BaseLLM):
    """
    LiteLLM Provider using LangChain
    Connects to a LiteLLM server with specified server_url and model
    """
    
    def __init__(self, server_url: str, model: str, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.server_url = server_url
        self.model = model
        
        self.default_temperature = self.config.get("temperature", 0.7)
        self.default_max_tokens = self.config.get("max_tokens", 1000)
        
        self.llm = ChatOpenAI(
            model=self.model,
            temperature=self.default_temperature,
            max_tokens=self.default_max_tokens,
            streaming=True,  # Enable streaming
            base_url=self.server_url,  # Point to LiteLLM server
        )
    
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Generate a single response from LiteLLM server.
        """
        start_time = time.time()
        
        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))
        
        model = request.model or self.model
        temperature = request.temperature if request.temperature is not None else self.default_temperature
        max_tokens = request.max_tokens or self.default_max_tokens
        
        llm = ChatOpenAI(
            api_key="litellm",
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=False, 
            base_url=self.server_url,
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
            raise Exception(f"LiteLLM generation failed: {str(e)}")
    
    async def stream_generate(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """
        Stream generate responses from LiteLLM server.
        """
        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))
        
        model = request.model or self.model
        temperature = request.temperature if request.temperature is not None else self.default_temperature
        max_tokens = request.max_tokens or self.default_max_tokens
        
        llm = ChatOpenAI(
            api_key="litellm",
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=True, 
            base_url=self.server_url,
        )
        
        try:
            async for chunk in llm.astream(messages):
                if hasattr(chunk, 'content') and chunk.content:
                    yield chunk.content
                    
        except Exception as e:
            raise Exception(f"LiteLLM streaming failed: {str(e)}")
