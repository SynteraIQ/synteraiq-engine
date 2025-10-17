#!/bin/bash
set -e

echo "=== Restarting Temporal Workers with Fresh Code ==="
echo ""

# Stop workers
echo "1. Stopping old workers..."
sudo pkill -f 'flow.temporal.worker' || true
sleep 2

# Clear cache
echo "2. Clearing Python cache..."
sudo rm -rf flow/__pycache__ 2>/dev/null || true
sudo rm -rf flow/*/__pycache__ 2>/dev/null || true
sudo rm -rf flow/*/*/__pycache__ 2>/dev/null || true
sudo rm -rf core_platform/__pycache__ 2>/dev/null || true
sudo rm -rf core_platform/*/__pycache__ 2>/dev/null || true
sudo rm -rf core_platform/*/*/__pycache__ 2>/dev/null || true
sudo rm -rf core_platform/*/*/*/__pycache__ 2>/dev/null || true

# Find and remove all .pyc files
echo "3. Removing .pyc files..."
sudo find flow core_platform -name "*.pyc" -delete 2>/dev/null || true

echo "4. Invalidating Python caches..."
python3 -c "import importlib; importlib.invalidate_caches(); print('✓ Caches invalidated')"

echo ""
echo "✅ Cache cleared! Ready to start fresh worker."
echo ""
echo "To start the worker, run:"
echo "  python -m flow.temporal.worker"
echo ""
echo "Or in background:"
echo "  nohup python -m flow.temporal.worker > temporal-worker.log 2>&1 &"
