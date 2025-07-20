#!/bin/bash

# CapEx Workflow Kill Script
# This script kills all processes related to the CapEx workflow system

set -e

echo "🛑 Stopping CapEx Workflow System"
echo "================================="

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

# Function to kill processes by name
kill_processes_by_name() {
    local process_name=$1
    local description=$2
    
    print_status "Looking for $description processes..."
    
    # Find PIDs by process name
    local pids=$(pgrep -f "$process_name" 2>/dev/null || true)
    
    if [ -z "$pids" ]; then
        print_warning "No $description processes found"
        return 0
    fi
    
    echo "$pids" | while read -r pid; do
        if [ ! -z "$pid" ]; then
            print_status "Killing $description process (PID: $pid)..."
            kill -TERM "$pid" 2>/dev/null || true
            
            # Wait a moment and force kill if still running
            sleep 2
            if kill -0 "$pid" 2>/dev/null; then
                print_warning "Force killing $description process (PID: $pid)..."
                kill -KILL "$pid" 2>/dev/null || true
            fi
            
            print_success "Killed $description process (PID: $pid)"
        fi
    done
}

# Function to kill processes by port
kill_processes_by_port() {
    local port=$1
    local description=$2
    
    print_status "Looking for processes using port $port ($description)..."
    
    # Find PIDs using the port
    local pids=$(lsof -ti:$port 2>/dev/null || true)
    
    if [ -z "$pids" ]; then
        print_warning "No processes found using port $port"
        return 0
    fi
    
    echo "$pids" | while read -r pid; do
        if [ ! -z "$pid" ]; then
            print_status "Killing process using port $port (PID: $pid)..."
            kill -TERM "$pid" 2>/dev/null || true
            
            # Wait a moment and force kill if still running
            sleep 2
            if kill -0 "$pid" 2>/dev/null; then
                print_warning "Force killing process using port $port (PID: $pid)..."
                kill -KILL "$pid" 2>/dev/null || true
            fi
            
            print_success "Killed process using port $port (PID: $pid)"
        fi
    done
}

# Function to stop Docker containers
stop_docker_containers() {
    print_status "Stopping Docker containers..."
    
    # Check if Docker is running
    if ! docker info > /dev/null 2>&1; then
        print_warning "Docker is not running, skipping container cleanup"
        return 0
    fi
    
    # Stop Temporal containers
    if docker-compose -f docker-compose.temporal.yml down 2>/dev/null; then
        print_success "Stopped Temporal containers"
    else
        print_warning "No Temporal containers found or already stopped"
    fi
    
    # Stop any other related containers
    local containers=$(docker ps --filter "name=capex" --filter "name=temporal" --format "{{.ID}}" 2>/dev/null || true)
    
    if [ ! -z "$containers" ]; then
        echo "$containers" | while read -r container_id; do
            if [ ! -z "$container_id" ]; then
                print_status "Stopping container: $container_id"
                docker stop "$container_id" 2>/dev/null || true
                print_success "Stopped container: $container_id"
            fi
        done
    fi
}

# Function to kill Docker runner processes
kill_docker_runner_processes() {
    print_status "Looking for Docker runner processes..."
    
    # Kill Docker runner processes
    kill_processes_by_name "docker-runner" "Docker Runner"
    kill_processes_by_name "docker-run" "Docker Run"
    kill_processes_by_name "docker-compose" "Docker Compose"
    
    # Kill any Docker-related Python processes
    kill_processes_by_name "docker" "Docker Python"
    
    # Kill processes that might be Docker runners
    local docker_runner_pids=$(pgrep -f "docker.*run\|docker.*compose\|docker.*runner" 2>/dev/null || true)
    
    if [ ! -z "$docker_runner_pids" ]; then
        echo "$docker_runner_pids" | while read -r pid; do
            if [ ! -z "$pid" ]; then
                print_status "Killing Docker runner process (PID: $pid)..."
                kill -TERM "$pid" 2>/dev/null || true
                
                # Wait a moment and force kill if still running
                sleep 2
                if kill -0 "$pid" 2>/dev/null; then
                    print_warning "Force killing Docker runner process (PID: $pid)..."
                    kill -KILL "$pid" 2>/dev/null || true
                fi
                
                print_success "Killed Docker runner process (PID: $pid)"
            fi
        done
    else
        print_warning "No Docker runner processes found"
    fi
}

