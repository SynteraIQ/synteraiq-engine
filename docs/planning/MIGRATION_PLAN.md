# Engine-Based Architecture Migration Plan

## Current Structure → Target Structure

### Phase 1: Framework Engines (Week 1)

#### Auth Engine
- [x] Create auth-engine structure
- [x] Move authentication logic from `api/framework/auth/*`
- [x] Create TokenService, AuthService, PermissionService
- [ ] Update all auth imports
- [ ] Create auth API endpoints

#### Data Engine
- [x] Create data-engine structure
- [x] Create BaseRepository and CRUDRepository
- [ ] Move existing services to use repositories
- [ ] Create UnitOfWork pattern
- [ ] Update service layer to use data engine

### Phase 2: AI Engines (Week 2)

#### Assistant Engine
- [x] Move assistants to ai-engines/assistant-engine
- [ ] Refactor imports from `assistants.*` to `ai_engines.assistant_engine.*`
- [ ] Create assistant API layer
- [ ] Update routers to use new structure

#### Agent Engine
- [x] Move agents to ai-engines/agent-engine
- [ ] Refactor imports from `agents.*` to `ai_engines.agent_engine.*`
- [ ] Create agent API layer
- [ ] Update routers to use new structure

### Phase 3: Domain Engines (Week 3)

#### CapEx Engine
- [x] Create capex-engine structure
- [ ] Move CapEx models to domain engine
- [ ] Move CapEx services to domain engine
- [ ] Move CapEx workflows
- [ ] Create CapEx API layer

#### OpEx Engine
- [ ] Create opex-engine structure
- [ ] Move OpEx logic to domain engine
- [ ] Create OpEx API layer

### Phase 4: API Gateway (Week 4)

#### Thin API Layer
- [ ] Refactor api to be thin orchestration layer
- [ ] Remove business logic from routers
- [ ] Create engine client interfaces
- [ ] Update all imports

## Import Changes

### Before
```python
from apps.api.services.domains.capex import CapExService
from apps.api.core.auth import get_current_user
from assistants.core import BaseAssistant
from agents.core import BaseAgent
```

### After
```python
from domain_engines.capex_engine import CapExService
from engines.auth_engine import get_current_user
from ai_engines.assistant_engine import BaseAssistant
from ai_engines.agent_engine import BaseAgent
```

## Benefits After Migration

1. **Clear Separation**: Each engine owns its domain
2. **Independent Deployment**: Engines can be deployed separately
3. **Better Testing**: Each engine can be tested in isolation
4. **Team Ownership**: Different teams can own different engines
5. **Technology Flexibility**: Each engine can use different tech

## Migration Scripts

```bash
# Update imports script
find . -name "*.py" -exec sed -i '' \
  -e 's/from apps\.api\.services\.domains\.capex/from domain_engines.capex_engine.services/g' \
  -e 's/from apps\.api\.core\.auth/from engines.auth_engine/g' \
  -e 's/from assistants\./from ai_engines.assistant_engine./g' \
  -e 's/from agents\./from ai_engines.agent_engine./g' \
  {} +
```

## Rollback Plan

1. Keep old structure intact during migration
2. Use feature flags to switch between old/new
3. Gradual migration with backwards compatibility
4. Full rollback possible until Phase 4 complete
