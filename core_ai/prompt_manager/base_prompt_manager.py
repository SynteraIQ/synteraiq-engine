"""
Base Prompt Manager Interface

Abstract base class for prompt management systems.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class PromptStatus(Enum):
    """Prompt status enumeration"""
    ACTIVE = "active"
    DRAFT = "draft"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


@dataclass
class PromptMetrics:
    """Prompt performance metrics"""
    usage_count: int = 0
    success_rate: float = 0.0
    avg_latency_ms: float = 0.0
    avg_tokens: int = 0
    last_used: Optional[datetime] = None


@dataclass
class PromptTemplate:
    """Core prompt template structure"""
    name: str
    content: str
    description: Optional[str] = None
    category: Optional[str] = None
    variables: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    examples: Optional[List[Dict[str, str]]] = None
    metadata: Optional[Dict[str, Any]] = None
    status: PromptStatus = PromptStatus.ACTIVE
    version: str = "1.0.0"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    metrics: Optional[PromptMetrics] = None
    
    def __post_init__(self):
        if self.variables is None:
            self.variables = []
        if self.examples is None:
            self.examples = []
        if self.metadata is None:
            self.metadata = {}
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()
        if self.metrics is None:
            self.metrics = PromptMetrics()
    
    def format(self, **kwargs) -> str:
        """Format the prompt with provided variables"""
        try:
            return self.content.format(**kwargs)
        except KeyError as e:
            raise ValueError(f"Missing required variable: {e}")
    
    def format_with_system(self, **kwargs) -> Dict[str, str]:
        """Format prompt with system message"""
        result = {"user": self.format(**kwargs)}
        if self.system_prompt:
            result["system"] = self.system_prompt.format(**kwargs)
        return result


class BasePromptManager(ABC):
    """Abstract base class for prompt managers"""
    
    @abstractmethod
    def create_prompt(self, prompt: PromptTemplate) -> bool:
        """Create a new prompt template"""
        pass
    
    @abstractmethod
    def get_prompt(self, name: str) -> Optional[PromptTemplate]:
        """Get a prompt template by name"""
        pass
    
    @abstractmethod
    def update_prompt(self, name: str, prompt: PromptTemplate) -> bool:
        """Update an existing prompt template"""
        pass
    
    @abstractmethod
    def delete_prompt(self, name: str) -> bool:
        """Delete a prompt template"""
        pass
    
    @abstractmethod
    def list_prompts(self, category: Optional[str] = None, status: Optional[PromptStatus] = None) -> List[str]:
        """List prompt template names"""
        pass
    
    @abstractmethod
    def get_prompts_by_category(self, category: str) -> List[PromptTemplate]:
        """Get all prompts in a category"""
        pass
    
    @abstractmethod
    def search_prompts(self, query: str) -> List[PromptTemplate]:
        """Search prompts by content or metadata"""
        pass
    
    def format_prompt(self, name: str, **kwargs) -> str:
        """Format a prompt by name with variables"""
        prompt = self.get_prompt(name)
        if not prompt:
            raise ValueError(f"Prompt '{name}' not found")
        return prompt.format(**kwargs)
    
    def format_prompt_with_system(self, name: str, **kwargs) -> Dict[str, str]:
        """Format a prompt with system message"""
        prompt = self.get_prompt(name)
        if not prompt:
            raise ValueError(f"Prompt '{name}' not found")
        return prompt.format_with_system(**kwargs)
    
    def update_metrics(self, name: str, success: bool, latency_ms: float, tokens: int):
        """Update prompt usage metrics"""
        prompt = self.get_prompt(name)
        if prompt and prompt.metrics:
            prompt.metrics.usage_count += 1
            prompt.metrics.last_used = datetime.utcnow()
            
            # Update success rate (simple moving average)
            current_success_rate = prompt.metrics.success_rate
            usage_count = prompt.metrics.usage_count
            new_success_rate = ((current_success_rate * (usage_count - 1)) + (1 if success else 0)) / usage_count
            prompt.metrics.success_rate = new_success_rate
            
            # Update average latency
            current_latency = prompt.metrics.avg_latency_ms
            new_latency = ((current_latency * (usage_count - 1)) + latency_ms) / usage_count
            prompt.metrics.avg_latency_ms = new_latency
            
            # Update average tokens
            current_tokens = prompt.metrics.avg_tokens
            new_tokens = int(((current_tokens * (usage_count - 1)) + tokens) / usage_count)
            prompt.metrics.avg_tokens = new_tokens
