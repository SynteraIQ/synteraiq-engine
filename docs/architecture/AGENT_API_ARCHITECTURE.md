# Agent API Architecture - Routers and Services

## Current Issues
1. Duplicate BaseAgent implementations
2. Agent logic mixed with services
3. Unclear separation between routers and services

## Proposed Clean Architecture

### 1. Agent Routers (`/api/routers/agents/`)
Thin routing layer that handles HTTP concerns:

```
api/routers/agents/
├── __init__.py
├── agent_router.py         # Main agent endpoints
└── agent_admin_router.py   # Admin endpoints (list, status, etc.)
```

**Responsibilities:**
- HTTP request/response handling
- Authentication/authorization
- Parameter validation
- Calling agent services
- Response formatting

### 2. Agent Services (`/api/services/agents/`)
Business logic layer that bridges API and agent framework:

```
api/services/agents/
├── __init__.py
├── agent_service.py        # Main agent orchestration service
├── agent_registry_service.py # Agent registration/discovery
└── agent_execution_service.py # Agent execution and monitoring
```

**Responsibilities:**
- Business logic
- Database interactions
- Calling agent framework
- Error handling
- Logging and monitoring

### 3. Agent Framework (`/agents/`)
Core agent implementation (already clean):

```
agents/
├── core/                   # Framework
└── common/                 # Agent implementations
```

## Clean Separation of Concerns

### Router Example
```python
# api/routers/agents/agent_router.py
from fastapi import APIRouter, Depends
from apps.api.services.agents import AgentService
from apps.api.schemas.agents import AgentExecutionRequest, AgentExecutionResponse

router = APIRouter(prefix="/api/agents", tags=["Agents"])

@router.post("/execute", response_model=AgentExecutionResponse)
async def execute_agent(
    request: AgentExecutionRequest,
    service: AgentService = Depends(),
    current_user: User = Depends(get_current_user)
):
    """Execute an agent with given parameters"""
    result = await service.execute_agent(
        agent_name=request.agent_name,
        task_type=request.task_type,
        parameters=request.parameters,
        user=current_user
    )
    return result
```

### Service Example
```python
# api/services/agents/agent_service.py
from agents import get_orchestrator, AgentRequest
from apps.api.entities import User
from apps.api.services.base import BaseService

class AgentService(BaseService):
    async def execute_agent(
        self,
        agent_name: str,
        task_type: str,
        parameters: dict,
        user: User
    ) -> dict:
        """Execute agent and return results"""
        # Business logic
        orchestrator = get_orchestrator()
        
        # Create agent request
        agent_request = AgentRequest(
            context=str(parameters),
            task_type=task_type,
            parameters=parameters
        )
        
        # Execute
        response = await orchestrator.process_request(
            agent_name=agent_name,
            request=agent_request
        )
        
        # Log execution
        await self._log_execution(user, agent_name, response)
        
        return {
            "result": response.result,
            "confidence": response.confidence,
            "reasoning": response.reasoning
        }
```

## Benefits

1. **Clear Layers**: Router → Service → Agent Framework
2. **No Duplication**: Single agent implementation
3. **Testability**: Each layer can be tested independently
4. **Scalability**: Services can be extracted to microservices
5. **Maintainability**: Clear responsibilities

## Migration Steps

1. Remove duplicate agent implementation in `agent_system.py`
2. Create proper agent services in `/api/services/agents/`
3. Update routers to use services
4. Create schemas for agent requests/responses
5. Add proper error handling and logging