# Configuration Strategy

## Where to Place Configurations

### 1. **Environment Variables** (`/.env`)
For sensitive or deployment-specific settings:
- API keys
- Database URLs
- Secret keys
- External service endpoints

### 2. **API Configuration** (`/api/config/`)
For API-specific settings:
- Rate limits
- Pagination defaults
- Request timeouts
- File upload limits

### 3. **Domain Configuration** (`/assistants/{domain}/config.py`)
For domain-specific AI settings:
```python
# Example: /assistants/finance/config.py
class FinanceAssistantConfig:
    DEFAULT_MODEL = "gpt-4"
    MAX_TOKENS = 4000
    TEMPERATURE = 0.3

    # Finance-specific limits
    MAX_PROPOSAL_AMOUNT = 10_000_000
    MIN_ROI_THRESHOLD = 0.15
```

### 4. **Agent Configuration** (`/agents/{domain}/config.py`)
For agent-specific settings:
```python
# Example: /agents/finance/config.py
class FinanceAgentConfig:
    COST_ESTIMATION_MODEL = "gpt-3.5-turbo"
    ESTIMATION_CONFIDENCE_THRESHOLD = 0.8
```

### 5. **Core Configuration** (`/platform/config/`)
For platform-wide settings:
- Default models
- Global rate limits
- Feature flags

## Best Practices

1. **Layer configs** - Global → Domain → Component
2. **Use environment variables** for secrets
3. **Type your configs** with classes
4. **Document defaults** clearly
5. **Allow overrides** via environment

## When to Add Config

Add configuration when you have:
- Multiple deployment environments
- Tunable parameters (models, thresholds)
- Feature flags
- Resource limits
- Domain-specific rules
