#!/bin/bash

# Script to restart the backend server

echo "🔄 Restarting backend server..."

# Find and kill existing backend process
PID=$(ps aux | grep -E "uvicorn.*main:app" | grep -v grep | awk '{print $2}')

if [ ! -z "$PID" ]; then
    echo "📍 Found backend process with PID: $PID"
    kill $PID
    echo "✅ Stopped backend process"
    sleep 2
else
    echo "ℹ️  No running backend process found"
fi

# Start the backend
echo "🚀 Starting backend server on port 5002..."
cd "$(dirname "$0")/.."
./venv/bin/python -m uvicorn apps.api.main:app --host 0.0.0.0 --port 5002 --reload
