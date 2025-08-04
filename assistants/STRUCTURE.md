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
│   ├── common/            # Shared finance components
│   │   ├── autofill_chain.py      # Generic autofill chain
│   │   ├── autofill_service.py    # Generic autofill service
│   │   └── summarization_chain.py # Generic summarization
│   │
│   ├── capex/             # Capital Expenditure
│   │   ├── capex_assistant.py
│   │   ├── services/      # CapEx-specific services
│   │   │   └── full_autofill_service.py
│   │   ├── prompts/       # CapEx prompt templates
│   │   └── config.py      # CapEx configuration
│   │
│   ├── opex/              # Operating Expenditure
│   │   └── opex_assistant.py
│   │
│   └── procurement/       # Procurement & Vendor Management
│
├── hr/                    # Human Resources domain
│   ├── common/           # Shared HR components
│   ├── recruitment/      # Hiring & Onboarding
│   ├── benefits/         # Benefits Management
│   └── performance/      # Performance Reviews
│
├── it/                    # IT domain
│   ├── common/           # Shared IT components
│   ├── helpdesk/         # IT Support
│   ├── infrastructure/   # Infrastructure Management
│   └── security/         # Security & Compliance
│
├── legal/                # Legal domain
│   ├── common/          # Shared Legal components
│   ├── contracts/       # Contract Management
│   ├── compliance/      # Regulatory Compliance
│   └── ip/              # Intellectual Property
│
└── tax/                  # Tax domain
    ├── common/          # Shared Tax components
    ├── filing/          # Tax Filing
    ├── planning/        # Tax Planning
    └── audit/           # Tax Audit
```

## Common Components Pattern

Each domain has a `common/` folder for shared components:
- **Chains**: Reusable LangChain chains
- **Services**: Shared business logic
- **Utilities**: Helper functions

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
3. Use common components from domain's `common/` folder
4. Use chains for complex operations
5. Register with the assistant registry

## Example Usage

```python
from assistants.finance.capex import CapExAssistant
from assistants.finance.common import generate_autofill_suggestion

# Initialize assistant
assistant = CapExAssistant()

# Process user query
response = await assistant.process_query(
    "Help me create a new CapEx proposal for IT equipment"
)

# Use common service
suggestion = generate_autofill_suggestion(
    user_input="Need 10 servers for datacenter expansion"
)
```

## Adding New Assistants

1. Create domain folder if needed (e.g., `marketing/`)
2. Create `common/` subfolder for shared components
3. Create subdomain folders (e.g., `marketing/campaigns/`)
4. Implement assistant class extending `BaseAssistant`
5. Add any chains, prompts, or services needed
6. Register in the assistant registry

## Note on Services

- **Common services** in `{domain}/common/` are shared across subdomains
- **Subdomain services** are specific to that subdomain
- General platform services belong in `/api/services/`
