"""
Test streaming chat functionality for LLM providers
"""

import asyncio
import os
import argparse
import sys
from core_ai.llm import OpenAILLM, BedrockLLM, LLMRequest


async def test_openai_streaming():
    """Test streaming with OpenAI"""
    print("Testing OpenAI streaming...")
    
    # Get API key from environment
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("  ERROR: OPENAI_API_KEY not found in environment")
        return False
    
    try:
        # Initialize OpenAI LLM
        llm = OpenAILLM(api_key=api_key)
        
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
        print(f"  ERROR: OpenAI streaming test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_bedrock_streaming():
    """Test streaming with Bedrock"""
    print("Testing Bedrock streaming...")
    
    try:
        # Initialize Bedrock LLM
        llm = BedrockLLM(config={"region_name": "us-east-1"})
        
        # Test streaming generation
        request = LLMRequest(
            prompt="Write a haiku about artificial intelligence.",
            temperature=0.7,
            max_tokens=100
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
        print(f"  ERROR: Bedrock streaming test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_streaming_with_system_prompt():
    """Test streaming with system prompt"""
    print("Testing streaming with system prompt...")
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("  ERROR: OPENAI_API_KEY not found in environment")
        return False
    
    try:
        llm = OpenAILLM(
            api_key=api_key,
            config={
                "base_url": "http://localhost:4000/v1",
                "model": "claude-v3-sonnet-bedrock"
            }
        )
        
        request = LLMRequest(
            prompt="Explain quantum computing in simple terms.",
            system_prompt="You are a science teacher. Explain complex concepts in simple, easy-to-understand language. Use analogies when helpful.",
            temperature=0.6,
            max_tokens=300
        )
        
        print("  Streaming response with system prompt:")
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
        print(f"  ERROR: Streaming with system prompt test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_streaming_performance():
    """Test streaming performance and timing"""
    print("Testing streaming performance...")
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("  ERROR: OPENAI_API_KEY not found in environment")
        return False
    
    try:
        llm = OpenAILLM(api_key=api_key)
        
        request = LLMRequest(
            prompt="Count from 1 to 10, explaining each number with a fun fact.",
            temperature=0.5,
            max_tokens=500
        )
        
        print("  Streaming performance test:")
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
        print(f"  ERROR: Streaming performance test failed: {str(e)}")
        print("  Status: FAIL")
        return False


def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="Test streaming chat functionality for LLM providers",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python core_ai/test/llm/test_stream_chat.py                    # Run all tests
  python core_ai/test/llm/test_stream_chat.py --model openai     # Test only OpenAI
  python core_ai/test/llm/test_stream_chat.py --model bedrock    # Test only Bedrock
  python core_ai/test/llm/test_stream_chat.py --model all        # Test all models (default)
        """
    )
    
    parser.add_argument(
        "--model",
        choices=["openai", "bedrock", "all"],
        default="all",
        help="Which model to test: openai, bedrock, or all (default: all)"
    )
    
    return parser.parse_args()


async def main():
    """Run streaming tests based on command line arguments"""
    args = parse_arguments()
    
    print("Core AI Streaming Tests")
    print("=" * 50)
    print(f"Model selection: {args.model.upper()}")
    print("=" * 50)
    
    results = []
    
    # Test based on model selection
    if args.model in ["openai", "all"]:
        results.append(await test_openai_streaming())
        print()
    
    if args.model in ["bedrock", "all"]:
        results.append(await test_bedrock_streaming())
        print()
    
    # Test streaming with system prompt (only with OpenAI for now)
    if args.model in ["openai", "all"]:
        results.append(await test_streaming_with_system_prompt())
        print()
    
    # Test streaming performance (only with OpenAI for now)
    if args.model in ["openai", "all"]:
        results.append(await test_streaming_performance())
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
