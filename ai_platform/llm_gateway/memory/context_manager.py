"""
Context Manager for LLM

Optimizes context windows and manages token budgets.
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum
import tiktoken


class PriorityLevel(Enum):
    """Priority levels for context inclusion"""
    CRITICAL = 1    # Must include (system prompts, key instructions)
    HIGH = 2        # Important context
    MEDIUM = 3      # Relevant context
    LOW = 4         # Nice to have
    OPTIONAL = 5    # Include if space available


@dataclass
class ContextItem:
    """Single item in context"""
    content: str
    priority: PriorityLevel
    tokens: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None
    item_id: Optional[str] = None
    
    def estimate_tokens(self, encoding = None) -> int:
        """Estimate token count"""
        if self.tokens:
            return self.tokens
            
        if encoding:
            self.tokens = len(encoding.encode(self.content))
        else:
            # Rough estimate
            self.tokens = len(self.content) // 4
            
        return self.tokens


@dataclass
class ContextWindow:
    """Represents a context window configuration"""
    max_tokens: int
    reserved_output_tokens: int = 1000  # Reserve for response
    system_prompt_tokens: int = 0
    
    @property
    def available_tokens(self) -> int:
        """Get available tokens for context"""
        return self.max_tokens - self.reserved_output_tokens - self.system_prompt_tokens
    
    def can_fit(self, tokens: int) -> bool:
        """Check if tokens can fit in window"""
        return tokens <= self.available_tokens


class TokenCounter:
    """Accurate token counting for different models"""
    
    # Model to encoding mapping
    MODEL_ENCODINGS = {
        "gpt-4": "cl100k_base",
        "gpt-4o": "cl100k_base",
        "gpt-4o-mini": "cl100k_base",
        "gpt-3.5-turbo": "cl100k_base",
        "claude": "cl100k_base",  # Approximate for Claude
    }
    
    def __init__(self, model: str = "gpt-4"):
        """Initialize with model-specific encoding"""
        self.model = model
        self._encoding = None
        self._init_encoding()
    
    def _init_encoding(self):
        """Initialize tiktoken encoding"""
        try:
            encoding_name = self.MODEL_ENCODINGS.get(self.model, "cl100k_base")
            self._encoding = tiktoken.get_encoding(encoding_name)
        except Exception:
            # Fallback to estimation
            self._encoding = None
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text"""
        if self._encoding:
            return len(self._encoding.encode(text))
        # Fallback estimation
        return len(text) // 4
    
    def count_messages(self, messages: List[Dict[str, str]]) -> int:
        """Count tokens in message list"""
        total = 0
        
        for message in messages:
            # Message overhead (role, formatting)
            total += 4
            
            # Role tokens
            total += self.count_tokens(message.get("role", ""))
            
            # Content tokens
            total += self.count_tokens(message.get("content", ""))
            
        # Add reply overhead
        total += 3
        
        return total


class ContextOptimizer:
    """Optimizes context selection based on priorities and token limits"""
    
    def __init__(self, window: ContextWindow, token_counter: Optional[TokenCounter] = None):
        """
        Initialize context optimizer
        
        Args:
            window: Context window configuration
            token_counter: Token counter for accurate counting
        """
        self.window = window
        self.token_counter = token_counter or TokenCounter()
    
    def optimize(
        self,
        items: List[ContextItem],
        strategy: str = "priority"
    ) -> Tuple[List[ContextItem], Dict[str, Any]]:
        """
        Optimize context selection
        
        Args:
            items: List of context items to consider
            strategy: Optimization strategy (priority, recency, relevance)
            
        Returns:
            Tuple of (selected items, optimization stats)
        """
        if strategy == "priority":
            return self._optimize_by_priority(items)
        elif strategy == "recency":
            return self._optimize_by_recency(items)
        elif strategy == "relevance":
            return self._optimize_by_relevance(items)
        else:
            return self._optimize_by_priority(items)
    
    def _optimize_by_priority(
        self,
        items: List[ContextItem]
    ) -> Tuple[List[ContextItem], Dict[str, Any]]:
        """Optimize by priority levels"""
        # Sort by priority
        sorted_items = sorted(items, key=lambda x: x.priority.value)
        
        selected = []
        total_tokens = 0
        stats = {
            "total_items": len(items),
            "selected_items": 0,
            "total_tokens": 0,
            "excluded_by_priority": {},
            "token_utilization": 0.0
        }
        
        for item in sorted_items:
            item_tokens = item.estimate_tokens(self.token_counter._encoding)
            
            if total_tokens + item_tokens <= self.window.available_tokens:
                selected.append(item)
                total_tokens += item_tokens
                stats["selected_items"] += 1
            else:
                # Track what was excluded
                priority_name = item.priority.name
                stats["excluded_by_priority"][priority_name] = \
                    stats["excluded_by_priority"].get(priority_name, 0) + 1
        
        stats["total_tokens"] = total_tokens
        stats["token_utilization"] = total_tokens / self.window.available_tokens
        
        return selected, stats
    
    def _optimize_by_recency(
        self,
        items: List[ContextItem]
    ) -> Tuple[List[ContextItem], Dict[str, Any]]:
        """Optimize by recency (assumes items are in chronological order)"""
        # Reverse to get most recent first
        recent_items = list(reversed(items))
        
        # Separate by priority
        critical = [i for i in recent_items if i.priority == PriorityLevel.CRITICAL]
        others = [i for i in recent_items if i.priority != PriorityLevel.CRITICAL]
        
        selected = []
        total_tokens = 0
        
        # Add critical items first
        for item in critical:
            item_tokens = item.estimate_tokens(self.token_counter._encoding)
            if total_tokens + item_tokens <= self.window.available_tokens:
                selected.append(item)
                total_tokens += item_tokens
        
        # Add recent items
        for item in others:
            item_tokens = item.estimate_tokens(self.token_counter._encoding)
            if total_tokens + item_tokens <= self.window.available_tokens:
                selected.append(item)
                total_tokens += item_tokens
            else:
                break
        
        stats = {
            "total_items": len(items),
            "selected_items": len(selected),
            "total_tokens": total_tokens,
            "strategy": "recency",
            "token_utilization": total_tokens / self.window.available_tokens
        }
        
        return selected, stats
    
    def _optimize_by_relevance(
        self,
        items: List[ContextItem]
    ) -> Tuple[List[ContextItem], Dict[str, Any]]:
        """Optimize by relevance (requires relevance scores in metadata)"""
        # Sort by relevance score if available
        def get_relevance(item: ContextItem) -> float:
            if item.metadata and "relevance_score" in item.metadata:
                return item.metadata["relevance_score"]
            # Fallback to priority-based score
            return 1.0 / item.priority.value
        
        sorted_items = sorted(items, key=get_relevance, reverse=True)
        
        selected = []
        total_tokens = 0
        
        for item in sorted_items:
            item_tokens = item.estimate_tokens(self.token_counter._encoding)
            
            if total_tokens + item_tokens <= self.window.available_tokens:
                selected.append(item)
                total_tokens += item_tokens
        
        stats = {
            "total_items": len(items),
            "selected_items": len(selected),
            "total_tokens": total_tokens,
            "strategy": "relevance",
            "token_utilization": total_tokens / self.window.available_tokens
        }
        
        return selected, stats


