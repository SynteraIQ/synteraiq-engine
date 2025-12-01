# MCP Gateway Quick Start

## For Developers: Testing the Gateway

### 1. Start the API
```bash
./Taskfile API_UP
```

### 2. Test with HTTP
```bash
# Get a token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"your@email.com","password":"your-password"}' | jq -r '.access_token')

# List tools
curl -X GET http://localhost:8000/api/v1/mcp/tools \
  -H "Authorization: Bearer $TOKEN" | jq

# Execute MCP method
curl -X POST http://localhost:8000/api/v1/mcp/json \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"method":"tools/list","params":{}}' | jq
```

### 3. Test WebSocket (Python)
```python
import asyncio
import json
import websockets

async def test_mcp():
    token = "YOUR_TOKEN_HERE"
    uri = f"ws://localhost:8000/api/v1/mcp/ws?token={token}"

    async with websockets.connect(uri) as ws:
        # Initialize
        await ws.send(json.dumps({
            "jsonrpc": "2.0",
            "id": "init",
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1.0"}
            }
        }))
        print(await ws.recv())

        # List tools
        await ws.send(json.dumps({
            "jsonrpc": "2.0",
            "id": "tools",
            "method": "tools/list",
            "params": {}
        }))
        print(await ws.recv())

asyncio.run(test_mcp())
```

## For End Users: Connect Claude Desktop

### Quick Setup (Interactive)
```bash
cd ai_platform/gateway
./setup-claude-desktop.sh
```

The script will:
1. Prompt for your SynteraIQ credentials
2. Get an authentication token
3. Update your Claude Desktop config automatically
4. Show you next steps

### Manual Setup

See [CLAUDE_DESKTOP_SETUP.md](CLAUDE_DESKTOP_SETUP.md) for detailed instructions.

## Available Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/mcp/ws` | WebSocket | Real-time MCP protocol connection |
| `/api/v1/mcp/tools` | GET | List available tools |
| `/api/v1/mcp/json` | POST | Execute MCP methods via JSON |
| `/api/v1/mcp/stream` | POST | Server-Sent Events streaming |
| `/api/v1/mcp/chat` | POST | Chat completion endpoint |
| `/api/v1/mcp/tools/{name}/execute` | POST | Direct tool execution |

## MCP Methods Supported

- `initialize` - Protocol handshake
- `tools/list` - Get all available tools
- `tools/call` - Execute a specific tool
- `resources/list` - List available resources
- `resources/read` - Read resource content
- `sampling/complete` - AI completion (via Unified Agent)

## Configuration

Environment variables (see `.env.example`):

```bash
MCP_MAX_CONNECTIONS=100
MCP_CONNECTION_TIMEOUT=300
MCP_RATE_LIMIT_PER_USER=100
MCP_ENABLE_STREAMING=true
MCP_ENABLE_CACHING=true
```

## Troubleshooting

### Gateway not initialized
- Check API startup logs for errors
- Ensure database migrations ran successfully
- Verify tool registry is loading

### Connection refused
- API must be running on port 8000
- Check: `curl http://localhost:8000/health`

### Authentication failed
- Token may be expired (30 min default)
- Get fresh token via login endpoint
- Check token format: `eyJ...` (JWT)

### No tools available
- Check tool registry initialization
- Verify database has tools loaded
- Check logs: `tail -f logs/api.log`

## Documentation

- [README.md](README.md) - Complete documentation
- [CLAUDE_DESKTOP_SETUP.md](CLAUDE_DESKTOP_SETUP.md) - Claude Desktop setup
- [README_CONTEXT_FORGE.md](README_CONTEXT_FORGE.md) - IBM Context Forge integration

## Support

For issues or questions:
1. Check logs in `logs/api.log`
2. Review MCP protocol spec: https://modelcontextprotocol.io/
3. Check Claude Desktop logs: `~/Library/Logs/Claude/mcp*.log` (macOS)
