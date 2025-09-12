"""
Test LiteLLM chat functionality (basic and streaming)
"""

import asyncio
import argparse
import sys
from core_ai.llm.litellm import LiteLLM
from core_ai.llm import LLMRequest


async def test_litellm_basic_chat(server_url: str, model: str):
    """Test basic chat with LiteLLM"""
    print("Testing LiteLLM basic chat...")
    
    try:
        # Initialize LiteLLM
        llm = LiteLLM(server_url=server_url, model=model)
        
        # Test health check
        is_healthy = await llm.health_check()
        print(f"  Health check: {'PASS' if is_healthy else 'FAIL'}")
        
        # Test basic generation
        request = LLMRequest(
            prompt="Hello! Can you tell me a short joke?",
            temperature=0.7,
            max_tokens=100
        )
        
        response = await llm.generate(request)
        
        print(f"  Response: {response.content}")
        print(f"  Model: {response.model}")
        print(f"  Response time: {response.response_time:.2f}s")
        print(f"  Usage: {response.usage}")
        print("  Status: PASS")
        
        return True
        
    except Exception as e:
        print(f"  ERROR: LiteLLM basic chat test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_litellm_streaming(server_url: str, model: str):
    """Test streaming with LiteLLM"""
    print("Testing LiteLLM streaming...")
    
    try:
        # Initialize LiteLLM
        llm = LiteLLM(server_url=server_url, model=model)
        
        # Test streaming generation
        request = LLMRequest(
            prompt="Write a short story about a robot learning to paint. Make it about 3 sentences.",
            temperature=0.8,
            max_tokens=200
        )
        
        print("  Streaming response:")
        print("  " + "-" * 48)
        
        full_response = ""
        async for chunk in llm.stream_generate(request):
            print(chunk, end="", flush=True)
            full_response += chunk
        
        print("\n  " + "-" * 48)
        print(f"  Complete response received ({len(full_response)} characters)")
        print("  Status: PASS")
        
        return True
        
    except Exception as e:
        print(f"  ERROR: LiteLLM streaming test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_litellm_system_prompt(server_url: str, model: str):
    """Test system prompt with LiteLLM"""
    print("Testing LiteLLM system prompt...")
    
    try:
        # Initialize LiteLLM
        llm = LiteLLM(server_url=server_url, model=model)
        
        request = LLMRequest(
            prompt="What is 2+2?",
            system_prompt="You are a helpful math tutor. Always explain your reasoning step by step.",
            temperature=0.3,
            max_tokens=150
        )
        
        response = await llm.generate(request)
        
        print(f"  Response with system prompt: {response.content}")
        print("  Status: PASS")
        return True
        
    except Exception as e:
        print(f"  ERROR: LiteLLM system prompt test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_litellm_performance(server_url: str, model: str):
    """Test LiteLLM performance and timing"""
    print("Testing LiteLLM performance...")
    
    try:
        # Initialize LiteLLM
        llm = LiteLLM(server_url=server_url, model=model)
        
        request = LLMRequest(
            prompt="Count from 1 to 5, explaining each number with a fun fact.",
            temperature=0.5,
            max_tokens=300
        )
        
        print("  Performance test:")
        print("  " + "-" * 48)
        
        import time
        start_time = time.time()
        first_token_time = None
        
        chunk_count = 0
        full_response = ""
        
        async for chunk in llm.stream_generate(request):
            if first_token_time is None:
                first_token_time = time.time()
                time_to_first_token = first_token_time - start_time
                print(f"  Time to first token: {time_to_first_token:.2f}s")
            
            print(chunk, end="", flush=True)
            full_response += chunk
            chunk_count += 1
        
        total_time = time.time() - start_time
        
        print("\n  " + "-" * 48)
        print(f"  Performance metrics:")
        print(f"    Total time: {total_time:.2f}s")
        print(f"    Chunks received: {chunk_count}")
        print(f"    Characters: {len(full_response)}")
        print(f"    Avg chars per second: {len(full_response)/total_time:.1f}")
        print("  Status: PASS")
        
        return True
        
    except Exception as e:
        print(f"  ERROR: LiteLLM performance test failed: {str(e)}")
        print("  Status: FAIL")
        return False


def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="Test LiteLLM chat functionality (basic and streaming)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python core_ai/test/llm/test_litellm_chat.py --server-url http://localhost:4000/v1 --model gpt-3.5-turbo
  python core_ai/test/llm/test_litellm_chat.py --server-url http://localhost:8000/v1 --model anthropic/claude-3-sonnet-20240229-v1:0
  python core_ai/test/llm/test_litellm_chat.py --server-url http://localhost:4000/v1 --model gpt-3.5-turbo --test basic
  python core_ai/test/llm/test_litellm_chat.py --server-url http://localhost:4000/v1 --model gpt-3.5-turbo --test stream
        """
    )
    
    parser.add_argument(
        "--server-url",
        required=True,
        help="LiteLLM server URL (e.g., http://localhost:4000/v1)"
    )
    
    parser.add_argument(
        "--model",
        required=True,
        help="Model name to use (e.g., gpt-3.5-turbo, anthropic/claude-3-sonnet-20240229-v1:0)"
    )
    
    parser.add_argument(
        "--test",
        choices=["basic", "stream", "all"],
        default="all",
        help="Which test to run: basic, stream, or all (default: all)"
    )
    
    return parser.parse_args()


async def main():
    """Run LiteLLM tests based on command line arguments"""
    args = parse_arguments()
    
    print("Core AI LiteLLM Tests")
    print("=" * 50)
    print(f"Server URL: {args.server_url}")
    print(f"Model: {args.model}")
    print(f"Test selection: {args.test.upper()}")
    print("=" * 50)
    
    results = []
    
    # Test based on selection
    if args.test in ["basic", "all"]:
        results.append(await test_litellm_basic_chat(args.server_url, args.model))
        print()
    
    if args.test in ["stream", "all"]:
        results.append(await test_litellm_streaming(args.server_url, args.model))
        print()
    
    # Additional tests for comprehensive testing
    if args.test == "all":
        results.append(await test_litellm_system_prompt(args.server_url, args.model))
        print()
        
        results.append(await test_litellm_performance(args.server_url, args.model))
        print()
    
    # Summary
    passed = sum(results)
    total = len(results)
    
    print("=" * 50)
    print(f"Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("All tests PASSED")
    else:
        print("Some tests FAILED - Check output above for details")
    print("=" * 50)
    
    # Exit with appropriate code
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    asyncio.run(main())
