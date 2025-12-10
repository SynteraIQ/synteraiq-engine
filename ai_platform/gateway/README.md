# MCP Gateway

**Model Context Protocol (MCP)** gateway for exposing SynteraIQ tools to AI clients like Claude Desktop.

## What is MCP?

MCP is an open protocol developed by Anthropic that enables AI assistants to securely connect to data sources and tools. It provides a standardized way for AI applications to interact with external systems.

## Architecture

```
Claude Desktop  ──WebSocket──>  MCP Gateway  ──>  Tool Registry (40+ tools)
                                     │
                                     └──>  Unified Agent
```

## Components

- **mcp_gateway.py** - Core MCP protocol implementation (JSON-RPC 2.0)
- **router.py** - FastAPI endpoints (WebSocket, HTTP, SSE streaming)
- **context_forge_adapter.py** - IBM Context Forge integration (optional)
- **context_forge_integration.py** - Context Forge routes and tool registration

## Features

✅ **MCP Protocol Support**
- `initialize` - Protocol handshake
- `tools/list` - List available tools
- `tools/call` - Execute tools
- `resources/list` - List available resources
- `resources/read` - Read resource content
- `sampling/complete` - AI completions

✅ **Authentication**
- JWT token-based auth
- WebSocket token via query parameter
- HTTP Bearer token authentication

✅ **Transport Methods**
- WebSocket (bidirectional, real-time)
- HTTP JSON (request/response)
- Server-Sent Events (streaming)

✅ **Rate Limiting**
- Per-user request throttling
- Configurable limits via environment variables

## Configuration

Add to `.env`:

```bash
# MCP Gateway Configuration
MCP_MAX_CONNECTIONS=100
MCP_CONNECTION_TIMEOUT=300
MCP_RATE_LIMIT_PER_USER=100
MCP_ENABLE_STREAMING=true
MCP_ENABLE_CACHING=true

# Optional: IBM Context Forge Gateway
MCP_CONTEXT_FORGE_URL=http://localhost:4444
MCP_CONTEXT_FORGE_PASSWORD=your-password
API_BASE_URL=http://localhost:8000
```

## Integration

The MCP Gateway is automatically initialized in `api_gateway/main.py` during app startup:

```python
# Initialize MCP Gateway
gateway = setup_mcp_gateway(
    unified_agent=unified_agent,
    tool_registry=tool_registry,
    config=config
)

# Store in app state
app.state.mcp_gateway = gateway
app.state.tool_registry = tool_registry

# Include routers
app.include_router(mcp_router, tags=["MCP Gateway"])
app.include_router(context_forge_router, tags=["MCP Context Forge"])
```

## Endpoints

### MCP Gateway Routes

- `WS /api/v1/mcp/ws` - WebSocket connection (requires `?token=JWT`)
- `GET /api/v1/mcp/tools` - List available tools
- `POST /api/v1/mcp/json` - Execute MCP methods via JSON
- `POST /api/v1/mcp/stream` - SSE streaming endpoint
- `POST /api/v1/mcp/chat` - Chat completion endpoint

### Context Forge Routes (Optional)

- `GET /api/v1/mcp/health` - Health check
- `POST /api/v1/mcp/tools/{tool_name}/execute` - Direct tool execution

## Connecting Claude Desktop

1. **Get authentication token**:
   ```bash
   curl -X POST http://localhost:8000/api/v1/auth/login \
     -H "Content-Type: application/json" \
     -d '{"email":"your@email.com","password":"your-password"}' | jq -r '.access_token'
   ```

2. **Update Claude Desktop config** (`~/Library/Application Support/Claude/claude_desktop_config.json`):
   ```json
   {
     "mcpServers": {
       "synteraiq": {
         "command": "node",
         "args": [
           "/path/to/mcp-websocket-bridge.js",
           "ws://localhost:8000/api/v1/mcp/ws?token=YOUR_TOKEN"
         ]
       }
     }
   }
   ```

3. **Restart Claude Desktop**

## Available Tools

The MCP Gateway exposes 40+ SynteraIQ tools including:

- **CapEx**: Project management, proposals, budgets
- **Workflow**: Approval workflows, signals, status updates
- **Knowledge**: Document search, Q&A, insights
- **Organization**: Users, roles, workspaces
- **AI Operations**: Chat, analysis, recommendations

## References

- [MCP Specification](https://modelcontextprotocol.io/)
- [IBM Context Forge](https://github.com/IBM/mcp-context-forge)
- [Anthropic MCP Documentation](https://docs.anthropic.com/mcp)
