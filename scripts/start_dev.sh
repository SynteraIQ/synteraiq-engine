#!/bin/bash

echo "Starting Synteraiq Engine Backend Server (Development Mode)..."
echo "============================================================="

# Change to project root directory
cd "$(dirname "$0")/.."

# Kill any existing processes on port 5001
echo "Killing existing processes on port 5001..."
lsof -ti:5001 | xargs kill -9 2>/dev/null || true
pkill -f "uvicorn.*5001" 2>/dev/null || true

# Wait a moment
sleep 2

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found. Please run setup-backend.sh first."
    exit 1
fi

# Check if PostgreSQL is running
if ! pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    echo "❌ PostgreSQL is not running. Please start PostgreSQL first."
    exit 1
fi

# Activate virtual environment and start the server with development configuration
echo "Starting FastAPI server in development mode..."
echo "API URL: http://localhost:5001"
echo "Health Check: http://localhost:5001/health"
echo "Auth Test: http://localhost:5001/auth/test-token"
echo "API Docs: http://localhost:5001/docs"
echo "Press Ctrl+C to stop the server"
echo ""

source venv/bin/activate && PYTHONPATH=. ./venv/bin/python -m uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 5001 --log-level debug 