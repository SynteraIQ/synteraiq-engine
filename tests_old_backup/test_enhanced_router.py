#!/usr/bin/env python3
"""
Test Enhanced Router Functionality
Tests caching, EWMA, deduplication, JSON self-healing, and parallel execution
"""

import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

from llm.router import (
    IntelligentRouter,
    RoutingCriteria,
    TaskType,
    EWMA,
    TTLCache,
    RequestDeduplicator
)
from llm.base import LLMRequest, LLMResponse, LLMMessage


async def test_ewma_tracking():
    """Test EWMA latency tracking"""
    print("\n=== Testing EWMA Latency Tracking ===")
    
    ewma = EWMA(alpha=0.3)
    
    # Add values
    await ewma.add(1.0)
    assert abs(ewma.get() - 1.0) < 0.01
    
    await ewma.add(2.0)
    # Should be: 0.3 * 2.0 + 0.7 * 1.0 = 1.3
    assert abs(ewma.get() - 1.3) < 0.01
    
    await ewma.add(3.0)
    # Should be: 0.3 * 3.0 + 0.7 * 1.3 = 1.81
    assert abs(ewma.get() - 1.81) < 0.01
    
    print("✅ EWMA correctly tracks weighted average")


async def test_ttl_cache():
    """Test TTL cache with eviction"""
    print("\n=== Testing TTL Cache ===")
    
    cache = TTLCache(ttl=1, maxsize=2)
    
    # Test basic caching
    response1 = LLMResponse(
        content="test1",
        model="gpt-4",
        provider="openai",
        cost_usd=0.01
    )
    
    await cache.set("key1", response1)
    cached = await cache.get("key1")
    assert cached is not None
    assert cached.content == "test1"
    assert cached.cached == True
    print("✅ Cache stores and retrieves responses")
    
    # Test expiration
    await asyncio.sleep(1.1)
    expired = await cache.get("key1")
    assert expired is None
    print("✅ Cache expires entries after TTL")
    
    # Test eviction
    cache = TTLCache(ttl=10, maxsize=2)
    await cache.set("key1", response1)
    await cache.set("key2", response1)
    await cache.set("key3", response1)  # Should evict key1
    
    assert await cache.get("key1") is None
    assert await cache.get("key2") is not None
    assert await cache.get("key3") is not None
    print("✅ Cache evicts oldest entries when full")
    
    # Test hit rate
    cache = TTLCache(ttl=10, maxsize=10)
    await cache.set("key1", response1)
    await cache.get("key1")  # Hit
    await cache.get("key2")  # Miss
    await cache.get("key1")  # Hit
    
    assert cache.hit_rate == 2/3  # 2 hits, 1 miss
    print(f"✅ Cache tracks hit rate: {cache.hit_rate:.1%}")


async def test_request_deduplication():
    """Test request deduplication"""
    print("\n=== Testing Request Deduplication ===")
    
    dedup = RequestDeduplicator()
    call_count = 0
    
    async def slow_operation():
        nonlocal call_count
        call_count += 1
        await asyncio.sleep(0.1)
        return f"result-{call_count}"
    
    # Launch multiple identical requests
    tasks = [
        dedup.dedupe("same-key", slow_operation),
        dedup.dedupe("same-key", slow_operation),
        dedup.dedupe("same-key", slow_operation),
    ]
    
    results = await asyncio.gather(*tasks)
    
    # All should get same result
    assert all(r == "result-1" for r in results)
    assert call_count == 1  # Only called once
    print("✅ Deduplicator prevents duplicate requests")
    
    # Different key should trigger new call
    result2 = await dedup.dedupe("different-key", slow_operation)
    assert result2 == "result-2"
    assert call_count == 2
    print("✅ Different keys trigger separate requests")


async def test_json_self_healing():
    """Test JSON self-healing functionality"""
    print("\n=== Testing JSON Self-Healing ===")
    
    # Mock providers
    mock_provider = AsyncMock()
    mock_provider.name = "openai"
    mock_provider.is_healthy = True
    
    providers = {"openai": mock_provider}
    router = IntelligentRouter(providers)
    
    # First response with invalid JSON
    mock_provider.chat.side_effect = [
        LLMResponse(
            content="Here is the JSON: ```json\n{invalid json}\n```",
            model="gpt-4",
            provider="openai"
        ),
        # Self-heal response
        LLMResponse(
            content='{"valid": "json", "fixed": true}',
            model="gpt-4",
            provider="openai"
        )
    ]
    
    criteria = RoutingCriteria(
        task_type=TaskType.EXTRACTION,
        context_length=100,
        structured_output=True
    )
    
    request = LLMRequest(
        prompt="Extract data",
        response_format={"type": "json_object"}
    )
    
    response = await router._ensure_valid_json(
        mock_provider,
        request,
        mock_provider.chat.side_effect[0]
    )
    
    # Should have valid JSON after self-heal
    assert response.metadata.get("json") == {"valid": "json", "fixed": true}
    assert response.metadata.get("self_healed") == True
    print("✅ JSON self-healing fixes invalid responses")


