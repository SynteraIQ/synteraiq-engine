"""
Performance Monitoring for LLM Operations
"""

from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
import statistics


class PerformanceMonitor:
    """Monitor LLM performance metrics"""
    
    def __init__(self):
        self.latency_buckets = [50, 100, 200, 500, 1000, 2000, 5000]  # ms
        self.latency_histogram: Dict[str, Dict[int, int]] = {}
        self.latency_samples: Dict[str, List[int]] = defaultdict(list)
        self.error_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.throughput_data: Dict[str, List[Tuple[datetime, int]]] = defaultdict(list)
        
    def record_latency(self, model: str, latency_ms: int):
        """Record latency for histogram and percentile calculation"""
        # Update histogram
        if model not in self.latency_histogram:
            self.latency_histogram[model] = {b: 0 for b in self.latency_buckets}
            self.latency_histogram[model]["inf"] = 0
        
        # Find appropriate bucket
        for bucket in self.latency_buckets:
            if latency_ms <= bucket:
                self.latency_histogram[model][bucket] += 1
                break
        else:
            # Over max bucket
            self.latency_histogram[model]["inf"] += 1
        
        # Store sample for percentile calculation
        self.latency_samples[model].append(latency_ms)
        
        # Keep only last 10000 samples to avoid memory issues
        if len(self.latency_samples[model]) > 10000:
            self.latency_samples[model] = self.latency_samples[model][-10000:]
    
    def record_error(self, model: str, error_type: str):
        """Record error occurrence"""
        self.error_counts[model][error_type] += 1
    
    def record_throughput(self, model: str, tokens: int):
        """Record throughput data point"""
        self.throughput_data[model].append((datetime.utcnow(), tokens))
        
        # Clean old data (keep last 24 hours)
        cutoff = datetime.utcnow() - timedelta(hours=24)
        self.throughput_data[model] = [
            (ts, tok) for ts, tok in self.throughput_data[model]
            if ts > cutoff
        ]
    
    def get_percentiles(self, model: str) -> Dict[str, float]:
        """Get latency percentiles for model"""
        if model not in self.latency_samples or not self.latency_samples[model]:
            return {}
        
        samples = sorted(self.latency_samples[model])
        n = len(samples)
        
        return {
            "p50": samples[int(n * 0.5)],
            "p75": samples[int(n * 0.75)],
            "p90": samples[int(n * 0.9)],
            "p95": samples[int(n * 0.95)],
            "p99": samples[int(n * 0.99)],
            "mean": statistics.mean(samples),
            "stdev": statistics.stdev(samples) if n > 1 else 0,
            "min": min(samples),
            "max": max(samples),
        }
    
    def get_error_rates(self, model: Optional[str] = None) -> Dict[str, Dict[str, float]]:
        """Get error rates by model and type"""
        result = {}
        
        models = [model] if model else self.error_counts.keys()
        
        for m in models:
            if m in self.error_counts:
                total_requests = sum(self.latency_histogram.get(m, {}).values())
                if total_requests > 0:
                    result[m] = {
                        error_type: count / total_requests
                        for error_type, count in self.error_counts[m].items()
                    }
                    result[m]["total_error_rate"] = sum(result[m].values())
        
        return result
    
    def get_throughput_stats(self, model: str, window_minutes: int = 60) -> Dict[str, float]:
        """Get throughput statistics for a time window"""
        if model not in self.throughput_data:
            return {"avg_tokens_per_minute": 0, "peak_tokens_per_minute": 0}
        
        cutoff = datetime.utcnow() - timedelta(minutes=window_minutes)
        recent_data = [
            tokens for ts, tokens in self.throughput_data[model]
            if ts > cutoff
        ]
        
        if not recent_data:
            return {"avg_tokens_per_minute": 0, "peak_tokens_per_minute": 0}
        
        # Group by minute
        minute_buckets = defaultdict(int)
        for ts, tokens in self.throughput_data[model]:
            if ts > cutoff:
                minute_key = ts.replace(second=0, microsecond=0)
                minute_buckets[minute_key] += tokens
        
        if minute_buckets:
            values = list(minute_buckets.values())
            return {
                "avg_tokens_per_minute": statistics.mean(values),
                "peak_tokens_per_minute": max(values),
                "min_tokens_per_minute": min(values),
                "total_tokens": sum(recent_data),
            }
        
        return {"avg_tokens_per_minute": 0, "peak_tokens_per_minute": 0}
    
    def get_availability(self, model: str) -> float:
        """Calculate availability (uptime) percentage"""
        if model not in self.latency_histogram:
            return 0.0
        
        total_requests = sum(self.latency_histogram[model].values())
        if total_requests == 0:
            return 0.0
        
        error_count = sum(self.error_counts.get(model, {}).values())
        success_count = total_requests - error_count
        
        return (success_count / total_requests) * 100
    
    def get_performance_summary(self) -> Dict[str, Dict[str, Any]]:
        """Get comprehensive performance summary for all models"""
        summary = {}
        
        for model in set(list(self.latency_histogram.keys()) + list(self.error_counts.keys())):
            summary[model] = {
                "latency": self.get_percentiles(model),
                "error_rates": self.get_error_rates(model).get(model, {}),
                "throughput": self.get_throughput_stats(model),
                "availability": self.get_availability(model),
                "histogram": self.latency_histogram.get(model, {}),
            }
        
        return summary


