"""
Cost Tracking for LLM Usage
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from enum import Enum
import json


class MetricType(Enum):
    """Types of metrics tracked"""
    TOKENS = "tokens"
    COST = "cost"
    LATENCY = "latency"
    ERRORS = "errors"
    CACHE_HITS = "cache_hits"


@dataclass
class UsageRecord:
    """Single usage record for tracking"""
    timestamp: datetime
    model: str
    provider: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost: float
    latency_ms: int
    task_type: Optional[str] = None
    conversation_id: Optional[str] = None
    user_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    cached: bool = False
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "timestamp": self.timestamp.isoformat(),
            "model": self.model,
            "provider": self.provider,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "cost": self.cost,
            "latency_ms": self.latency_ms,
            "task_type": self.task_type,
            "conversation_id": self.conversation_id,
            "user_id": self.user_id,
            "metadata": self.metadata,
            "cached": self.cached,
            "error": self.error
        }


class CostTracker:
    """Tracks costs and usage for LLM operations"""
    
    # Updated pricing per model (per 1K tokens) - Dec 2024
    PRICING = {
        # Claude models
        "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015},
        "claude-3-5-haiku-20241022": {"input": 0.0008, "output": 0.004},
        "claude-3-opus-20240229": {"input": 0.015, "output": 0.075},
        
        # OpenAI models
        "gpt-4o": {"input": 0.0025, "output": 0.01},
        "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
        "gpt-4-turbo": {"input": 0.01, "output": 0.03},
        "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},
    }
    
    def __init__(self):
        self.records: List[UsageRecord] = []
        self._custom_pricing: Dict[str, Dict[str, float]] = {}
        
    def track(
        self,
        model: str,
        provider: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
        task_type: Optional[str] = None,
        conversation_id: Optional[str] = None,
        user_id: Optional[str] = None,
        metadata: Optional[Dict] = None,
        cached: bool = False,
        error: Optional[str] = None
    ) -> UsageRecord:
        """Track a single LLM usage"""
        # Calculate cost
        cost = self.calculate_cost(model, input_tokens, output_tokens)
        
        # Create record
        record = UsageRecord(
            timestamp=datetime.utcnow(),
            model=model,
            provider=provider,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            cost=cost,
            latency_ms=latency_ms,
            task_type=task_type,
            conversation_id=conversation_id,
            user_id=user_id,
            metadata=metadata or {},
            cached=cached,
            error=error
        )
        
        self.records.append(record)
        return record
    
    def calculate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Calculate cost for token usage"""
        # Check custom pricing first
        pricing = self._custom_pricing.get(model) or self.PRICING.get(model)
        
        if not pricing:
            # Default pricing if model not found
            return (input_tokens * 0.001 + output_tokens * 0.002) / 1000
        
        input_cost = (input_tokens / 1000) * pricing["input"]
        output_cost = (output_tokens / 1000) * pricing["output"]
        
        return input_cost + output_cost
    
    def set_custom_pricing(self, model: str, input_price: float, output_price: float):
        """Set custom pricing for a model"""
        self._custom_pricing[model] = {
            "input": input_price,
            "output": output_price
        }
    
    def get_total_cost(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        user_id: Optional[str] = None,
        model: Optional[str] = None
    ) -> float:
        """Get total cost for filtered records"""
        total = 0.0
        
        for record in self.records:
            if user_id and record.user_id != user_id:
                continue
            if model and record.model != model:
                continue
            if start_date and record.timestamp < start_date:
                continue
            if end_date and record.timestamp > end_date:
                continue
            total += record.cost
        
        return total
    
    def get_token_usage(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        user_id: Optional[str] = None,
        model: Optional[str] = None
    ) -> Dict[str, int]:
        """Get token usage statistics"""
        input_tokens = 0
        output_tokens = 0
        total_tokens = 0
        
        for record in self.records:
            if user_id and record.user_id != user_id:
                continue
            if model and record.model != model:
                continue
            if start_date and record.timestamp < start_date:
                continue
            if end_date and record.timestamp > end_date:
                continue
            
            input_tokens += record.input_tokens
            output_tokens += record.output_tokens
            total_tokens += record.total_tokens
        
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "input_cost": self.calculate_cost(model or "gpt-4o", input_tokens, 0),
            "output_cost": self.calculate_cost(model or "gpt-4o", 0, output_tokens),
        }
    
    def export_records(
        self,
        format: str = "json",
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> str:
        """Export usage records"""
        filtered = [
            r for r in self.records
            if (not start_date or r.timestamp >= start_date) and
               (not end_date or r.timestamp <= end_date)
        ]
        
        if format == "json":
            return json.dumps([r.to_dict() for r in filtered], indent=2)
        elif format == "csv":
            # Simple CSV export
            lines = ["timestamp,model,provider,input_tokens,output_tokens,cost,latency_ms,cached,error"]
            for r in filtered:
                lines.append(
                    f"{r.timestamp.isoformat()},{r.model},{r.provider},"
                    f"{r.input_tokens},{r.output_tokens},{r.cost:.4f},"
                    f"{r.latency_ms},{r.cached},{r.error or ''}"
                )
            return "\n".join(lines)
        else:
            raise ValueError(f"Unsupported format: {format}")
    
    def get_model_comparison(self) -> Dict[str, Dict[str, Any]]:
        """Compare costs and performance across models"""
        model_stats = {}
        
        for record in self.records:
            if record.model not in model_stats:
                model_stats[record.model] = {
                    "total_cost": 0,
                    "total_tokens": 0,
                    "request_count": 0,
                    "avg_latency": 0,
                    "error_count": 0,
                    "cache_hits": 0,
                    "latencies": []
                }
            
            stats = model_stats[record.model]
            stats["total_cost"] += record.cost
            stats["total_tokens"] += record.total_tokens
            stats["request_count"] += 1
            stats["latencies"].append(record.latency_ms)
            
            if record.error:
                stats["error_count"] += 1
            if record.cached:
                stats["cache_hits"] += 1
        
        # Calculate averages
        for model, stats in model_stats.items():
            if stats["latencies"]:
                stats["avg_latency"] = sum(stats["latencies"]) / len(stats["latencies"])
                stats["min_latency"] = min(stats["latencies"])
                stats["max_latency"] = max(stats["latencies"])
            del stats["latencies"]  # Remove raw data
            
            if stats["request_count"] > 0:
                stats["avg_cost_per_request"] = stats["total_cost"] / stats["request_count"]
                stats["avg_tokens_per_request"] = stats["total_tokens"] / stats["request_count"]
                stats["error_rate"] = stats["error_count"] / stats["request_count"]
                stats["cache_hit_rate"] = stats["cache_hits"] / stats["request_count"]
        
        return model_stats