class ContextManager:
    """
    Manages context for LLM interactions
    """
    
    def __init__(
        self,
        model: str = "gpt-4",
        max_tokens: int = 8000,
        reserved_output: int = 1000
    ):
        """
        Initialize context manager
        
        Args:
            model: Model name for token counting
            max_tokens: Maximum context tokens
            reserved_output: Tokens reserved for output
        """
        self.model = model
        self.window = ContextWindow(
            max_tokens=max_tokens,
            reserved_output_tokens=reserved_output
        )
        self.token_counter = TokenCounter(model)
        self.optimizer = ContextOptimizer(self.window, self.token_counter)
        
        # Context storage
        self.items: List[ContextItem] = []
        self.system_prompt: Optional[str] = None
    
    def set_system_prompt(self, prompt: str):
        """Set system prompt"""
        self.system_prompt = prompt
        self.window.system_prompt_tokens = self.token_counter.count_tokens(prompt)
    
    def add_context(
        self,
        content: str,
        priority: PriorityLevel = PriorityLevel.MEDIUM,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ContextItem:
        """Add context item"""
        item = ContextItem(
            content=content,
            priority=priority,
            metadata=metadata
        )
        self.items.append(item)
        return item
    
    def add_message(
        self,
        role: str,
        content: str,
        priority: PriorityLevel = PriorityLevel.HIGH
    ):
        """Add a message to context"""
        # Format as message
        message_content = f"{role}: {content}"
        self.add_context(message_content, priority)
    
    def build_context(
        self,
        strategy: str = "priority",
        include_system: bool = True
    ) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
        """
        Build optimized context for LLM
        
        Args:
            strategy: Optimization strategy
            include_system: Whether to include system prompt
            
        Returns:
            Tuple of (messages, optimization stats)
        """
        messages = []
        
        # Add system prompt
        if include_system and self.system_prompt:
            messages.append({
                "role": "system",
                "content": self.system_prompt
            })
        
        # Optimize context items
        selected_items, stats = self.optimizer.optimize(self.items, strategy)
        
        # Convert to messages
        for item in selected_items:
            # Parse role from content if formatted as "role: content"
            if ": " in item.content:
                parts = item.content.split(": ", 1)
                if parts[0].lower() in ["system", "user", "assistant"]:
                    messages.append({
                        "role": parts[0].lower(),
                        "content": parts[1]
                    })
                    continue
            
            # Default to user message
            messages.append({
                "role": "user",
                "content": item.content
            })
        
        return messages, stats
    
    def estimate_tokens(self, messages: List[Dict[str, str]]) -> int:
        """Estimate tokens for messages"""
        return self.token_counter.count_messages(messages)
    
    def clear(self):
        """Clear all context items"""
        self.items.clear()
    
    def remove_low_priority(self, threshold: PriorityLevel = PriorityLevel.LOW):
        """Remove items below priority threshold"""
        self.items = [
            item for item in self.items
            if item.priority.value <= threshold.value
        ]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get context statistics"""
        total_tokens = sum(
            item.estimate_tokens(self.token_counter._encoding)
            for item in self.items
        )
        
        priority_breakdown = {}
        for item in self.items:
            priority_name = item.priority.name
            priority_breakdown[priority_name] = priority_breakdown.get(priority_name, 0) + 1
        
        return {
            "total_items": len(self.items),
            "total_tokens": total_tokens,
            "available_tokens": self.window.available_tokens,
            "utilization": total_tokens / self.window.available_tokens if self.window.available_tokens > 0 else 0,
            "priority_breakdown": priority_breakdown,
            "system_prompt_tokens": self.window.system_prompt_tokens
        }