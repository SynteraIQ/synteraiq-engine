# Endpoint Mapping for CapEx Agent System

## Backend API Endpoints

### Agent-Based Endpoints (v2)
- **Base Path**: `/api/v2/capex`
- **Autofill (no files)**: `POST /api/v2/capex/auto-fill`
- **Autofill (with files)**: `POST /api/v2/capex/auto-fill-with-files`
- **Health Check**: `GET /api/v2/capex/health`
- **List Agents**: `GET /api/v2/capex/agents`
- **Test Agent**: `POST /api/v2/capex/test-agent`

### Advanced Streaming Endpoints (v3)
- **Base Path**: `/api/v3/capex`
- **Stream Autofill**: `POST /api/v3/capex/stream-autofill`
- **System Metrics**: `GET /api/v3/capex/metrics`
- **Agent Metrics**: `GET /api/v3/capex/agents/{agent_name}/metrics`
- **Custom Workflow**: `POST /api/v3/capex/workflow/custom`
- **Agent Testing**: `POST /api/v3/capex/agents/{agent_name}/test`

### Legacy Endpoints (Deprecated)
- **Old Autofill**: `POST /api/capex/autofill/full` (NOT AVAILABLE - disabled)

## Frontend Service Mapping

### AdvancedCapExAgentService Methods
- `processCapExAutofill()` → `/api/v2/capex/auto-fill`
- `processCapExAutofillWithFiles()` → `/api/v2/capex/auto-fill-with-files`
- `streamCapExAutofill()` → `/api/v3/capex/stream-autofill`
- `getAgentMetrics()` → `/api/v3/capex/metrics`
- `getSystemHealth()` → `/api/v2/capex/health`

## Environment Variables Required
```bash
# In frontend .env.local
NEXT_PUBLIC_ENABLE_ADVANCED_AGENTS=true
NEXT_PUBLIC_ENABLE_STREAMING_AUTOFILL=true
NEXT_PUBLIC_ENABLE_AGENT_MONITORING=true
NEXT_PUBLIC_ENABLE_CUSTOM_WORKFLOWS=true
```

## Usage Example
```typescript
// In React component
import { useAdvancedAutoFill } from '@/app/capex-proposal/useAdvancedAutoFill.hook';

// This will automatically use the v2/v3 endpoints when environment variables are set
const { handleSmartAutoFill, isLoadingAutoFill } = useAdvancedAutoFill(
  attachments, 
  context, 
  updateFormData
);
```

## Testing
1. Ensure backend is running on port 5002
2. Set environment variables in frontend
3. Restart the frontend development server
4. The autofill should now use the new agent endpoints