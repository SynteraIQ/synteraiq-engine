#!/bin/bash

# CapEx Workflow Startup Script
# This script starts the complete CapEx approval workflow system

set -e

echo "🚀 Starting CapEx Approval Workflow System"
echo "=========================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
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

# Check if Docker is running
check_docker() {
    if ! docker info > /dev/null 2>&1; then
        print_error "Docker is not running. Please start Docker and try again."
        print_status "You can start Docker Desktop or run: open -a Docker"
        print_status "On macOS: Start Docker Desktop application"
        print_status "On Linux: Run: sudo systemctl start docker"
        print_status "On Windows: Start Docker Desktop application"
        exit 1
    fi
    print_success "Docker is running"
}

# Check if required ports are available
check_ports() {
    local ports=("7233" "8088" "5433" "8000")
    
    for port in "${ports[@]}"; do
        if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
            print_warning "Port $port is already in use"
        else
            print_success "Port $port is available"
        fi
    done
}

# Install Python dependencies
install_dependencies() {
    print_status "Installing Python dependencies..."
    
    if pip3 install -r requirements.txt; then
        print_success "Dependencies installed successfully"
    else
        print_error "Failed to install dependencies"
        exit 1
    fi
}

# Start Temporal server
start_temporal() {
    print_status "Starting Temporal server..."
    
    if docker-compose -f docker-compose.temporal.yml up -d; then
        print_success "Temporal server started"
        print_status "Temporal Web UI: http://localhost:8088"
    else
        print_error "Failed to start Temporal server"
        exit 1
    fi
    
    # Wait for Temporal to be ready
    print_status "Waiting for Temporal server to be ready..."
    sleep 10
}

# Start the worker
start_worker() {
    print_status "Starting workflow worker..."
    
    # Start worker in background
    python3 run_worker.py &
    WORKER_PID=$!
    
    print_success "Worker started (PID: $WORKER_PID)"
    print_status "Worker logs will be displayed below"
    
    # Wait a moment for worker to start
    sleep 3
}

# Start the API server
start_api() {
    print_status "Starting API server..."
    
    # Start API server in background
    python3 start_backend.py &
    API_PID=$!
    
    print_success "API server started (PID: $API_PID)"
    print_status "API server: http://localhost:5001"
}

# Show system status
show_status() {
    echo ""
    echo "🎯 CapEx Workflow System Status"
    echo "================================"
    echo "✅ Temporal Server: http://localhost:7233"
    echo "✅ Temporal Web UI: http://localhost:8088"
    echo "✅ API Server: http://localhost:8000"
    echo "✅ Worker: Running (PID: $WORKER_PID)"
    echo ""
    echo "📋 Available API Endpoints:"
    echo "   • POST /capex/workflow/start/{proposal_id}"
    echo "   • GET /capex/workflow/status/{workflow_id}"
    echo "   • POST /capex/workflow/approve/{workflow_id}"
    echo "   • GET /capex/workflow/history/{workflow_id}"
    echo ""
    echo "🔧 Test the system:"
    echo "   • Run: python3 test_capex_workflow.py"
    echo "   • Monitor workflows in Temporal Web UI"
    echo ""
    echo "⏹️  To stop the system, press Ctrl+C"
    echo ""
}

# Cleanup function
cleanup() {
    echo ""
    print_status "Shutting down CapEx Workflow System..."
    
    # Kill background processes
    if [ ! -z "$WORKER_PID" ]; then
        print_status "Stopping worker (PID: $WORKER_PID)..."
        kill $WORKER_PID 2>/dev/null || true
    fi
    
    if [ ! -z "$API_PID" ]; then
        print_status "Stopping API server (PID: $API_PID)..."
        kill $API_PID 2>/dev/null || true
    fi
    
    # Stop Temporal
    print_status "Stopping Temporal server..."
    docker-compose -f docker-compose.temporal.yml down
    
    print_success "System shutdown complete"
    exit 0
}

# Set up signal handlers
trap cleanup SIGINT SIGTERM

# Main execution
main() {
    echo "🔍 Checking system requirements..."
    check_docker
    check_ports
    
    echo ""
    echo "📦 Setting up dependencies..."
    install_dependencies
    
    echo ""
    echo "🏗️ Starting services..."
    start_temporal
    start_worker
    start_api
    
    show_status
    
    # Keep the script running
    wait
}

# Run main function
main 