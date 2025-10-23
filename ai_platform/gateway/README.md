# LLM Gateway Layer

**Purpose**: Intelligent LLM request routing, caching, and cost management

## Consolidates
- ✅ `llm/` (client, router, providers) - CORE
- ✅ `llm/metrics/` → `budget/`
- ❌ `core_ai/llm/` → Removed (llm/ is better)

## Files to Add

**Router**:
- [ ] `router/intelligent_router.py` - From llm/router.py
- [ ] `router/routing_strategy.py` - Task-based routing
- [ ] `router/fallback_handler.py` - Fallback chain
- [ ] `router/load_balancer.py` - Multi-instance balancing

**Providers**:
- [ ] `providers/base_provider.py` - From llm/base.py
- [ ] `providers/openai_provider.py` - From llm/providers/
- [ ] `providers/claude_provider.py` - From llm/providers/
- [ ] `providers/bedrock_provider.py` - From llm/providers/
- [ ] `providers/litellm_provider.py` - From core_ai/llm/litellm/

**Cache**:
- [ ] `cache/semantic_cache.py` - Similar query caching
- [ ] `cache/response_cache.py` - Exact match caching
- [ ] `cache/cache_strategy.py` - Cache invalidation

**Guardrails**:
- [ ] `guardrails/input_validator.py` - Input sanitization
- [ ] `guardrails/output_filter.py` - PII detection
- [ ] `guardrails/content_safety.py` - Harmful content check
- [ ] `guardrails/policy_enforcer.py` - Policy compliance

**Budget**:
- [ ] `budget/cost_calculator.py` - From llm/metrics/cost_tracker.py
- [ ] `budget/budget_enforcer.py` - From llm/metrics/budget.py
- [ ] `budget/quota_manager.py` - Per-user/workspace quotas

**Streaming**:
- [ ] `streaming/stream_manager.py` - Streaming responses
- [ ] `streaming/chunk_processor.py` - Process chunks
- [ ] `streaming/sse_formatter.py` - SSE format

## Dependencies
- ai_platform.core (parsing)
- ai_platform.observability

