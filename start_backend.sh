#!/bin/bash

echo "Starting Synteraiq Engine Backend Server..."
echo "=========================================="

# Kill any existing processes on port 5001
echo "Killing existing processes on port 5001..."
lsof -ti:5001 | xargs kill -9 2>/dev/null || true

# Wait a moment
sleep 2

# Start the test server
echo "Starting test server..."
python3 test_server.py 