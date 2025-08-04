# Migration Guide: Models → Entities

## What Changed

To eliminate confusion between database models and framework classes (like BaseAgent, BaseAssistant), we've renamed:

- `/api/models/` → `/api/entities/`

This clearly indicates:
- **Entities** = Database models (SQLAlchemy)
- **Agents/Assistants** = Business logic framework classes

## Updated Structure

```
api/
├── entities/              # Database entities (was models/)
│   ├── core/             # User, Account, Organization
│   ├── domains/          # CapEx, OpEx entities
│   └── integrations/     # Chat, FileUpload entities

agents/                    # Agent framework (unchanged)
├── core/
│   └── base_agent.py     # Agent framework classes

assistants/               # Assistant framework (unchanged)
├── core/
│   └── base_assistant.py # Assistant framework classes
```

## Import Changes

### Before
```python
from apps.api.models.core import User, Account
from apps.api.models.domains.capex import CapExProposal
from apps.api.models.integrations import Chat
```

### After
```python
from apps.api.entities.core import User, Account
from apps.api.entities.domains.capex import CapExProposal
from apps.api.entities.integrations import Chat
```

## Benefits

1. **Clear Terminology**
   - "Entities" clearly indicates database objects
   - No confusion with framework "models"

2. **Better Organization**
   - Database layer clearly separated
   - Framework classes remain independent

3. **Easier Understanding**
   - New developers immediately understand the distinction
   - Consistent with domain-driven design

## Automated Migration

All imports have been automatically updated using:
```bash
# Update Python imports
find . -type f -name "*.py" -exec sed -i '' 's/from apps\.api\.models/from apps.api.entities/g' {} +

# Update documentation
find . -type f -name "*.md" -exec sed -i '' 's/apps\/api\/models/apps\/api\/entities/g' {} +
```

## No Breaking Changes

This is a simple rename - all functionality remains the same. Only import paths have changed.
