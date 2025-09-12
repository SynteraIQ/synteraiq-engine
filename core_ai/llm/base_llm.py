"""
Base LLM Interface for Core AI
Provides a clean interface with only generate and stream_generate methods
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Union, AsyncGenerator
from dataclasses import dataclass


@dataclass
class LLMRequest:
    """Request structure for LLM calls"""
    prompt: str
    model: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    top_p: float = 1.0
    stop: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


@dataclass
class LLMResponse:
    """Response structure for LLM calls"""
    content: str
    model: str
    usage: Dict[str, int] = None
    response_time: float = 0.0
    finish_reason: Optional[str] = None
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.usage is None:
            self.usage = {}
        if self.metadata is None:
            self.metadata = {}


class BaseLLM(ABC):
    """
    Base interface for all LLM providers.
    Only exposes generate and stream_generate methods.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
    
    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Generate a single response from the LLM.
        
        Args:
            request: The LLM request containing prompt and parameters
            
        Returns:
            LLMResponse containing the generated content and metadata
        """
        pass
    
    @abstractmethod
    async def stream_generate(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """
        Stream generate responses from the LLM.
        
        Args:
            request: The LLM request containing prompt and parameters
            
        Yields:
            String chunks of the generated response
        """
        pass
    
    async def health_check(self) -> bool:
        """
        Check if the LLM provider is healthy and accessible.
        
        Returns:
            True if healthy, False otherwise
        """
        try:
            test_request = LLMRequest(
                prompt="test",
                max_tokens=1,
                temperature=0
            )
            await self.generate(test_request)
            return True
        except Exception:
            return False
