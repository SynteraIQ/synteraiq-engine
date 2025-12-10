# Claude Desktop MCP Setup Guide

This guide shows you how to connect Claude Desktop to your SynteraIQ MCP Gateway.

## Prerequisites

1. **SynteraIQ API running** on `http://localhost:8000`
2. **Node.js installed** (already have it for npm)
3. **Valid authentication token** from SynteraIQ

## Setup Steps

### 1. Get Your Authentication Token

First, login to get a fresh token (tokens expire):

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "mcp-test@example.com",
    "password": "TestMCP123!"
  }' | jq -r '.access_token'
```

Copy the token that's returned.

### 2. Update Claude Desktop Configuration

The configuration file location depends on your OS:

- **macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows**: `%APPDATA%\Claude\claude_desktop_config.json`
- **Linux**: `~/.config/Claude/claude_desktop_config.json`

Edit that file and add:

```json
{
  "mcpServers": {
    "synteraiq": {
      "command": "node",
      "args": [
        "/Users/kavin/synteraiq/synteraiq-engine/mcp-websocket-bridge.js",
        "ws://localhost:8000/api/v1/mcp/ws?token=YOUR_TOKEN_HERE"
      ]
    }
  }
}
```

**Important**: Replace `YOUR_TOKEN_HERE` with the token you got from step 1.

### 3. Restart Claude Desktop

Close and reopen Claude Desktop completely for the changes to take effect.

### 4. Verify Connection

In Claude Desktop, you should see the SynteraIQ MCP server connected. You can verify by:

1. Looking for "synteraiq" in the MCP servers list
2. Asking Claude to "list available tools" - you should see 40+ SynteraIQ tools

## Troubleshooting

### Check Claude Desktop Logs

**macOS**:
```bash
tail -f ~/Library/Logs/Claude/mcp*.log
```

**Windows**:
```powershell
Get-Content "$env:APPDATA\Claude\Logs\mcp*.log" -Wait
```

### Test WebSocket Bridge Manually

```bash
# Test the bridge directly
node mcp-websocket-bridge.js "ws://localhost:8000/api/v1/mcp/ws?token=YOUR_TOKEN"

# Then type a test JSON-RPC request:
{"jsonrpc":"2.0","id":"test","method":"tools/list","params":{}}
```

You should see the tools list response.

### Common Issues

1. **"WebSocket error: connect ECONNREFUSED"**
   - Make sure SynteraIQ API is running on port 8000
   - Check: `curl http://localhost:8000/health`

2. **"WebSocket closed" immediately**
   - Your token might be expired or invalid
   - Get a fresh token using the login command from step 1

3. **"Cannot find module 'ws'"**
   - Run `npm install` in the synteraiq-engine directory

4. **Token expired**
   - Tokens expire after 30 minutes by default
   - Get a new token and update the configuration
   - Restart Claude Desktop

## Token Management

Your JWT token has an expiration time. When it expires, you'll need to:

1. Get a new token using the login command
2. Update `claude_desktop_config.json` with the new token
3. Restart Claude Desktop

To check when your token expires, decode it:

```bash
echo "YOUR_TOKEN" | cut -d'.' -f2 | base64 -d 2>/dev/null | jq '.exp'
```

This shows the expiration as a Unix timestamp. Compare with current time:

```bash
date +%s  # Current time
```

## Using SynteraIQ Tools in Claude

Once connected, you can ask Claude to use SynteraIQ tools:

- "What tools are available?"
- "List all projects using the project tools"
- "Search for documents about budgets"
- "Create a new workflow"
- etc.

Claude will automatically discover and use the 40+ tools exposed by SynteraIQ!
