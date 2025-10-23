# Core AI Module

A clean, async/await interface for LLM providers using LangChain. This module provides a simplified interface with only two main methods: `generate` and `stream_generate`.

## Features

- **Clean Interface**: Only exposes `generate` and `stream_generate` methods
- **Async/Await**: Full async support for better performance
- **LangChain Integration**: Built on top of LangChain for reliability
- **Multiple Providers**: Support for OpenAI and AWS Bedrock
- **Streaming**: Real-time streaming responses
- **System Prompts**: Support for system-level instructions
- **Health Checks**: Built-in health monitoring

## Quick Start

### Installation

The required dependencies are already in `requirements.txt`:

```bash
pip install -r requirements.txt
```

### Basic Usage

```python
import asyncio
from core_ai import OpenAILLM, LLMRequest

async def main():
    # Initialize OpenAI LLM
    llm = OpenAILLM(api_key="your-api-key")
    
    # Generate a response
    request = LLMRequest(
        prompt="Hello, how are you?",
        temperature=0.7,
        max_tokens=100
    )
    
    response = await llm.generate(request)
    print(response.content)

asyncio.run(main())
```

### Streaming Usage

```python
import asyncio
from core_ai import OpenAILLM, LLMRequest

async def main():
    llm = OpenAILLM(api_key="your-api-key")
    
    request = LLMRequest(
        prompt="Write a short story",
        temperature=0.8,
        max_tokens=200
    )
    
    # Stream the response
    async for chunk in llm.stream_generate(request):
        print(chunk, end="", flush=True)

asyncio.run(main())
```

## Supported Providers

### OpenAI

```python
from core_ai import OpenAILLM, LLMRequest

llm = OpenAILLM(api_key="your-openai-api-key")
```

**Models**: gpt-3.5-turbo, gpt-4o, gpt-4o-mini

### AWS Bedrock

```python
from core_ai import BedrockLLM, LLMRequest

llm = BedrockLLM(config={"region_name": "us-east-1"})
```

**Models**: Claude 3 Haiku, Sonnet, Opus

### LiteLLM Server (Dedicated Provider)

```python
from core_ai import LiteLLM, LLMRequest

# Direct LiteLLM provider
llm = LiteLLM(
    server_url="http://localhost:4000/v1",
    model="gpt-3.5-turbo"
)
```

**Setup**: Start LiteLLM server with `litellm --model gpt-3.5-turbo --port 4000`

### LiteLLM Server (Via Existing Providers)

```python
from core_ai import OpenAILLM, BedrockLLM, LLMRequest

# Use OpenAI through LiteLLM server
llm = OpenAILLM(
    api_key="any-key",  # LiteLLM handles auth
    config={
        "base_url": "http://localhost:4000/v1",
        "model": "gpt-3.5-turbo"
    }
)

# Use Bedrock through LiteLLM server
llm = BedrockLLM(
    config={
        "base_url": "http://localhost:4000/v1",
        "model": "anthropic/claude-3-sonnet-20240229-v1:0"
    }
)
```

## API Reference

### LLMRequest

```python
@dataclass
class LLMRequest:
    prompt: str                                    # The input prompt
    model: Optional[str] = None                   # Model to use (optional)
    temperature: float = 0.7                      # Temperature (0.0-2.0)
    max_tokens: Optional[int] = None              # Maximum tokens to generate
    top_p: float = 1.0                           # Top-p sampling
    stop: Optional[List[str]] = None              # Stop sequences
    system_prompt: Optional[str] = None           # System-level instructions
    metadata: Dict[str, Any] = None               # Custom metadata
```

### LLMResponse

```python
@dataclass
class LLMResponse:
    content: str                                  # Generated content
    model: str                                    # Model used
    usage: Dict[str, int] = None                  # Token usage stats
    response_time: float = 0.0                    # Response time in seconds
    finish_reason: Optional[str] = None           # Why generation stopped
    metadata: Dict[str, Any] = None               # Custom metadata
```

### BaseLLM Interface

```python
class BaseLLM(ABC):
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a single response"""
        pass
    
    async def stream_generate(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """Stream generate responses"""
        pass
    
    async def health_check(self) -> bool:
        """Check if provider is healthy"""
        pass
```

## Examples

### With System Prompt

```python
request = LLMRequest(
    prompt="Explain quantum computing",
    system_prompt="You are a science teacher. Explain in simple terms.",
    temperature=0.6,
    max_tokens=300
)

response = await llm.generate(request)
```

### Health Check

```python
is_healthy = await llm.health_check()
if is_healthy:
    print("LLM is ready!")
else:
    print("LLM is not available")
```

## Testing

Run the test suites:

```bash
# Basic chat tests
python core_ai/test/llm/test_basic_chat.py

# Streaming tests
python core_ai/test/llm/test_stream_chat.py

# Example usage
python core_ai/example_usage.py
```

## Environment Variables

### OpenAI
```bash
export OPENAI_API_KEY="your-openai-api-key"
```

### AWS Bedrock
```bash
export AWS_ACCESS_KEY_ID="your-access-key"
export AWS_SECRET_ACCESS_KEY="your-secret-key"
export AWS_DEFAULT_REGION="us-east-1"
```

Or use IAM roles if running on AWS infrastructure.

## Architecture

```
core_ai/
├── __init__.py              # Main exports
├── llm/
│   ├── __init__.py          # LLM module exports
│   ├── base_llm.py          # Base interface
│   ├── openai/
│   │   ├── __init__.py
│   │   └── openai_llm.py    # OpenAI implementation
│   └── bedrock/
│       ├── __init__.py
│       └── bedrock_llm.py   # Bedrock implementation
├── test/
│   └── llm/
│       ├── test_basic_chat.py
│       └── test_stream_chat.py
└── example_usage.py         # Usage examples
```

## Design Principles

1. **Simplicity**: Only two main methods (`generate` and `stream_generate`)
2. **Async First**: All operations are async for better performance
3. **Provider Agnostic**: Same interface works with all providers
4. **LangChain Integration**: Built on proven LangChain foundation
5. **Error Handling**: Comprehensive error handling and health checks
6. **Streaming**: Real-time response streaming for better UX
