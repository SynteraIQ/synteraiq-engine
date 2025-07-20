#!/bin/bash

# Start Temporal using CLI (like synteraiq-platform)
echo "🚀 Starting Temporal Server using CLI..."
echo "📋 This uses the same method as the working synteraiq-platform"
echo ""

# Check if temporal CLI is installed
if ! command -v temporal &> /dev/null; then
    echo "❌ Temporal CLI is not installed. Please install it first:"
    echo "   brew install temporal"
    exit 1
fi

echo "✅ Temporal CLI found: $(which temporal)"
echo ""

# Start Temporal server in development mode
echo "🔧 Starting Temporal server in development mode..."
echo "   This will start with SQLite backend (simpler than PostgreSQL)"
echo "   Web UI will be available at: http://localhost:8233"
echo "   Server will be available at: localhost:7233"
echo ""
echo "⏹️  Press Ctrl+C to stop the server"
echo ""

temporal server start-dev 