class LatencyTracker:
    """Track and analyze latency patterns"""
    
    def __init__(self):
        self.latency_by_hour: Dict[int, List[int]] = defaultdict(list)
        self.latency_by_task: Dict[str, List[int]] = defaultdict(list)
        self.latency_trends: List[Tuple[datetime, float]] = []
        
    def record(
        self,
        latency_ms: int,
        task_type: Optional[str] = None,
        timestamp: Optional[datetime] = None
    ):
        """Record latency with context"""
        timestamp = timestamp or datetime.utcnow()
        
        # Track by hour of day
        hour = timestamp.hour
        self.latency_by_hour[hour].append(latency_ms)
        
        # Track by task type
        if task_type:
            self.latency_by_task[task_type].append(latency_ms)
        
        # Track trend (rolling average)
        self.latency_trends.append((timestamp, latency_ms))
        
        # Keep only last 7 days of trends
        cutoff = datetime.utcnow() - timedelta(days=7)
        self.latency_trends = [
            (ts, lat) for ts, lat in self.latency_trends
            if ts > cutoff
        ]
    
    def get_hourly_patterns(self) -> Dict[int, Dict[str, float]]:
        """Get latency patterns by hour of day"""
        patterns = {}
        
        for hour, latencies in self.latency_by_hour.items():
            if latencies:
                patterns[hour] = {
                    "avg": statistics.mean(latencies),
                    "median": statistics.median(latencies),
                    "stdev": statistics.stdev(latencies) if len(latencies) > 1 else 0,
                    "samples": len(latencies),
                }
        
        return patterns
    
    def get_task_patterns(self) -> Dict[str, Dict[str, float]]:
        """Get latency patterns by task type"""
        patterns = {}
        
        for task, latencies in self.latency_by_task.items():
            if latencies:
                patterns[task] = {
                    "avg": statistics.mean(latencies),
                    "median": statistics.median(latencies),
                    "p90": sorted(latencies)[int(len(latencies) * 0.9)],
                    "min": min(latencies),
                    "max": max(latencies),
                    "samples": len(latencies),
                }
        
        return patterns
    
    def get_trend_analysis(self, window_hours: int = 24) -> Dict[str, Any]:
        """Analyze latency trends over time"""
        cutoff = datetime.utcnow() - timedelta(hours=window_hours)
        recent = [(ts, lat) for ts, lat in self.latency_trends if ts > cutoff]
        
        if not recent:
            return {"trend": "insufficient_data"}
        
        # Calculate moving averages
        hourly_avg = defaultdict(list)
        for ts, lat in recent:
            hour_key = ts.replace(minute=0, second=0, microsecond=0)
            hourly_avg[hour_key].append(lat)
        
        hourly_means = [
            (hour, statistics.mean(lats))
            for hour, lats in sorted(hourly_avg.items())
        ]
        
        if len(hourly_means) < 2:
            return {"trend": "insufficient_data"}
        
        # Simple trend detection
        first_half = hourly_means[:len(hourly_means)//2]
        second_half = hourly_means[len(hourly_means)//2:]
        
        first_avg = statistics.mean([lat for _, lat in first_half])
        second_avg = statistics.mean([lat for _, lat in second_half])
        
        change_pct = ((second_avg - first_avg) / first_avg) * 100
        
        return {
            "trend": "increasing" if change_pct > 5 else "decreasing" if change_pct < -5 else "stable",
            "change_percentage": change_pct,
            "current_avg": second_avg,
            "previous_avg": first_avg,
            "hourly_data": hourly_means,
        }