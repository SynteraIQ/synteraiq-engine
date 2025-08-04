# SynteraIQ Engine Router Structure

## Overview
The API has been reorganized to remove versioning (v1/v2/v3) and create a cleaner structure with agents and assistants at the top level.

## Directory Structure

```
api/routers/
├── agents/                    # Top-level agent routers
│   ├── __init__.py
│   ├── base_agent_router.py   # General agent management
│   └── capex_agent_router.py  # CapEx-specific agent operations
│
├── assistants/                # Top-level assistant routers  
│   ├── __init__.py
│   └── base_assistant_router.py
│
├── domains/                   # Domain-specific routers
│   └── capex.py              # Unified CapEx functionality
│
├── auth.py                   # Authentication
├── accounts.py               # Account management
├── public.py                 # Public endpoints
├── chat.py                   # Chat functionality
└── approvals.py              # Approval workflows
```

## API Endpoints

### Agents (Top Level)
- `GET /api/agents/` - List all agents
- `GET /api/agents/types` - Get agent types
- `GET /api/agents/{agent_name}` - Get agent details
- `GET /api/agents/{agent_name}/metrics` - Get agent metrics
- `GET /api/agents/health` - Agent service health

### CapEx Agents
- `POST /api/agents/capex/autofill` - Autofill CapEx form using agents
- `POST /api/agents/capex/test` - Test CapEx agents
- `GET /api/agents/capex/workflow` - Get CapEx workflow configuration

### Assistants (Top Level)
- `GET /api/assistants/` - List assistants
- `GET /api/assistants/types` - Get assistant types
- `GET /api/assistants/{assistant_id}` - Get assistant details
- `POST /api/assistants/` - Create assistant
- `PUT /api/assistants/{assistant_id}` - Update assistant
- `DELETE /api/assistants/{assistant_id}` - Delete assistant

### CapEx Domain
- `POST /api/capex/autofill` - Autofill CapEx form
- `GET /api/capex/proposals` - Get proposals
- `POST /api/capex/proposals` - Create proposal
- `GET /api/capex/proposals/{proposal_id}` - Get specific proposal
- `PUT /api/capex/proposals/{proposal_id}` - Update proposal
- `GET /api/capex/aop/projects` - Get AOP projects
- `POST /api/capex/aop/upload` - Upload AOP file
- `POST /api/capex/proposals/{proposal_id}/submit` - Submit for approval
- `GET /api/capex/analytics/summary` - Get analytics

## Key Changes

1. **Removed Versioning**: No more /v1, /v2, /v3 prefixes
2. **Agents at Top Level**: Agents are now at `/api/agents/` not nested
3. **Unified CapEx**: All CapEx functionality in one domain router
4. **Clean Structure**: Clear separation between agents, assistants, and domains
5. **Consistent Naming**: All routers follow consistent naming patterns

## Testing

To test the new endpoints:

```bash
# Get test token
TOKEN=$(curl -X POST "http://localhost:5001/auth/test-token?email=test@example.com" | jq -r .token)

# List agents
curl -X GET http://localhost:5001/api/agents/ -H "Authorization: Bearer $TOKEN"

# Test CapEx autofill
curl -X POST http://localhost:5001/api/capex/autofill \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "user_context=Need new servers for data center, cost around $500k"
```

## Benefits

1. **Cleaner URLs**: More intuitive and easier to remember
2. **Better Organization**: Logical grouping of related functionality
3. **Flexibility**: Easy to add new agents/assistants without breaking existing structure
4. **Maintainability**: Simpler to maintain without version complexity
5. **Scalability**: Can easily add new domains (opex, hr, etc) following same pattern