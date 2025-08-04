# Assistants Structure

## Overview
The assistants module contains conversational AI assistants that help users interact with different domains of the platform through natural language.

## Directory Structure

```
assistants/
├── core/                    # Core assistant framework
│   ├── base_assistant.py   # Base class for all assistants
│   └── registry.py         # Assistant registration system
│
├── finance/                # Finance domain
│   ├── capex/             # Capital Expenditure
│   │   ├── capex_assistant.py
│   │   ├── chains/        # LangChain chains
│   │   ├── prompts/       # Prompt templates
│   │   └── services/      # CapEx services
│   ├── opex/              # Operating Expenditure
│   │   └── opex_assistant.py
│   └── procurement/       # Procurement & Vendor Management
│
├── hr/                    # Human Resources domain
│   ├── recruitment/       # Hiring & Onboarding
│   ├── benefits/          # Benefits Management
│   └── performance/       # Performance Reviews
│
├── it/                    # IT domain
│   ├── helpdesk/         # IT Support
│   ├── infrastructure/   # Infrastructure Management
│   └── security/         # Security & Compliance
│
├── legal/                # Legal domain
│   ├── contracts/        # Contract Management
│   ├── compliance/       # Regulatory Compliance
│   └── ip/              # Intellectual Property
│
└── tax/                  # Tax domain
    ├── filing/          # Tax Filing
    ├── planning/        # Tax Planning
    └── audit/           # Tax Audit
```

## Key Differences: Assistants vs Agents

### Assistants
- **Conversational** - Multi-turn dialogue with users
- **Context-aware** - Maintain conversation history
- **Domain-focused** - Specialized for specific business domains
- **User-facing** - Direct interaction with end users

### Agents
- **Task-oriented** - Execute specific tasks
- **Autonomous** - Work independently
- **Tool-using** - Can use multiple tools
- **Composable** - Can be orchestrated together

## Assistant Implementation

Each assistant should:
1. Extend `BaseAssistant` from `core/base_assistant.py`
2. Implement domain-specific logic
3. Use chains for complex operations
4. Register with the assistant registry

## Example Usage

```python
from assistants.finance.capex import CapExAssistant

# Initialize assistant
assistant = CapExAssistant()

# Process user query
response = await assistant.process_query(
    "Help me create a new CapEx proposal for IT equipment"
)
```

## Adding New Assistants

1. Create domain folder if needed (e.g., `marketing/`)
2. Create subdomain folder (e.g., `marketing/campaigns/`)
3. Add assistant implementation in subdomain
2. Implement assistant class extending `BaseAssistant`
3. Add any chains, prompts, or services needed
4. Register in the assistant registry

## Note on Services

Services in assistant folders are assistant-specific utilities, not general business logic. General services belong in `/api/services/`.