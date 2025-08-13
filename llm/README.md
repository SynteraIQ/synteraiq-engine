# LLM Service

Core service for language model operations in SynteraIQ Engine.

## 🚀 Quick Start

### 1. Setup API Keys

Create a `.env` file in the project root:

```bash
# For Claude (Anthropic)
CLAUDE_API_KEY=your-claude-api-key-here

# For OpenAI
OPENAI_API_KEY=your-openai-api-key-here
```

### 2. Basic Usage

```python
from llm import create_llm_client

# Create client (uses env vars)
client = create_llm_client()

# Simple completion
response = await client.complete("What is the capital of France?")
print(response.content)

# Extract field from text
value, confidence = await client.extract(
    text="The total cost is $2.5 million",
    field="total_cost"
)

# Generate content
content = await client.generate(
    task="Write a project description",
    context={"project": "Data Platform", "budget": 2500000}
)
```

## 📁 Structure

```
llm/
├── base.py              # Base provider interface
├── client.py            # Main LLM client
├── config.py            # Configuration management
├── providers/
│   ├── claude.py        # Claude/Anthropic provider
│   └── openai.py        # OpenAI/GPT provider
└── test_llm.py         # Test script
```

## 🔧 Features

### Providers Supported
- **Claude** (Anthropic) - All Claude 3 models
- **OpenAI** - GPT-3.5, GPT-4, and embeddings

### Core Capabilities
- **Extraction** - Extract specific fields from text
- **Generation** - Generate new content
- **Classification** - Classify text into categories
- **Analysis** - Analyze text for insights
- **Chat** - Multi-turn conversations
- **Embeddings** - Text embeddings (OpenAI only)

### Model Size Selection
```python
from llm import ModelSize

# Use small model for simple tasks (cheap)
response = await client.complete(prompt, model_size=ModelSize.SMALL)

# Use large model for complex tasks (quality)
response = await client.complete(prompt, model_size=ModelSize.LARGE)
```

### Task-Optimized Methods

#### Extract
```python
# Extract specific field
value, confidence = await client.extract(
    text="Project budget is $1.5M for fiscal year 2024",
    field="budget"
)
# Returns: ("$1.5M", 0.85)
```

#### Generate
```python
# Generate content with context
description = await client.generate(
    task="Write executive summary",
    context={"project": "AI Platform", "benefits": ["cost savings", "efficiency"]},
    style="professional"
)
```

#### Classify
```python
# Classify into categories
category, confidence = await client.classify(
    text="We need to upgrade our servers",
    categories=["Infrastructure", "Software", "Personnel"]
)
# Returns: ("Infrastructure", 0.9)
```

#### Analyze
```python
# Analyze for insights
analysis = await client.analyze(
    text="The project has high risk but good ROI",
    analysis_type="risk assessment"
)
# Returns: {"risk_level": "high", "roi": "positive", ...}
```

## ⚙️ Configuration

### Environment Variables
```bash
# Provider selection
LLM_PROVIDER=claude  # or openai

# Model selection (optional)
CLAUDE_MODEL=claude-3-sonnet-20240229
OPENAI_MODEL=gpt-4-turbo-preview

# Rate limiting (optional)
CLAUDE_RPM=50
OPENAI_RPM=60
```

### Configuration Presets
```python
# Production (balanced)
client = create_llm_client(preset="production")

# Development (cheap)
client = create_llm_client(preset="development")

# Quality (best models)
client = create_llm_client(preset="quality")
```

### Custom Configuration
```python
from llm import LLMClient

config = {
    "provider": "claude",
    "api_key": "your-key",
    "claude_config": {
        "default_model": "claude-3-opus-20240229",
        "requests_per_minute": 30
    }
}

client = LLMClient(config)
```

## 💰 Cost Management

### Model Pricing (Approximate)

#### Claude Models
- **Haiku** (small): $0.25/$1.25 per 1M tokens (input/output)
- **Sonnet** (medium): $3/$15 per 1M tokens
- **Opus** (large): $15/$75 per 1M tokens

#### OpenAI Models
- **GPT-3.5**: $0.5/$1.5 per 1M tokens
- **GPT-4 Turbo**: $10/$30 per 1M tokens

### Cost Estimation
```python
# Estimate cost before processing
cost = await client.estimate_cost(
    text="Your document here",
    task_type=TaskType.EXTRACTION
)
print(f"Estimated cost: ${cost:.4f}")
```

### Optimization Tips
1. Use small models for extraction/classification
2. Use medium models for generation/summarization
3. Use large models only for complex analysis
4. Cache responses when possible
5. Batch similar requests

## 🧪 Testing

Run the test script:

```bash
# Make sure API keys are set
export CLAUDE_API_KEY=your-key

# Run tests
python llm/test_llm.py
```

## 🔌 Integration with Agents

Agents can use LLM as a dependency:

```python
class AutoFillAgent(BaseAgent):
    async def process(self, request):
        # Get LLM from dependencies
        llm = self.get_dependency("llm")
        
        # Use for extraction
        value, conf = await llm.extract(
            request.context,
            "project_name"
        )
```

## 🚦 Error Handling

```python
from llm import LLMError, RateLimitError

try:
    response = await client.complete(prompt)
except RateLimitError:
    # Handle rate limiting
    await asyncio.sleep(60)
    response = await client.complete(prompt)
except LLMError as e:
    # Handle other LLM errors
    logger.error(f"LLM error: {e}")
```

## 📊 Response Structure

```python
response = await client.complete(prompt)

# Access response fields
content = response.content          # Generated text
model = response.model              # Model used
provider = response.provider        # Provider name
tokens = response.total_tokens      # Total tokens used
time = response.response_time       # Response time in seconds
complete = response.is_complete     # Check if complete
```

## 🔮 Future Enhancements

- [ ] Response caching
- [ ] Streaming support
- [ ] Function calling
- [ ] Vision capabilities
- [ ] Local model support
- [ ] Advanced routing between providers
- [ ] Token usage tracking
- [ ] Cost budgets and alerts

## 📝 License

Part of SynteraIQ Engine - Internal Use Only