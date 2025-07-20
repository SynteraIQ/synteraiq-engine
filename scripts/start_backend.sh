#!/bin/bash

echo "Starting Synteraiq Engine Backend Server..."
echo "=========================================="

# Change to project root directory
cd "$(dirname "$0")/.."

# Kill any existing processes on port 5001
echo "Killing existing processes on port 5001..."
lsof -ti:5001 | xargs kill -9 2>/dev/null || true
pkill -f "uvicorn.*5001" 2>/dev/null || true

# Wait a moment
sleep 2

# Activate virtual environment and start the server with proper configuration
echo "Starting FastAPI server..."
source venv/bin/activate && PYTHONPATH=. ./venv/bin/python -m uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 5001 