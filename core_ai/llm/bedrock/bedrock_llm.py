"""
AWS Bedrock LLM Provider using LangChain
"""

import time
from typing import Dict, Any, Optional, AsyncGenerator
from langchain_aws import ChatBedrock
from langchain_core.messages import HumanMessage, SystemMessage

from ..base_llm import BaseLLM, LLMRequest, LLMResponse


class BedrockLLM(BaseLLM):
    """
    AWS Bedrock LLM Provider using LangChain
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        self.default_model = self.config.get("model", "anthropic.claude-3-sonnet-20240229-v1:0")
        self.default_temperature = self.config.get("temperature", 0.7)
        self.default_max_tokens = self.config.get("max_tokens", 1000)
        
        self.region_name = self.config.get("region_name", "us-east-1")
        
        # LiteLLM server configuration
        self.base_url = self.config.get("base_url", None) 
        
        self.llm = ChatBedrock(
            model_id=self.default_model,
            region_name=self.region_name,
            temperature=self.default_temperature,
            max_tokens=self.default_max_tokens,
            streaming=True,  
            endpoint_url=self.base_url,  
        )
    
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Generate a single response from AWS Bedrock.
        """
        start_time = time.time()
        
        # Prepare messages
        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))
        
        model = request.model or self.default_model
        temperature = request.temperature if request.temperature is not None else self.default_temperature
        max_tokens = request.max_tokens or self.default_max_tokens
        
        llm = ChatBedrock(
            model_id=model,
            region_name=self.region_name,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=False, 
            endpoint_url=self.base_url, 
        )
        
        try:
            response = await llm.ainvoke(messages)
            
            response_time = time.time() - start_time
            
            usage = {}
            if hasattr(response, 'response_metadata') and 'usage' in response.response_metadata:
                token_usage = response.response_metadata['usage']
                usage = {
                    "prompt_tokens": token_usage.get('input_tokens', 0),
                    "completion_tokens": token_usage.get('output_tokens', 0),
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
            raise Exception(f"Bedrock generation failed: {str(e)}")
    
    async def stream_generate(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """
        Stream generate responses from AWS Bedrock.
        """
        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))
        
        model = request.model or self.default_model
        temperature = request.temperature if request.temperature is not None else self.default_temperature
        max_tokens = request.max_tokens or self.default_max_tokens
        
        llm = ChatBedrock(
            model_id=model,
            region_name=self.region_name,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=True,  
            endpoint_url=self.base_url,  
        )
        
        try:
            async for chunk in llm.astream(messages):
                if hasattr(chunk, 'content') and chunk.content:
                    yield chunk.content
                    
        except Exception as e:
            raise Exception(f"Bedrock streaming failed: {str(e)}")
