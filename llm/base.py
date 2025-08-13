"""
Base LLM Provider Interface
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Union
from enum import Enum
import time


class ModelCapability(Enum):
    """Capabilities that LLM providers can support"""
    CHAT = "chat"
    COMPLETION = "completion"
    EMBEDDING = "embedding"
    FUNCTION_CALLING = "function_calling"
    VISION = "vision"
    STREAMING = "streaming"


class ModelSize(Enum):
    """Model size categories for cost optimization"""
    SMALL = "small"      # Fast, cheap (e.g., gpt-3.5, claude-instant)
    MEDIUM = "medium"    # Balanced (e.g., gpt-4, claude-3-sonnet)
    LARGE = "large"      # Best quality (e.g., gpt-4-turbo, claude-3-opus)


@dataclass
class LLMMessage:
    """Single message in a conversation"""
    role: str  # "system", "user", "assistant"
    content: str
    name: Optional[str] = None
    function_call: Optional[Dict] = None


@dataclass
class LLMRequest:
    """Request to LLM provider"""
    # Required
    prompt: Optional[str] = None  # For completion
    messages: Optional[List[LLMMessage]] = None  # For chat
    
    # Optional parameters
    model: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    top_p: float = 1.0
    stop: Optional[List[str]] = None
    
    # System prompt (converted to first message for chat)
    system_prompt: Optional[str] = None
    
    # Advanced features
    functions: Optional[List[Dict]] = None  # Function calling
    response_format: Optional[Dict] = None  # JSON mode
    
    # Request metadata
    user_id: Optional[str] = None
    request_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_messages(self) -> List[LLMMessage]:
        """Convert to message format for chat models"""
        messages = []
        
        if self.system_prompt:
            messages.append(LLMMessage(role="system", content=self.system_prompt))
        
        if self.messages:
            messages.extend(self.messages)
        elif self.prompt:
            messages.append(LLMMessage(role="user", content=self.prompt))
            
        return messages


@dataclass
class LLMResponse:
    """Response from LLM provider"""
    content: str
    model: str
    provider: str
    
    # Usage information
    usage: Dict[str, int] = field(default_factory=dict)  # tokens, cost, etc.
    
    # Response metadata
    response_time: float = 0.0  # seconds
    finish_reason: Optional[str] = None  # "stop", "length", "function_call"
    
    # Optional fields
    function_call: Optional[Dict] = None
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def total_tokens(self) -> int:
        """Total tokens used"""
        return self.usage.get("total_tokens", 
               self.usage.get("input_tokens", 0) + self.usage.get("output_tokens", 0))
    
    @property
    def is_complete(self) -> bool:
        """Check if response is complete"""
        return self.finish_reason in ["stop", None]


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers"""
    
    def __init__(self, api_key: str, config: Optional[Dict[str, Any]] = None):
        self.api_key = api_key
        self.config = config or {}
        self.name = "base"
        self.capabilities: List[ModelCapability] = []
        self.models: Dict[ModelSize, str] = {}  # Size to model mapping
        
        # Rate limiting
        self.requests_per_minute = self.config.get("requests_per_minute", 60)
        self.last_request_time = 0
        
    @abstractmethod
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """
        Generate completion for the request
        
        Args:
            request: LLM request with prompt or messages
            
        Returns:
            LLM response with generated content
        """
        pass
    
    @abstractmethod
    async def chat(self, request: LLMRequest) -> LLMResponse:
        """
        Chat completion (for providers that distinguish chat from completion)
        
        Args:
            request: LLM request with messages
            
        Returns:
            LLM response with generated content
        """
        # Default implementation - most providers handle this in complete()
        return await self.complete(request)
    
    @abstractmethod
    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        """
        Generate embeddings for text
        
        Args:
            text: Single text or list of texts
            
        Returns:
            Embedding vector(s)
        """
        raise NotImplementedError(f"{self.name} does not support embeddings")
    
    def supports(self, capability: ModelCapability) -> bool:
        """Check if provider supports a capability"""
        return capability in self.capabilities
    
    def get_model_for_size(self, size: ModelSize) -> str:
        """Get model name for size category"""
        return self.models.get(size, list(self.models.values())[0] if self.models else None)
    
    async def _rate_limit(self):
        """Simple rate limiting"""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        min_interval = 60.0 / self.requests_per_minute
        
        if time_since_last < min_interval:
            await asyncio.sleep(min_interval - time_since_last)
        
        self.last_request_time = time.time()
    
    def estimate_tokens(self, text: str) -> int:
        """Rough token estimation (4 chars per token average)"""
        return len(text) // 4
    
    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str = None) -> float:
        """Estimate cost in USD"""
        # Override in subclasses with actual pricing
        return 0.0


class LLMError(Exception):
    """Base exception for LLM errors"""
    pass


class RateLimitError(LLMError):
    """Rate limit exceeded"""
    pass


class InvalidRequestError(LLMError):
    """Invalid request parameters"""
    pass


class ProviderError(LLMError):
    """Provider-specific error"""
    pass