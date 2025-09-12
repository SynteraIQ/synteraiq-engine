"""
Test basic chat functionality for LLM providers
"""

import asyncio
import os
import argparse
import sys
from core_ai.llm import OpenAILLM, BedrockLLM, LLMRequest


async def test_openai_basic_chat():
    """Test basic chat with OpenAI"""
    print("Testing OpenAI basic chat...")
    
    # Get API key from environment
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("  ERROR: OPENAI_API_KEY not found in environment")
        return False
    
    try:
        # Initialize OpenAI LLM
        llm = OpenAILLM(api_key="")
        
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
        print(f"  ERROR: OpenAI test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_bedrock_basic_chat():
    """Test basic chat with Bedrock"""
    print("Testing Bedrock basic chat...")
    
    try:
        # Initialize Bedrock LLM (uses AWS credentials from environment)
        llm = BedrockLLM(config={"region_name": "us-east-1"})
        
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
        print(f"  ERROR: Bedrock test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_litellm_basic_chat(litellm_url: str):
    """Test basic chat with LiteLLM server"""
    print("Testing LiteLLM basic chat...")
    
    try:
        # Test OpenAI through LiteLLM
        llm = OpenAILLM(
            config={
                "base_url": litellm_url,
                "model": "gpt-3.5-turbo"
            }
        )
        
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
        print(f"  ERROR: LiteLLM test failed: {str(e)}")
        print("  Status: FAIL")
        return False


async def test_system_prompt():
    """Test system prompt functionality"""
    print("Testing system prompt...")
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("  ERROR: OPENAI_API_KEY not found in environment")
        return False
    
    try:
        llm = OpenAILLM(api_key=api_key)
        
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
        print(f"  ERROR: System prompt test failed: {str(e)}")
        print("  Status: FAIL")
        return False


def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="Test basic chat functionality for LLM providers",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python core_ai/test/llm/test_basic_chat.py                    # Run all tests
  python core_ai/test/llm/test_basic_chat.py --model openai     # Test only OpenAI
  python core_ai/test/llm/test_basic_chat.py --model bedrock    # Test only Bedrock
  python core_ai/test/llm/test_basic_chat.py --model litellm    # Test only LiteLLM
  python core_ai/test/llm/test_basic_chat.py --model all        # Test all models (default)
  python core_ai/test/llm/test_basic_chat.py --model litellm --litellm-url http://localhost:8000/v1
        """
    )
    
    parser.add_argument(
        "--model",
        choices=["openai", "bedrock", "litellm", "all"],
        default="all",
        help="Which model to test: openai, bedrock, litellm, or all (default: all)"
    )
    
    parser.add_argument(
        "--litellm-url",
        default="http://localhost:4000/v1",
        help="LiteLLM server URL (default: http://localhost:4000/v1)"
    )
    
    return parser.parse_args()


async def main():
    """Run basic chat tests based on command line arguments"""
    args = parse_arguments()
    
    print("Core AI Basic Chat Tests")
    print("=" * 50)
    print(f"Model selection: {args.model.upper()}")
    print("=" * 50)
    
    results = []
    
    # Test based on model selection
    if args.model in ["openai", "all"]:
        results.append(await test_openai_basic_chat())
        print()
    
    if args.model in ["bedrock", "all"]:
        results.append(await test_bedrock_basic_chat())
        print()
    
    if args.model in ["litellm", "all"]:
        results.append(await test_litellm_basic_chat(args.litellm_url))
        print()
    
    # Test system prompt (only with OpenAI for now)
    if args.model in ["openai", "all"]:
        results.append(await test_system_prompt())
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