# Function to clean up temporary files
cleanup_temp_files() {
    print_status "Cleaning up temporary files..."
    
    # Remove any temporary files created by the workflow system
    local temp_files=(
        "*.log"
        "*.pid"
        "worker_*.log"
        "api_*.log"
        "temporal_*.log"
    )
    
    for pattern in "${temp_files[@]}"; do
        if ls $pattern 2>/dev/null; then
            rm -f $pattern
            print_success "Cleaned up $pattern"
        fi
    done
}

# Function to check if processes are still running
check_remaining_processes() {
    print_status "Checking for remaining processes..."
    
    local remaining_processes=()
    
    # Check for Python processes related to our system
    if pgrep -f "run_worker.py\|run_server.py\|start_backend.py\|test_capex_workflow.py" > /dev/null; then
        remaining_processes+=("Python workflow processes")
    fi
    
    # Check for processes using our ports
    local ports=("7233" "8088" "5433" "5001" "8000")
    for port in "${ports[@]}"; do
        if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
            remaining_processes+=("Process using port $port")
        fi
    done
    
    # Check for Docker containers (only if Docker is running)
    if docker info > /dev/null 2>&1; then
        if docker ps --filter "name=capex" --filter "name=temporal" --format "{{.Names}}" | grep -q .; then
            remaining_processes+=("Docker containers")
        fi
    fi
    
    # Check for Docker runner processes
    if pgrep -f "docker.*run\|docker.*compose\|docker.*runner" > /dev/null; then
        remaining_processes+=("Docker runner processes")
    fi
    
    if [ ${#remaining_processes[@]} -eq 0 ]; then
        print_success "All CapEx workflow processes have been stopped"
    else
        print_warning "Some processes may still be running:"
        for process in "${remaining_processes[@]}"; do
            echo "   • $process"
        done
        echo ""
        print_status "You may need to manually stop these processes"
    fi
}

# Main execution
main() {
    echo "🔍 Stopping CapEx Workflow System processes..."
    echo ""
    
    # Kill Python processes
    kill_processes_by_name "run_worker.py" "Temporal Worker"
    kill_processes_by_name "run_server.py" "API Server"
    kill_processes_by_name "start_backend.py" "Backend Server"
    kill_processes_by_name "test_capex_workflow.py" "Test Script"
    
    echo ""
    
    # Kill processes by port
    kill_processes_by_port "7233" "Temporal Server"
    kill_processes_by_port "8088" "Temporal Web UI"
    kill_processes_by_port "5433" "Temporal PostgreSQL"
    kill_processes_by_port "5001" "Docker Runner"
    kill_processes_by_port "8000" "API Server"
    
    echo ""
    
    # Kill Docker runner processes
    kill_docker_runner_processes
    
    echo ""
    
    # Stop Docker containers
    stop_docker_containers
    
    echo ""
    
    # Clean up temporary files
    cleanup_temp_files
    
    echo ""
    
    # Check remaining processes
    check_remaining_processes
    
    echo ""
    print_success "CapEx Workflow System shutdown complete!"
    echo ""
    echo "📋 Summary:"
    echo "   • Killed Python workflow processes"
    echo "   • Stopped processes using workflow ports"
    echo "   • Killed Docker runner processes"
    echo "   • Stopped Docker containers"
    echo "   • Cleaned up temporary files"
    echo ""
    echo "🚀 To restart the system, run: ./start_capex_workflow.sh"
}

# Run main function
main 