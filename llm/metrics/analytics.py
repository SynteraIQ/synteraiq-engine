"""
Analytics for LLM Usage and Performance
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from collections import defaultdict
import statistics


class UsageAnalytics:
    """Analyze LLM usage patterns"""
    
    def __init__(self, cost_tracker):
        self.cost_tracker = cost_tracker
        
    def get_usage_trends(
        self,
        period_days: int = 30,
        granularity: str = "daily"
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Get usage trends over time"""
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=period_days)
        
        # Group records by time period
        if granularity == "hourly":
            time_buckets = defaultdict(lambda: defaultdict(float))
            for record in self.cost_tracker.records:
                if start_date <= record.timestamp <= end_date:
                    bucket = record.timestamp.replace(minute=0, second=0, microsecond=0)
                    time_buckets[bucket]["requests"] += 1
                    time_buckets[bucket]["tokens"] += record.total_tokens
                    time_buckets[bucket]["cost"] += record.cost
        elif granularity == "daily":
            time_buckets = defaultdict(lambda: defaultdict(float))
            for record in self.cost_tracker.records:
                if start_date <= record.timestamp <= end_date:
                    bucket = record.timestamp.date()
                    time_buckets[bucket]["requests"] += 1
                    time_buckets[bucket]["tokens"] += record.total_tokens
                    time_buckets[bucket]["cost"] += record.cost
        else:  # weekly
            time_buckets = defaultdict(lambda: defaultdict(float))
            for record in self.cost_tracker.records:
                if start_date <= record.timestamp <= end_date:
                    # Get start of week
                    days_since_monday = record.timestamp.weekday()
                    bucket = (record.timestamp - timedelta(days=days_since_monday)).date()
                    time_buckets[bucket]["requests"] += 1
                    time_buckets[bucket]["tokens"] += record.total_tokens
                    time_buckets[bucket]["cost"] += record.cost
        
        # Format results
        trends = []
        for time_key in sorted(time_buckets.keys()):
            data = time_buckets[time_key]
            trends.append({
                "period": time_key.isoformat() if hasattr(time_key, 'isoformat') else str(time_key),
                "requests": int(data["requests"]),
                "tokens": int(data["tokens"]),
                "cost": round(data["cost"], 4),
                "avg_tokens_per_request": int(data["tokens"] / data["requests"]) if data["requests"] > 0 else 0,
                "avg_cost_per_request": round(data["cost"] / data["requests"], 4) if data["requests"] > 0 else 0,
            })
        
        return {"trends": trends, "granularity": granularity, "period_days": period_days}
    
    def get_top_users(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get top users by cost"""
        user_costs = defaultdict(lambda: {
            "total_cost": 0,
            "total_requests": 0,
            "total_tokens": 0,
            "models_used": set()
        })
        
        for record in self.cost_tracker.records:
            if record.user_id:
                user_costs[record.user_id]["total_cost"] += record.cost
                user_costs[record.user_id]["total_requests"] += 1
                user_costs[record.user_id]["total_tokens"] += record.total_tokens
                user_costs[record.user_id]["models_used"].add(record.model)
        
        # Sort by cost and return top N
        sorted_users = sorted(
            user_costs.items(),
            key=lambda x: x[1]["total_cost"],
            reverse=True
        )[:limit]
        
        return [
            {
                "user_id": user_id,
                "total_cost": round(data["total_cost"], 4),
                "total_requests": data["total_requests"],
                "total_tokens": data["total_tokens"],
                "avg_cost_per_request": round(data["total_cost"] / data["total_requests"], 4),
                "models_used": list(data["models_used"]),
            }
            for user_id, data in sorted_users
        ]
    
    def get_task_analysis(self) -> Dict[str, Dict[str, Any]]:
        """Analyze usage by task type"""
        task_stats = defaultdict(lambda: {
            "requests": 0,
            "total_cost": 0,
            "total_tokens": 0,
            "total_latency": 0,
            "errors": 0,
            "models": defaultdict(int)
        })
        
        for record in self.cost_tracker.records:
            if record.task_type:
                stats = task_stats[record.task_type]
                stats["requests"] += 1
                stats["total_cost"] += record.cost
                stats["total_tokens"] += record.total_tokens
                stats["total_latency"] += record.latency_ms
                stats["models"][record.model] += 1
                if record.error:
                    stats["errors"] += 1
        
        # Calculate averages and format
        result = {}
        for task_type, stats in task_stats.items():
            if stats["requests"] > 0:
                result[task_type] = {
                    "requests": stats["requests"],
                    "total_cost": round(stats["total_cost"], 4),
                    "avg_cost": round(stats["total_cost"] / stats["requests"], 4),
                    "total_tokens": stats["total_tokens"],
                    "avg_tokens": int(stats["total_tokens"] / stats["requests"]),
                    "avg_latency_ms": int(stats["total_latency"] / stats["requests"]),
                    "error_rate": round(stats["errors"] / stats["requests"], 4),
                    "preferred_model": max(stats["models"].items(), key=lambda x: x[1])[0],
                    "model_distribution": dict(stats["models"])
                }
        
        return result
    
    def get_cost_breakdown(
        self,
        by: str = "model",
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Dict[str, float]]:
        """Get cost breakdown by various dimensions"""
        breakdown = defaultdict(lambda: {
            "cost": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "requests": 0
        })
        
        for record in self.cost_tracker.records:
            if start_date and record.timestamp < start_date:
                continue
            if end_date and record.timestamp > end_date:
                continue
            
            if by == "model":
                key = record.model
            elif by == "provider":
                key = record.provider
            elif by == "user":
                key = record.user_id or "anonymous"
            elif by == "task":
                key = record.task_type or "unspecified"
            else:
                key = "total"
            
            breakdown[key]["cost"] += record.cost
            breakdown[key]["input_tokens"] += record.input_tokens
            breakdown[key]["output_tokens"] += record.output_tokens
            breakdown[key]["requests"] += 1
        
        # Calculate percentages and averages
        total_cost = sum(b["cost"] for b in breakdown.values())
        
        result = {}
        for key, data in breakdown.items():
            result[key] = {
                "total_cost": round(data["cost"], 4),
                "cost_percentage": round((data["cost"] / total_cost * 100) if total_cost > 0 else 0, 2),
                "input_tokens": data["input_tokens"],
                "output_tokens": data["output_tokens"],
                "total_tokens": data["input_tokens"] + data["output_tokens"],
                "requests": data["requests"],
                "avg_cost_per_request": round(data["cost"] / data["requests"], 4) if data["requests"] > 0 else 0,
            }
        
        return result


class CostAnalytics:
    """Analyze costs and optimize spending"""
    
    def __init__(self, cost_tracker):
        self.cost_tracker = cost_tracker
        
    def get_cost_forecast(
        self,
        forecast_days: int = 30,
        method: str = "linear"
    ) -> Dict[str, Any]:
        """Forecast future costs based on historical data"""
        # Get last 30 days of data
        lookback_days = 30
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=lookback_days)
        
        # Calculate daily costs
        daily_costs = defaultdict(float)
        for record in self.cost_tracker.records:
            if start_date <= record.timestamp <= end_date:
                day = record.timestamp.date()
                daily_costs[day] += record.cost
        
        if not daily_costs:
            return {"error": "Insufficient data for forecast"}
        
        # Calculate trend
        costs = list(daily_costs.values())
        avg_daily_cost = statistics.mean(costs)
        
        if method == "linear":
            # Simple linear projection
            if len(costs) > 1:
                # Calculate daily growth rate
                growth_rate = (costs[-1] - costs[0]) / len(costs)
            else:
                growth_rate = 0
            
            forecast = []
            current_cost = costs[-1] if costs else avg_daily_cost
            
            for day in range(1, forecast_days + 1):
                projected_cost = current_cost + (growth_rate * day)
                forecast.append({
                    "day": day,
                    "projected_cost": round(max(0, projected_cost), 4)
                })
            
            total_forecast = sum(f["projected_cost"] for f in forecast)
            
        elif method == "average":
            # Use simple average
            forecast = [
                {"day": day, "projected_cost": round(avg_daily_cost, 4)}
                for day in range(1, forecast_days + 1)
            ]
            total_forecast = avg_daily_cost * forecast_days
        
        else:
            return {"error": f"Unknown forecast method: {method}"}
        
        return {
            "method": method,
            "forecast_days": forecast_days,
            "historical_avg_daily": round(avg_daily_cost, 4),
            "projected_total": round(total_forecast, 2),
            "daily_forecast": forecast,
            "confidence": "medium",  # Could be calculated based on variance
        }
    
    def get_optimization_recommendations(self) -> List[Dict[str, Any]]:
        """Get cost optimization recommendations"""
        recommendations = []
        
        # Analyze model usage vs cost
        model_stats = self.cost_tracker.get_model_comparison()
        
        # 1. Check for expensive model overuse
        for model, stats in model_stats.items():
            if "gpt-4" in model or "claude-3-opus" in model:
                if stats.get("request_count", 0) > 100:
                    cheaper_alternative = "gpt-4o-mini" if "gpt" in model else "claude-3-5-haiku"
                    potential_savings = stats["total_cost"] * 0.7  # Rough estimate
                    
                    recommendations.append({
                        "type": "model_optimization",
                        "priority": "high",
                        "recommendation": f"Consider using {cheaper_alternative} instead of {model} for simple tasks",
                        "potential_savings": round(potential_savings, 2),
                        "affected_requests": stats["request_count"],
                    })
        
        # 2. Check for high error rates
        for model, stats in model_stats.items():
            error_rate = stats.get("error_rate", 0)
            if error_rate > 0.05:  # More than 5% errors
                wasted_cost = stats["total_cost"] * error_rate
                recommendations.append({
                    "type": "error_reduction",
                    "priority": "medium",
                    "recommendation": f"High error rate ({error_rate:.1%}) for {model}. Investigate and fix to reduce wasted spend.",
                    "potential_savings": round(wasted_cost, 2),
                    "affected_requests": int(stats["request_count"] * error_rate),
                })
        
        # 3. Check cache utilization
        total_requests = sum(s.get("request_count", 0) for s in model_stats.values())
        total_cache_hits = sum(s.get("cache_hits", 0) for s in model_stats.values())
        
        if total_requests > 100 and total_cache_hits / total_requests < 0.1:
            avg_cost_per_request = sum(s["total_cost"] for s in model_stats.values()) / total_requests
            potential_cache_hits = total_requests * 0.2  # Assume 20% could be cached
            potential_savings = potential_cache_hits * avg_cost_per_request
            
            recommendations.append({
                "type": "caching",
                "priority": "medium",
                "recommendation": "Low cache hit rate. Implement better caching strategies for repeated queries.",
                "potential_savings": round(potential_savings, 2),
                "current_cache_rate": round(total_cache_hits / total_requests, 3),
                "target_cache_rate": 0.2,
            })
        
        # 4. Check for token optimization opportunities
        for model, stats in model_stats.items():
            avg_tokens = stats.get("avg_tokens_per_request", 0)
            if avg_tokens > 2000:
                recommendations.append({
                    "type": "token_optimization",
                    "priority": "low",
                    "recommendation": f"High average token usage ({avg_tokens}) for {model}. Consider prompt optimization.",
                    "potential_savings": round(stats["total_cost"] * 0.1, 2),  # Assume 10% reduction possible
                    "optimization_target": "Reduce prompts, use compression, or batch similar requests",
                })
        
        # Sort by potential savings
        recommendations.sort(key=lambda x: x.get("potential_savings", 0), reverse=True)
        
        return recommendations


class ModelComparison:
    """Compare model performance and costs"""
    
    def __init__(self, cost_tracker, performance_monitor):
        self.cost_tracker = cost_tracker
        self.performance_monitor = performance_monitor
        
    def get_model_comparison_matrix(self) -> Dict[str, Dict[str, Any]]:
        """Get comprehensive model comparison"""
        model_stats = self.cost_tracker.get_model_comparison()
        performance_stats = self.performance_monitor.get_performance_summary()
        
        comparison = {}
        
        for model in set(list(model_stats.keys()) + list(performance_stats.keys())):
            cost_data = model_stats.get(model, {})
            perf_data = performance_stats.get(model, {})
            
            comparison[model] = {
                # Cost metrics
                "total_cost": cost_data.get("total_cost", 0),
                "avg_cost_per_request": cost_data.get("avg_cost_per_request", 0),
                "cost_per_1k_tokens": round(
                    (cost_data.get("total_cost", 0) / cost_data.get("total_tokens", 1)) * 1000, 4
                ) if cost_data.get("total_tokens", 0) > 0 else 0,
                
                # Performance metrics
                "avg_latency_ms": cost_data.get("avg_latency", 0),
                "p95_latency_ms": perf_data.get("latency", {}).get("p95", 0),
                "availability": perf_data.get("availability", 0),
                "error_rate": cost_data.get("error_rate", 0),
                
                # Usage metrics
                "request_count": cost_data.get("request_count", 0),
                "total_tokens": cost_data.get("total_tokens", 0),
                "cache_hit_rate": cost_data.get("cache_hit_rate", 0),
                
                # Efficiency score (composite metric)
                "efficiency_score": self._calculate_efficiency_score(cost_data, perf_data),
            }
        
        return comparison
    
    def _calculate_efficiency_score(
        self,
        cost_data: Dict[str, Any],
        perf_data: Dict[str, Any]
    ) -> float:
        """Calculate efficiency score (0-100)"""
        score = 50.0  # Base score
        
        # Cost efficiency (lower is better)
        avg_cost = cost_data.get("avg_cost_per_request", 0)
        if avg_cost > 0:
            if avg_cost < 0.01:
                score += 20
            elif avg_cost < 0.05:
                score += 10
            else:
                score -= 10
        
        # Latency (lower is better)
        avg_latency = cost_data.get("avg_latency", 0)
        if avg_latency > 0:
            if avg_latency < 500:
                score += 15
            elif avg_latency < 1000:
                score += 5
            else:
                score -= 5
        
        # Error rate (lower is better)
        error_rate = cost_data.get("error_rate", 0)
        if error_rate < 0.01:
            score += 10
        elif error_rate < 0.05:
            score += 5
        else:
            score -= 10
        
        # Cache hit rate (higher is better)
        cache_rate = cost_data.get("cache_hit_rate", 0)
        score += cache_rate * 10  # Up to 10 points for 100% cache rate
        
        return min(100, max(0, score))