#!/bin/bash

echo "🚀 Starting Temporal Server Locally..."

# Check if temporal CLI is installed
if ! command -v temporal &> /dev/null; then
    echo "❌ Temporal CLI not found. Installing..."
    # For macOS
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install temporal
    else
        echo "Please install Temporal CLI manually: https://docs.temporal.io/cli"
        exit 1
    fi
fi

echo "✅ Starting Temporal development server..."
temporal server start-dev

echo "✅ Temporal server started successfully!"
echo "📊 Temporal Web UI: http://localhost:8233"
echo "🔗 Temporal Server: localhost:7233" 