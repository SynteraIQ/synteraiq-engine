# Agent Core Documentation

## 🚀 Overview

The Agent Core module provides the foundational classes and types for building AI agents with enterprise-grade features including caching, retry logic, circuit breakers, metrics, tracing, and more.

## 📁 Structure

```
agents/core/
├── __init__.py           # Package exports
├── base_agent.py         # 🔒 LOCKED - Core BaseAgent class
├── agent_types.py        # Agent type enumeration
└── README.md            # This file
```

**Note**: The orchestration functionality has moved to the more powerful `/orchestrator` module. This core module now focuses on agent definitions while `/orchestrator` handles execution.

## 🎯 Quick Start

### Basic Agent Implementation

```python
from agents.core import BaseAgent, AgentRequest, AgentResponse, AgentType, AgentCapability

class MyCustomAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="my_agent",
            agent_type=AgentType.DATA_PROCESSOR,
            description="Processes data intelligently",
            config={
                "cache_enabled": True,
                "timeout_s": 30,
                "max_retries": 3
            }
        )
        
        # Define capabilities
        self.add_capability(AgentCapability(
            name="process_data",
            description="Process input data",
            input_schema={"data": "string"},
            output_schema={"result": "object"}
        ))
    
    async def _setup(self):
        """Initialize agent resources"""
        # Load models, connect to services, etc.
        pass
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process the request"""
        # Your business logic here
        result = await self._process_data(request.context)
        
        return self.response(
            result=result,
            confidence=0.95,
            reasoning="Processed successfully"
        )
```

### Using the Agent

```python
# Initialize
agent = MyCustomAgent()
await agent.initialize()

# Create request
request = AgentRequest(
    context="Process this data",
    task_type="process_data",
    parameters={"format": "json"}
)

# Execute
response = await agent.execute(request)

if response.is_successful():
    print(f"Result: {response.result}")
    print(f"Confidence: {response.confidence}")
```

## 🛠️ Core Features

### 1. Request/Response Model

```python
# Flexible context types
request = AgentRequest(
    context="string context",  # or dict, or Mapping
    task_type="task_name",
    parameters={...},
    metadata={"bypass_cache": True},  # Optional metadata
    priority=Priority.HIGH  # Request priority
)

# Rich response
response = AgentResponse(
    result=data,
    confidence=0.95,
    reasoning="Explanation",
    metadata={...},
    warnings=["Warning 1"]
)
```

### 2. Caching

```python
config = {
    "cache_enabled": True,
    "cache_maxsize": 100,
    "cache_ttl": 3600  # 1 hour
}

# Bypass cache for specific request
request.metadata = {"bypass_cache": True}
```

### 3. Retry & Circuit Breaker

```python
config = {
    "max_retries": 3,
    "retry_delay": 1.0,
    "retry_jitter": 0.3,  # 30% jitter
    "circuit_breaker_threshold": 5,
    "circuit_breaker_timeout": 60
}
```

### 4. Dependency Injection

```python
# Global dependencies
agent.inject("llm", openai_client)
agent.inject("db", database)

# Request-scoped dependencies
with agent.use_dependencies(
    llm=mock_llm,
    tracer=request_tracer
):
    response = await agent.execute(request)

# In agent's process method
llm = self.get_dependency("llm")
db = self.get_dependency("db", default=None)
```

### 5. Middleware Pipeline

```python
# Sync middleware
def add_auth(request: AgentRequest) -> AgentRequest:
    request.metadata["auth"] = "token"
    return request

# Async middleware
async def validate(request: AgentRequest) -> AgentRequest:
    await validate_request(request)
    return request

# Register
agent.add_pre_processor(add_auth)
agent.add_pre_processor(validate)
agent.add_post_processor(enrich_response)
```

### 6. Batch Processing

```python
config = {"supports_batch": True, "batch_size": 10}

# Process multiple requests with concurrency control
requests = [req1, req2, req3, ...]
responses = await agent.process_batch(requests)
```

### 7. Metrics & Monitoring

```python
# Get detailed metrics
metrics = agent.get_metrics()
# {
#   "overall": {
#     "count": 1000,
#     "errors": 5,
#     "cache_hits": 200,
#     "avg_time": 0.045,
#     "p50": 0.042,
#     "p95": 0.089
#   },
#   "task_name": {...}
# }

# Prometheus export
prometheus_metrics = agent.dump_metrics()
# Returns flat dict ready for Prometheus
```

### 8. OpenTelemetry Tracing

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)
agent.inject("tracer", tracer)

# All requests automatically traced
# Span: agent.{name}.{task_type}
```

### 9. Structured Logging

```python
# Automatic request ID generation
# All logs include: req_id, agent, task

