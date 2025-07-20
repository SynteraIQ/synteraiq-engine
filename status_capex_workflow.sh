#!/bin/bash

# CapEx Workflow Status Script
# This script checks the status of all CapEx workflow processes

echo "📊 CapEx Workflow System Status"
echo "================================"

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
    echo -e "${GREEN}[RUNNING]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[STOPPED]${NC} $1"
}

echo ""
echo "🔍 Checking system components..."
echo ""

# Check Docker status
echo "🐳 Docker Status:"
if docker info > /dev/null 2>&1; then
    print_success "Docker is running"
    
    # Check Docker containers
    echo "   📦 Docker Containers:"
    containers=$(docker ps --filter "name=capex" --filter "name=temporal" --format "{{.Names}} - {{.Status}}" 2>/dev/null || true)
    
    if [ ! -z "$containers" ]; then
        echo "$containers" | while read -r container; do
            if [ ! -z "$container" ]; then
                echo "      ✅ $container"
            fi
        done
    else
        print_warning "   No CapEx/Temporal containers running"
    fi
else
    print_error "Docker is not running"
fi

echo ""

# Check Python processes
echo "🐍 Python Processes:"
python_processes=(
    "run_worker.py:Temporal Worker"
    "run_server.py:API Server"
    "start_backend.py:Backend Server"
    "test_capex_workflow.py:Test Script"
)

for process_info in "${python_processes[@]}"; do
    IFS=':' read -r process_name description <<< "$process_info"
    
    if pgrep -f "$process_name" > /dev/null; then
        pids=$(pgrep -f "$process_name")
        echo "$pids" | while read -r pid; do
            if [ ! -z "$pid" ]; then
                print_success "   $description (PID: $pid)"
            fi
        done
    else
        print_error "   $description"
    fi
done

echo ""

# Check port usage
echo "🔌 Port Status:"
ports=(
    "7233:Temporal Server"
    "8088:Temporal Web UI"
    "5433:Temporal PostgreSQL"
    "5001:Docker Runner"
    "8000:API Server"
)

for port_info in "${ports[@]}"; do
    IFS=':' read -r port description <<< "$port_info"
    
    if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
        pids=$(lsof -ti:$port)
        echo "$pids" | while read -r pid; do
            if [ ! -z "$pid" ]; then
                print_success "   Port $port ($description) - PID: $pid"
            fi
        done
    else
        print_error "   Port $port ($description) - Not in use"
    fi
done

echo ""

# Check Docker runner processes
echo "🏃 Docker Runner Processes:"
docker_runner_processes=(
    "docker.*run:Docker Run"
    "docker.*compose:Docker Compose"
    "docker.*runner:Docker Runner"
)

for process_info in "${docker_runner_processes[@]}"; do
    IFS=':' read -r process_pattern description <<< "$process_info"
    
    if pgrep -f "$process_pattern" > /dev/null; then
        pids=$(pgrep -f "$process_pattern")
        echo "$pids" | while read -r pid; do
            if [ ! -z "$pid" ]; then
                print_success "   $description (PID: $pid)"
            fi
        done
    else
        print_error "   $description"
    fi
done

echo ""

# System summary
echo "📋 System Summary:"
echo "=================="

# Count running components
running_count=0
total_count=0

# Count Docker containers
if docker info > /dev/null 2>&1; then
    container_count=$(docker ps --filter "name=capex" --filter "name=temporal" --format "{{.ID}}" | wc -l)
    running_count=$((running_count + container_count))
    total_count=$((total_count + 4))  # Expected containers: temporal, postgresql, temporal-web
else
    total_count=$((total_count + 4))
fi

# Count Python processes
for process_name in "run_worker.py" "run_server.py" "start_backend.py" "test_capex_workflow.py"; do
    if pgrep -f "$process_name" > /dev/null; then
        running_count=$((running_count + 1))
    fi
    total_count=$((total_count + 1))
done

# Count active ports
for port in "7233" "8088" "5433" "5001" "8000"; do
    if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
        running_count=$((running_count + 1))
    fi
    total_count=$((total_count + 1))
done

# Display summary
if [ $running_count -eq $total_count ]; then
    print_success "All components are running ($running_count/$total_count)"
elif [ $running_count -gt 0 ]; then
    print_warning "Some components are running ($running_count/$total_count)"
else
    print_error "No components are running ($running_count/$total_count)"
fi

echo ""
echo "🔧 Quick Actions:"
echo "   • Start system: ./start_capex_workflow.sh"
echo "   • Stop system: ./kill_capex_workflow.sh"
echo "   • Test workflow: python3 test_capex_workflow.py"
echo "   • View logs: docker-compose -f docker-compose.temporal.yml logs"
echo ""
echo "🌐 Access Points:"
echo "   • Temporal Web UI: http://localhost:8088"
echo "   • API Server: http://localhost:8000"
echo "   • Backend Server: http://localhost:5001" 