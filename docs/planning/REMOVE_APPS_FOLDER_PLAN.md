# Plan to Remove Apps Folder

## Current Structure (Redundant)
```
apps/
├── api/           # Main API (only significant content)
├── temporal-worker/  # Go worker
└── worker/        # Python worker
```

## Proposed Structure (Clean)
```
api/               # Main API (moved from api/)
├── core/
├── entities/
├── routers/
├── services/
├── schemas/
├── db/
├── config/
├── utils/
└── main.py

workers/           # Consolidated workers
├── temporal/      # Go temporal worker
└── python/        # Python worker

# OR keep workers separate:
temporal-worker/   # Go temporal worker
worker/           # Python worker
```

## Benefits
1. **Less nesting** - One less level to navigate
2. **Clearer** - API is API, not api
3. **Consistent** - Matches other top-level folders (agents, assistants, domains)
4. **Simpler imports** - `from api.services` instead of `from apps.api.services`

## Migration Steps
1. Move `api/*` to `api/*`
2. Move `apps/temporal-worker/*` to `temporal-worker/*`
3. Move `apps/worker/*` to `worker/*`
4. Update all imports
5. Remove empty `apps` folder

## Import Changes
```python
# Before
from apps.api.services.agents import AgentService
from apps.api.entities.core import User
from apps.api.routers import agent_router

# After
from api.services.agents import AgentService
from api.entities.core import User
from api.routers import agent_router
```
