"""
LangChain configuration integrated with existing LLM system
"""

import os
from typing import Optional
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseLanguageModel
from core_platform.utils.logging import get_logger

class LangChainConfig:
    """Configuration for LangChain models and providers"""
    
    def __init__(self):
        self.logger = get_logger(__name__)
    
    def get_openai_model(self, **kwargs) -> ChatOpenAI:
        """Get OpenAI model with configuration"""
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY not found in environment")
        
        return ChatOpenAI(
            api_key=api_key,
            model="gpt-4-turbo-preview",
            temperature=0.7,
            max_tokens=1000,
            **kwargs
        )
    
    def get_claude_model(self, **kwargs) -> ChatAnthropic:
        """Get Claude model with configuration"""
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY not found in environment")
        
        return ChatAnthropic(
            api_key=api_key,
            model="claude-3-sonnet-20240229",
            temperature=0.7,
            max_tokens=1000,
            **kwargs
        )
    
    def get_default_model(self) -> BaseLanguageModel:
        """Get default model based on configuration"""
        try:
            if os.getenv("OPENAI_API_KEY"):
                return self.get_openai_model()
            elif os.getenv("ANTHROPIC_API_KEY"):
                return self.get_claude_model()
            else:
                raise ValueError("No LLM API keys found")
        except Exception as e:
            self.logger.error(f"Failed to initialize default model: {e}")
            raise