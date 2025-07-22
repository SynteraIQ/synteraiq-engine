#!/bin/bash

# Synteraiq Engine - Development Startup Script
# This script starts all development services

set -e

echo "🚀 Starting Synteraiq Engine Development Environment..."
echo "======================================================"

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

# Check if PostgreSQL is running
if ! brew services list | grep postgresql@14 | grep started > /dev/null; then
    print_status "Starting PostgreSQL..."
    brew services start postgresql@14
    sleep 2
fi

# Start backend server
print_status "Starting backend server..."
./scripts/start_backend.sh &
BACKEND_PID=$!

# Wait for backend to start
sleep 5

# Start frontend development server
print_status "Starting frontend development server..."
cd synteraiq-ui
npm run dev &
FRONTEND_PID=$!

cd ..

print_success "Development environment started!"
echo ""
echo "Services running:"
echo "  - Backend API: http://localhost:5001"
echo "  - Frontend Admin: http://localhost:3001"
echo "  - Frontend Runtime: http://localhost:3002"
echo "  - Frontend Website: http://localhost:3003"
echo ""
echo "Press Ctrl+C to stop all services"

# Function to cleanup on exit
cleanup() {
    echo ""
    print_status "Stopping development services..."
    kill $BACKEND_PID 2>/dev/null || true
    kill $FRONTEND_PID 2>/dev/null || true
    print_success "Development services stopped"
    exit 0
}

# Set up signal handlers
trap cleanup SIGINT SIGTERM

# Wait for background processes
wait
