"""
Example: Using BedrockProvider as a drop-in replacement for OpenAIProvider in AskIQ

This shows how to modify the AskIQ service to use Bedrock instead of OpenAI
with minimal changes to the existing code. Now using LangChain AWS integration!
"""

import os
from llm.providers.bedrock import BedrockProvider
from llm.base import LLMRequest, LLMMessage

def create_bedrock_provider():
    """Create a Bedrock provider with AWS credentials using LangChain"""
    # Option 1: Using environment variables (recommended)
    config = {
        "region": os.getenv("AWS_REGION", "us-east-1"),
        "aws_access_key_id": os.getenv("AWS_ACCESS_KEY_ID"),
        "aws_secret_access_key": os.getenv("AWS_SECRET_ACCESS_KEY"),
        "aws_session_token": os.getenv("AWS_SESSION_TOKEN"),  # Optional for temporary credentials
        "default_model": "anthropic.claude-3-sonnet-20240229-v1:0",
        "embedding_model": "amazon.titan-embed-text-v1"
    }
    
    return BedrockProvider(api_key="bedrock", config=config)

def create_openai_provider():
    """Original OpenAI provider for comparison"""
    from llm.providers.openai import OpenAIProvider
    return OpenAIProvider(api_key=os.getenv("OPENAI_API_KEY", ""))

# Example of how to modify AskIQ's _generate_answer method:
def modified_generate_answer_example():
    """
    This shows the minimal changes needed in AskIQ's _generate_answer method
    to switch from OpenAI to Bedrock.
    """
    
    # ORIGINAL CODE (lines 344-349 in ask_iq.py):
    # from llm.providers.openai import OpenAIProvider
    # from llm.base import LLMRequest, LLMMessage
    # llm_provider = OpenAIProvider(api_key=os.getenv("OPENAI_API_KEY", ""))
    
    # MODIFIED CODE - just change the import and provider creation:
    from llm.providers.bedrock import BedrockProvider  # Changed import
    from llm.base import LLMRequest, LLMMessage
    
    # Create Bedrock provider instead of OpenAI
    llm_provider = BedrockProvider(
        api_key="bedrock",  # Not used, but required for interface compatibility
        config={
            "region": os.getenv("AWS_REGION", "us-east-1"),
            "aws_access_key_id": os.getenv("AWS_ACCESS_KEY_ID"),
            "aws_secret_access_key": os.getenv("AWS_SECRET_ACCESS_KEY"),
            "default_model": "anthropic.claude-3-sonnet-20240229-v1:0"
        }
    )
    
    # The rest of the code remains exactly the same!
    # The LLMRequest, LLMMessage, and llm_provider.complete() calls
    # work identically with both providers.
    
    return llm_provider

# Example usage:
async def example_usage():
    """Example of using the Bedrock provider"""
    
    # Create provider
    provider = create_bedrock_provider()
    
    # Create request (same as OpenAI)
    request = LLMRequest(
        messages=[
            LLMMessage(role="user", content="Hello, how are you?")
        ],
        model="anthropic.claude-3-sonnet-20240229-v1:0",
        max_tokens=100,
        temperature=0.7
    )
    
    # Make the call (same interface as OpenAI)
    response = await provider.complete(request)
    
    print(f"Response: {response.content}")
    print(f"Model: {response.model}")
    print(f"Provider: {response.provider}")
    print(f"Tokens: {response.total_tokens}")
    print(f"Cost: ${response.cost_usd:.6f}")

if __name__ == "__main__":
    import asyncio
    asyncio.run(example_usage())

