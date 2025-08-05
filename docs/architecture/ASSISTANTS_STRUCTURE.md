# Assistants Folder Structure

## Current Organization

```
assistants/
├── __init__.py                # Main assistants module
├── core/                      # Core assistant framework (moved from assistant_core)
│   ├── __init__.py
│   ├── base_assistant.py      # Base classes and interfaces
│   └── registry.py            # Assistant registration
│
├── capex_assistant.py         # CapEx domain assistant
├── opex_assistant.py          # OpEx domain assistant
│
└── capex/                     # Legacy CapEx implementation
    ├── api/                   # Old API routes (to be removed)
    ├── chains/                # LangChain implementations
    ├── services/              # Services
    └── prompts/               # Prompt templates
```

## Benefits of New Structure

1. **Clear Separation**: Core framework in `core/` folder
2. **Domain Assistants**: Each assistant (capex, opex) at top level
3. **Legacy Code**: Old capex folder preserved for reference
4. **Clean Imports**: All imports now use `assistants.core`

## Import Examples

```python
# From assistant files
from assistants.core import BaseAssistant, AssistantType

# From API routers
from assistants.core import get_engine
from assistants.capex_assistant import CapExAssistant
```

## Next Steps

1. Remove legacy `capex/api` folder (already moved to routers)
2. Consider moving chains/services to a shared location
3. Add more domain assistants (HR, Finance, etc.)
4. Document the assistant creation process