# Example log output:
# INFO [req_id=a3b2c1d4e5f6, agent=my_agent, task=process_data] Start
# INFO [req_id=a3b2c1d4e5f6, agent=my_agent, task=process_data] Done (ms=45)
```

## 📊 Configuration Reference

```python
config = {
    # Caching
    "cache_enabled": bool,          # Enable caching (default: False)
    "cache_maxsize": int,           # Max cache entries (default: 100)
    "cache_ttl": int,               # TTL in seconds (default: 3600)
    
    # Retry Logic
    "max_retries": int,             # Max retry attempts (default: 3)
    "retry_delay": float,           # Base delay in seconds (default: 1.0)
    "retry_jitter": float,          # Jitter factor 0-1 (default: 0.3)
    "timeout_s": int,               # Request timeout (default: 60)
    
    # Circuit Breaker
    "circuit_breaker_threshold": int,  # Failure threshold (default: 5)
    "circuit_breaker_timeout": int,    # Recovery timeout (default: 60)
    
    # Batch Processing
    "supports_batch": bool,         # Enable batch support (default: False)
    "batch_size": int,              # Max concurrent batch (default: 10)
    
    # Model/Version
    "model_id": str,                # Model identifier for cache keys
    "version": str,                 # Agent version
}
```

## 🔒 Production Best Practices

### 1. Always Initialize

```python
agent = MyAgent()
await agent.initialize()  # Required before first use
```

### 2. Handle Errors Gracefully

```python
response = await agent.execute(request)

if not response.is_successful():
    logger.error(f"Agent failed: {response.error}")
    # Handle error...
else:
    # Process result
    pass
```

### 3. Use Dependency Injection for Testing

```python
# Production
agent.inject("llm", production_llm)

# Testing
with agent.use_dependencies(llm=mock_llm):
    test_response = await agent.execute(test_request)
```

### 4. Monitor Performance

```python
# Periodic metrics collection
async def collect_metrics():
    while True:
        metrics = agent.dump_metrics()
        await push_to_prometheus(metrics)
        await asyncio.sleep(60)
```

### 5. Implement Capabilities Properly

```python
class MyAgent(BaseAgent):
    def __init__(self):
        super().__init__(...)
        
        # Define all capabilities upfront
        self.add_capability(AgentCapability(
            name="task1",
            description="...",
            input_schema={...},
            output_schema={...},
            timeout=30.0  # Task-specific timeout
        ))
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        # Route based on task_type
        if request.task_type == "task1":
            return await self._handle_task1(request)
        # ...
```

## 🧪 Testing

### Unit Testing

```python
import pytest
from unittest.mock import AsyncMock

@pytest.mark.asyncio
async def test_agent():
    # Create agent with test config
    agent = MyAgent()
    agent.config["cache_enabled"] = False
    
    # Mock dependencies
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = "test result"
    
    with agent.use_dependencies(llm=mock_llm):
        request = AgentRequest(
            context="test",
            task_type="process",
            parameters={}
        )
        
        response = await agent.execute(request)
        
        assert response.is_successful()
        assert response.result == "expected"
        mock_llm.complete.assert_called_once()
```

### Integration Testing

```python
@pytest.mark.integration
async def test_agent_with_cache():
    agent = MyAgent()
    await agent.initialize()
    
    # First call - cache miss
    response1 = await agent.execute(request)
    assert not response1.cached
    
    # Second call - cache hit
    response2 = await agent.execute(request)
    assert response2.cached
    assert response2.result == response1.result
```

## 🚨 Troubleshooting

### Issue: Circuit Breaker Opens Frequently

```python
# Increase thresholds
config = {
    "circuit_breaker_threshold": 10,  # More failures allowed
    "circuit_breaker_timeout": 30,    # Faster recovery
    "timeout_s": 120                  # Longer timeout
}
```

### Issue: Cache Not Working

```python
# Check configuration
assert agent.config["cache_enabled"] == True

# Check if requests are identical
key1 = agent._get_cache_key(request1)
key2 = agent._get_cache_key(request2)
assert key1 == key2  # Should match for cache hit

# Force bypass for debugging
request.metadata = {"bypass_cache": True}
```

### Issue: Memory Growth

```python
# Limit cache size
config = {"cache_maxsize": 50}

# Clear cache periodically
await agent.clear_cache()

# Reset agent state
await agent.reset()
```

## 📈 Performance Tuning

### For High Throughput

```python
config = {
    "cache_enabled": True,
    "cache_maxsize": 500,
    "batch_size": 20,  # Higher concurrency
    "timeout_s": 30,    # Lower timeout
    "max_retries": 1    # Fewer retries
}
```

### For Reliability

```python
config = {
    "max_retries": 5,
    "retry_delay": 2.0,
    "retry_jitter": 0.5,
    "circuit_breaker_threshold": 3,
    "timeout_s": 120
}
```

### For Low Latency

```python
config = {
    "cache_enabled": True,
    "cache_ttl": 7200,  # Longer TTL
    "timeout_s": 10,     # Strict timeout
    "max_retries": 0     # No retries
}
```

## 🔗 Related Components

- **CostEstimatorAgent**: Example implementation for cost extraction
- **AutoFillAgent**: Document field extraction agent
- **Orchestrator Module**: Advanced execution engine at `/orchestrator` (replaces old AgentOrchestrator)

## 📝 License

Copyright © 2024 SynteraIQ. All rights reserved.

---

**Note**: The `base_agent.py` file is **LOCKED** and should not be modified without team approval. All enhancements should be discussed and reviewed before implementation.