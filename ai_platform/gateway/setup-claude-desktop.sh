#!/bin/bash
# Setup script for connecting Claude Desktop to SynteraIQ MCP Gateway

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
BRIDGE_PATH="$SCRIPT_DIR/mcp-websocket-bridge.js"

echo "=== SynteraIQ MCP Gateway - Claude Desktop Setup ==="
echo ""

# Check if Node.js is installed
if ! command -v node &> /dev/null; then
    echo "❌ Node.js is not installed. Please install Node.js first."
    exit 1
fi

echo "✓ Node.js is installed"

# Install dependencies if needed
if [ ! -d "$SCRIPT_DIR/node_modules" ]; then
    echo "Installing dependencies..."
    cd "$SCRIPT_DIR"
    npm install
    cd - > /dev/null
fi

echo "✓ Dependencies installed"
echo ""

# Get user credentials
read -p "Enter your SynteraIQ email: " email
read -sp "Enter your password: " password
echo ""
echo ""

# Login to get token
echo "Logging in to SynteraIQ..."
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$email\",\"password\":\"$password\"}" | jq -r '.access_token')

if [ -z "$TOKEN" ] || [ "$TOKEN" = "null" ]; then
    echo "❌ Login failed. Please check your credentials and ensure the API is running."
    exit 1
fi

echo "✓ Successfully authenticated"
echo ""

# Determine Claude Desktop config location
if [[ "$OSTYPE" == "darwin"* ]]; then
    CONFIG_DIR="$HOME/Library/Application Support/Claude"
elif [[ "$OSTYPE" == "msys" ]] || [[ "$OSTYPE" == "win32" ]]; then
    CONFIG_DIR="$APPDATA/Claude"
else
    CONFIG_DIR="$HOME/.config/Claude"
fi

CONFIG_FILE="$CONFIG_DIR/claude_desktop_config.json"

# Create config directory if it doesn't exist
mkdir -p "$CONFIG_DIR"

# Create or update config file
if [ -f "$CONFIG_FILE" ]; then
    echo "⚠️  Claude Desktop config already exists at:"
    echo "   $CONFIG_FILE"
    echo ""
    read -p "Do you want to backup and update it? (y/n) " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        cp "$CONFIG_FILE" "$CONFIG_FILE.backup.$(date +%s)"
        echo "✓ Backup created"
    else
        echo "Skipping config update. Manual configuration required."
        echo ""
        echo "Add this to your config:"
        cat <<EOF
{
  "mcpServers": {
    "synteraiq": {
      "command": "node",
      "args": [
        "$BRIDGE_PATH",
        "ws://localhost:8000/api/v1/mcp/ws?token=$TOKEN"
      ]
    }
  }
}
EOF
        exit 0
    fi
fi

# Write config
cat > "$CONFIG_FILE" <<EOF
{
  "mcpServers": {
    "synteraiq": {
      "command": "node",
      "args": [
        "$BRIDGE_PATH",
        "ws://localhost:8000/api/v1/mcp/ws?token=$TOKEN"
      ]
    }
  }
}
EOF

echo "✓ Claude Desktop config updated"
echo ""

# Show token expiration
echo "Token Information:"
EXP=$(echo "$TOKEN" | cut -d'.' -f2 | base64 -D 2>/dev/null | jq -r '.exp')
if [ ! -z "$EXP" ] && [ "$EXP" != "null" ]; then
    if [[ "$OSTYPE" == "darwin"* ]]; then
        EXP_DATE=$(date -r "$EXP" "+%Y-%m-%d %H:%M:%S")
    else
        EXP_DATE=$(date -d "@$EXP" "+%Y-%m-%d %H:%M:%S")
    fi
    echo "  Expires: $EXP_DATE"
fi
echo ""

echo "=== Setup Complete ==="
echo ""
echo "Next steps:"
echo "1. Restart Claude Desktop completely (Cmd+Q then reopen)"
echo "2. Look for 'synteraiq' in the MCP servers indicator"
echo "3. In a new chat, ask: 'What tools are available?'"
echo ""
echo "If your token expires, run this script again to refresh it."
echo ""
