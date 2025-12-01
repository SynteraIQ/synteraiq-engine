# IBM MCP Context Forge Integration

This directory contains the integration between SynteraIQ AI Platform and IBM MCP Context Forge Gateway.

## Overview

IBM MCP Context Forge is a centralized gateway for managing MCP-compatible tools, resources, and prompts. This integration:

- Registers all SynterAIQ tools as MCP tools in Context Forge
- Provides REST endpoints that Context Forge can call
- Allows clients to connect to Context Forge to access SynterAIQ tools via MCP protocol

## Architecture

```
┌─────────────────┐
│   Frontend/     │
│   MCP Clients   │
└────────┬────────┘
         │ MCP Protocol
         ▼
┌─────────────────────────┐
│  IBM MCP Context Forge  │
│      Gateway            │
│  (http://localhost:4444)│
└────────┬────────────────┘
         │ REST API calls
         ▼
┌─────────────────────────┐
│   SynterAIQ FastAPI     │
│   /api/v1/mcp/tools/    │
│   {tool_name}/execute   │
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│   Tool Registry         │
│   + Unified Agent       │
└─────────────────────────┘
```

## Installation

### 1. Install IBM MCP Context Forge Gateway

**Option A: PyPI Installation**
```bash
pip install mcp-contextforge-gateway
mcpgateway --version
```

**Option B: Docker**
```bash
docker pull ghcr.io/ibm/mcp-context-forge:0.9.0
docker run -d -p 4444:4444 \
  -e BASIC_AUTH_PASSWORD=your-secure-password \
  -e MCPGATEWAY_UI_ENABLED=true \
  ghcr.io/ibm/mcp-context-forge:0.9.0
```

### 2. Configure Environment Variables

Create a `.env` file:
```bash
MCP_CONTEXT_FORGE_URL=http://localhost:4444
MCP_CONTEXT_FORGE_PASSWORD=your-secure-password
API_BASE_URL=http://localhost:8000
```

### 3. Start Context Forge Gateway

```bash
mcpgateway --host 0.0.0.0 --port 4444
```

Access Admin UI at: http://localhost:4444

## Integration Steps

### Step 1: Add Integration Router to FastAPI App

```python
from ai_platform.gateway.context_forge_integration import router as context_forge_router

app.include_router(context_forge_router)
```

### Step 2: Initialize During App Startup

```python
from contextlib import asynccontextmanager
from ai_platform.gateway.context_forge_setup import ContextForgeSetup
from ai_platform.gateway.context_forge_integration import setup_context_forge_integration

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Get your dependencies
    session = app.state.db_session
    tool_registry = ToolRegistry(session)
    
    # Initialize and register tools with Context Forge
    adapter = await ContextForgeSetup.initialize_and_register(
        tool_registry=tool_registry,
        context_forge_url="http://localhost:4444",
        api_base_url="http://localhost:8000",
        server_name="synteraiq",
        basic_auth_password=os.getenv("MCP_CONTEXT_FORGE_PASSWORD")
    )
    
    # Setup integration
    setup_context_forge_integration(adapter, tool_registry)
    
    app.state.context_forge_adapter = adapter
    
    yield
    
    # Cleanup
    await adapter.close()

app = FastAPI(lifespan=lifespan)
```

### Step 3: Verify Registration

1. Open Context Forge Admin UI: http://localhost:4444
2. Navigate to "Tools" tab
3. You should see all SynterAIQ tools listed

## Usage

### From Frontend (JavaScript)

**Connect to Context Forge directly:**

```javascript
// WebSocket connection to Context Forge
const ws = new WebSocket('ws://localhost:4444/mcp');

ws.onopen = () => {
  // List available tools
  ws.send(JSON.stringify({
    jsonrpc: "2.0",
    id: "req-1",
    method: "tools/list",
    params: {}
  }));
};

ws.onmessage = (event) => {
  const response = JSON.parse(event.data);
  
  if (response.id === "req-1") {
    // Call a tool
    ws.send(JSON.stringify({
      jsonrpc: "2.0",
      id: "req-2",
      method: "tools/call",
      params: {
        name: "create_proposal",
        arguments: {
          name: "Airport Lighting",
          amount: 50000
        }
      }
    }));
  }
};
```

**HTTP POST to Context Forge:**

```javascript
fetch('http://localhost:4444/mcp', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    jsonrpc: "2.0",
    id: "req-1",
    method: "tools/call",
    params: {
      name: "list_proposals",
      arguments: {
        department_id: "dept-123"
      }
    }
  })
})
.then(res => res.json())
.then(data => console.log('Result:', data));
```

### From Python Code

```python
from ai_platform.gateway.context_forge_setup import ContextForgeSetup

# Get client
client = ContextForgeSetup.get_client()

# List tools
tools = await client.list_tools()
print(f"Available tools: {[t['name'] for t in tools]}")

# Call a tool
result = await client.call_tool(
    tool_name="list_proposals",
    arguments={"department_id": "dept-123"},
    server_name="synteraiq"
)

await client.close()
```

## API Endpoints

The integration provides these endpoints that Context Forge calls:

- `POST /api/v1/mcp/tools/{tool_name}/execute` - Execute a tool
- `GET /api/v1/mcp/tools` - List all available tools
- `POST /api/v1/mcp/register` - Manually register tools (for debugging)
- `GET /api/v1/mcp/health` - Health check

## Files

- `context_forge_adapter.py` - Core adapter for Context Forge API
- `context_forge_integration.py` - FastAPI router and endpoints
- `context_forge_setup.py` - Setup and configuration utilities
- `context_forge_example.py` - Complete integration example

## Security

For production:

1. **Enable HTTPS/TLS** on Context Forge Gateway
2. **Set strong passwords** in environment variables
3. **Disable Admin UI** in production: `MCPGATEWAY_UI_ENABLED=false`
4. **Use API keys** instead of basic auth when possible
5. **Implement network-level access controls**

## Troubleshooting

### Tools not appearing in Context Forge

1. Check that Context Forge Gateway is running
2. Verify `API_BASE_URL` is accessible from Context Forge
3. Check logs for registration errors
4. Use Admin UI to manually register tools if needed

### Tool execution fails

1. Verify authentication is working
2. Check that tool endpoint is accessible
3. Review tool execution logs
4. Test tool directly via REST API

## Next Steps

- Add authentication/authorization middleware
- Implement rate limiting per tool
- Add monitoring and observability
- Set up automated tool schema updates

## References

- [IBM MCP Context Forge GitHub](https://github.com/IBM/mcp-context-forge)
- [MCP Context Forge Documentation](https://ibm.github.io/mcp-context-forge/)
- [Model Context Protocol Specification](https://modelcontextprotocol.io/)

