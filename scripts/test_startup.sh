#!/bin/bash

echo "Testing Synteraiq Engine Startup Configuration..."
echo "================================================"

# Change to project root directory
cd "$(dirname "$0")/.."

# Test 1: Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found"
    exit 1
else
    echo "✅ Virtual environment found"
fi

# Test 2: Check if FastAPI is installed
if source venv/bin/activate && ./venv/bin/python -c "import fastapi; print('✅ FastAPI installed')" 2>/dev/null; then
    echo "✅ FastAPI is installed"
else
    echo "❌ FastAPI is not installed"
    exit 1
fi

# Test 3: Check if main app can be imported
if source venv/bin/activate && PYTHONPATH=. ./venv/bin/python -c "from apps.api.main import app; print('✅ Main app can be imported')" 2>/dev/null; then
    echo "✅ Main app can be imported"
else
    echo "❌ Main app cannot be imported"
    exit 1
fi

# Test 4: Check if PostgreSQL is running
if pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    echo "✅ PostgreSQL is running"
else
    echo "❌ PostgreSQL is not running"
    echo "   Start it with: brew services start postgresql@14"
fi

echo ""
echo "🎉 Startup configuration test completed!"
echo "You can now run: ./scripts/start_backend.sh or ./scripts/start_dev.sh" 