async def test_routing_with_compliance():
    """Test compliance-based routing"""
    print("\n=== Testing Compliance Routing ===")
    
    # Mock providers
    claude_provider = MagicMock()
    claude_provider.name = "claude"
    claude_provider.is_healthy = True
    
    openai_provider = MagicMock()
    openai_provider.name = "openai"
    openai_provider.is_healthy = True
    
    providers = {
        "claude": claude_provider,
        "openai": openai_provider
    }
    
    router = IntelligentRouter(providers)
    
    # Test AWS-only compliance
    criteria = RoutingCriteria(
        task_type=TaskType.EXTRACTION,
        context_length=1000,
        compliance_hint="aws_only"
    )
    
    provider, model = router.route(criteria)
    assert provider.name == "claude"
    print("✅ AWS-only compliance routes to Claude")
    
    # Test Azure-only compliance
    criteria.compliance_hint = "azure_only"
    provider, model = router.route(criteria)
    assert provider.name == "openai"
    print("✅ Azure-only compliance routes to OpenAI")


async def test_parallel_execution():
    """Test parallel execution with racing"""
    print("\n=== Testing Parallel Execution ===")
    
    # Mock providers with different speeds
    fast_provider = AsyncMock()
    fast_provider.name = "openai"
    fast_provider.is_healthy = True
    
    slow_provider = AsyncMock()
    slow_provider.name = "claude"
    slow_provider.is_healthy = True
    
    async def fast_response(*args, **kwargs):
        await asyncio.sleep(0.1)
        return LLMResponse(
            content="fast response",
            model="gpt-4",
            provider="openai"
        )
    
    async def slow_response(*args, **kwargs):
        await asyncio.sleep(0.5)
        return LLMResponse(
            content="slow response",
            model="claude",
            provider="claude"
        )
    
    fast_provider.chat = fast_response
    slow_provider.chat = slow_response
    
    providers = {
        "openai": fast_provider,
        "claude": slow_provider
    }
    
    router = IntelligentRouter(providers)
    
    criteria = RoutingCriteria(
        task_type=TaskType.GENERATION,
        context_length=1000
    )
    
    request = LLMRequest(prompt="Generate text")
    
    start = time.time()
    response = await router.parallel_chat(criteria, request, max_parallel=2)
    elapsed = time.time() - start
    
    # Should get fast response
    assert response.content == "fast response"
    assert elapsed < 0.3  # Should not wait for slow provider
    print(f"✅ Parallel execution returns fastest response in {elapsed:.2f}s")


async def test_routing_stats():
    """Test routing statistics"""
    print("\n=== Testing Routing Statistics ===")
    
    mock_provider = MagicMock()
    mock_provider.name = "openai"
    mock_provider.is_healthy = True
    
    providers = {"openai": mock_provider}
    router = IntelligentRouter(providers)
    
    # Make some routing decisions
    for task_type in [TaskType.EXTRACTION, TaskType.GENERATION, TaskType.EXTRACTION]:
        criteria = RoutingCriteria(
            task_type=task_type,
            context_length=1000
        )
        router.route(criteria)
    
    stats = router.get_routing_stats()
    
    assert stats["total_requests"] == 3
    assert stats["by_task_type"]["extraction"] == 2
    assert stats["by_task_type"]["generation"] == 1
    assert "avg_cost" in stats
    assert "avg_latency" in stats
    
    print(f"✅ Router tracks statistics: {stats['total_requests']} requests")
    print(f"  By task: {stats['by_task_type']}")
    print(f"  Avg cost: ${stats['avg_cost']:.4f}")
    print(f"  Avg latency: {stats['avg_latency']:.0f}ms")


async def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("ENHANCED ROUTER TEST SUITE")
    print("="*60)
    
    try:
        await test_ewma_tracking()
        await test_ttl_cache()
        await test_request_deduplication()
        await test_json_self_healing()
        await test_routing_with_compliance()
        await test_parallel_execution()
        await test_routing_stats()
        
        print("\n" + "="*60)
        print("✅ ALL TESTS PASSED!")
        print("="*60)
        
        print("\n📊 FEATURE SUMMARY:")
        print("  ✓ EWMA latency tracking for dynamic routing")
        print("  ✓ TTL cache with LRU eviction")
        print("  ✓ Request deduplication")
        print("  ✓ JSON self-healing with retry")
        print("  ✓ Compliance-based routing")
        print("  ✓ Parallel execution with racing")
        print("  ✓ Comprehensive routing statistics")
        
    except AssertionError as e:
        print(f"\n❌ Test failed: {e}")
        raise
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())