#!/bin/bash

# 🧹 Synteraiq Engine - Cleanup Script
# ====================================
# This script cleans up the backend development environment for a fresh start

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

echo "🧹 Synteraiq Engine - Environment Cleanup"
echo "This script will clean up the backend development environment"
echo ""

# Confirmation
read -p "Are you sure you want to clean up the environment? This will remove all cached files and data. (y/N): " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    print_warning "Cleanup cancelled."
    exit 0
fi

print_status "Stopping all running services..."
pkill -f "python.*run_server" || true
pkill -f "temporal" || true
pkill -f "uvicorn" || true

print_status "Removing Python virtual environments..."
rm -rf venv/ || true
rm -rf .venv/ || true
rm -rf env/ || true

print_status "Cleaning Python cache..."
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find . -type f -name "*.pyc" -delete 2>/dev/null || true
find . -type f -name "*.pyo" -delete 2>/dev/null || true
find . -type f -name "*.pyd" -delete 2>/dev/null || true

print_status "Cleaning build artifacts..."
rm -rf *.egg-info/ || true
rm -rf .pytest_cache/ || true
rm -rf .coverage || true
rm -rf htmlcov/ || true

print_status "Cleaning logs..."
rm -rf logs/ || true
rm -f *.log || true

print_status "Cleaning temporary files..."
rm -rf /tmp/temporal.db || true
rm -rf /tmp/temporal.db-shm || true
rm -rf /tmp/temporal.db-wal || true

print_status "Cleaning Docker resources (if any)..."
docker system prune -f || true
docker volume prune -f || true

print_status "Resetting database..."
dropdb synteraiq_engine 2>/dev/null || print_warning "Database might not exist"
createdb synteraiq_engine 2>/dev/null || print_warning "Database might already exist"

print_success "Cleanup completed!"
echo ""
echo "Next steps:"
echo "1. Run fresh installation: ./setup-fresh-install.sh"
echo "2. Or run quick setup: ./setup-quick.sh"
echo ""
echo "The backend environment is now clean and ready for a fresh setup." 