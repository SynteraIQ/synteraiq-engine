#!/usr/bin/env node
/**
 * MCP WebSocket Bridge for Claude Desktop
 *
 * This creates a stdio-based MCP server that Claude Desktop can connect to,
 * which then connects to your SynteraIQ WebSocket MCP Gateway.
 *
 * Usage:
 *   node mcp-websocket-bridge.js ws://localhost:8000/api/v1/mcp/ws?token=YOUR_TOKEN
 */

const WebSocket = require('ws');
const readline = require('readline');

// Get WebSocket URL from command line argument
const wsUrl = process.argv[2];

if (!wsUrl) {
  console.error('Usage: node mcp-websocket-bridge.js <websocket-url>');
  console.error('Example: node mcp-websocket-bridge.js "ws://localhost:8000/api/v1/mcp/ws?token=YOUR_TOKEN"');
  process.exit(1);
}

console.error(`[Bridge] Connecting to ${wsUrl}...`);

let ws = null;
let messageQueue = [];
let isConnected = false;

// Create WebSocket connection
function connect() {
  ws = new WebSocket(wsUrl);

  ws.on('open', () => {
    console.error('[Bridge] WebSocket connected!');
    isConnected = true;

    // Send any queued messages
    while (messageQueue.length > 0) {
      const msg = messageQueue.shift();
      ws.send(msg);
    }
  });

  ws.on('message', (data) => {
    const message = data.toString();
    console.error('[Bridge] <- Received:', message);

    // Forward to stdout for Claude Desktop
    console.log(message);
  });

  ws.on('error', (error) => {
    console.error('[Bridge] WebSocket error:', error.message);
  });

  ws.on('close', () => {
    console.error('[Bridge] WebSocket closed');
    isConnected = false;
    process.exit(1);
  });
}

// Connect to WebSocket
connect();

// Read from stdin (messages from Claude Desktop)
const rl = readline.createInterface({
  input: process.stdin,
  output: process.stdout,
  terminal: false
});

rl.on('line', (line) => {
  if (!line.trim()) return;

  console.error('[Bridge] -> Sending:', line);

  if (isConnected && ws.readyState === WebSocket.OPEN) {
    ws.send(line);
  } else {
    // Queue message until connected
    messageQueue.push(line);
  }
});

rl.on('close', () => {
  console.error('[Bridge] stdin closed');
  if (ws) {
    ws.close();
  }
  process.exit(0);
});

// Handle process termination
process.on('SIGINT', () => {
  console.error('[Bridge] Shutting down...');
  if (ws) {
    ws.close();
  }
  process.exit(0);
});

process.on('SIGTERM', () => {
  console.error('[Bridge] Shutting down...');
  if (ws) {
    ws.close();
  }
  process.exit(0);
});
