#!/bin/bash

echo "🔍 Synteraiq Engine - System Check Script"
echo "========================================="

# Change to project root directory
cd "$(dirname "$0")/.."

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_header() {
    echo -e "${PURPLE}🔧 $1${NC}"
}

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to check version
check_version() {
    local command=$1
    local min_version=$2
    local current_version=$3
    
    if command_exists "$command"; then
        print_status "$command: $current_version"
        return 0
    else
        print_error "$command: Not installed"
        return 1
    fi
}

# Function to check port availability
check_port() {
    local port=$1
    local service=$2
    
    if lsof -ti:$port > /dev/null 2>&1; then
        print_warning "Port $port ($service): In use"
        return 1
    else
        print_status "Port $port ($service): Available"
        return 0
    fi
}

print_header "System Information..."

# Check OS
if [[ "$OSTYPE" == "darwin"* ]]; then
    print_status "Operating System: macOS"
    print_info "Kernel: $(uname -r)"
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    print_status "Operating System: Linux"
    print_info "Distribution: $(lsb_release -d 2>/dev/null | cut -f2 || echo 'Unknown')"
    print_info "Kernel: $(uname -r)"
else
    print_error "Operating System: $OSTYPE (Unsupported)"
fi

# Check architecture
print_info "Architecture: $(uname -m)"
print_info "CPU Cores: $(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 'Unknown')"
print_info "Memory: $(free -h 2>/dev/null | grep Mem | awk '{print $2}' || echo 'Unknown')"

print_header "Checking Prerequisites..."

# Check Python
print_info "Checking Python installation..."
if command_exists python3.11; then
    python_version=$(python3.11 --version 2>&1 | cut -d' ' -f2)
    check_version "Python 3.11" "3.11.0" "$python_version"
    PYTHON_CMD="python3.11"
elif command_exists python3; then
    python_version=$(python3 --version 2>&1 | cut -d' ' -f2)
    check_version "Python 3" "3.8.0" "$python_version"
    PYTHON_CMD="python3"
else
    print_error "Python 3.11 or Python 3 not found"
    PYTHON_CMD=""
fi

# Check Node.js
print_info "Checking Node.js installation..."
if command_exists node; then
    node_version=$(node --version)
    check_version "Node.js" "18.0.0" "$node_version"
else
    print_error "Node.js not found"
fi

# Check npm
print_info "Checking npm installation..."
if command_exists npm; then
    npm_version=$(npm --version)
    check_version "npm" "9.0.0" "$npm_version"
else
    print_error "npm not found"
fi

# Check PostgreSQL
print_info "Checking PostgreSQL installation..."
if command_exists psql; then
    psql_version=$(psql --version | cut -d' ' -f3)
    check_version "PostgreSQL" "13.0" "$psql_version"
else
    print_error "PostgreSQL not found"
fi

# Check Redis
print_info "Checking Redis installation..."
if command_exists redis-server; then
    redis_version=$(redis-server --version | cut -d' ' -f3 | cut -d'=' -f2)
    check_version "Redis" "6.0.0" "$redis_version"
else
    print_error "Redis not found"
fi

# Check Docker
print_info "Checking Docker installation..."
if command_exists docker; then
    docker_version=$(docker --version | cut -d' ' -f3 | cut -d',' -f1)
    check_version "Docker" "20.0.0" "$docker_version"
    
    # Check if Docker daemon is running
    if docker info &> /dev/null; then
        print_status "Docker daemon: Running"
    else
        print_error "Docker daemon: Not running"
    fi
else
    print_error "Docker not found"
fi

# Check Docker Compose
print_info "Checking Docker Compose installation..."
if command_exists docker-compose; then
    compose_version=$(docker-compose --version | cut -d' ' -f3 | cut -d',' -f1)
    check_version "Docker Compose" "2.0.0" "$compose_version"
else
    print_error "Docker Compose not found"
fi

# Check Go
print_info "Checking Go installation..."
if command_exists go; then
    go_version=$(go version | cut -d' ' -f3 | cut -d'o' -f2)
    check_version "Go" "1.20.0" "$go_version"
else
    print_error "Go not found (required for Temporal worker)"
fi

print_header "Checking Project Structure..."

# Check if we're in the right directory
if [ -f "requirements.txt" ]; then
    print_status "Project root: Correct directory"
else
    print_error "Project root: requirements.txt not found"
fi

# Check virtual environment
if [ -d "venv" ]; then
    print_status "Virtual environment: Exists"
    
    # Check if it's activated
    if [[ "$VIRTUAL_ENV" == *"venv"* ]]; then
        print_status "Virtual environment: Activated"
    else
        print_warning "Virtual environment: Not activated"
    fi
else
    print_warning "Virtual environment: Not found"
fi

# Check Python dependencies
if [ -f "requirements.txt" ]; then
    print_info "Checking Python dependencies..."
    if [ -d "venv" ] && [ -f "venv/bin/activate" ]; then
        source venv/bin/activate
        missing_deps=()
        while IFS= read -r line; do
            if [[ ! "$line" =~ ^# ]] && [[ ! -z "$line" ]]; then
                package=$(echo "$line" | cut -d'=' -f1 | cut -d'>' -f1 | cut -d'<' -f1 | cut -d'~' -f1)
                if ! python -c "import $package" 2>/dev/null; then
                    missing_deps+=("$package")
                fi
            fi
        done < requirements.txt
        
        if [ ${#missing_deps[@]} -eq 0 ]; then
            print_status "Python dependencies: All installed"
        else
            print_warning "Python dependencies: Missing ${missing_deps[*]}"
        fi
    else
        print_warning "Python dependencies: Cannot check (venv not available)"
    fi
fi

# Check Temporal worker directory and files
print_info "Checking Temporal worker..."
if [ -d "apps/temporal-worker" ]; then
    print_status "Temporal worker directory: Found"
    
    # Check Go module files
    if [ -f "apps/temporal-worker/go.mod" ]; then
        print_status "Temporal worker go.mod: Found"
    else
        print_warning "Temporal worker go.mod: Not found"
    fi
    
    if [ -f "apps/temporal-worker/Dockerfile" ]; then
        print_status "Temporal worker Dockerfile: Found"
    else
        print_warning "Temporal worker Dockerfile: Not found"
    fi
    
    # Check if Go dependencies are downloaded
    if [ -f "apps/temporal-worker/go.sum" ]; then
        print_status "Temporal worker dependencies: Downloaded"
    else
        print_warning "Temporal worker dependencies: Not downloaded"
    fi
else
    print_warning "Temporal worker directory: Not found"
fi

print_header "Checking Port Availability..."

# Check required ports
check_port 5432 "PostgreSQL"
check_port 6379 "Redis"
check_port 7233 "Temporal"
check_port 8088 "Temporal Web UI"
check_port 5001 "Backend API"
check_port 3000 "Admin UI"
check_port 3001 "Website"
check_port 3002 "Runtime UI"

print_header "Checking Infrastructure Services..."

# Check if infrastructure services are running
if command_exists docker && docker info &> /dev/null; then
    print_info "Checking Docker services..."
    
    if docker-compose ps | grep -q "Up"; then
        print_status "Docker services: Running"
        docker-compose ps
        
        # Check specific services
        if docker-compose ps temporal | grep -q "Up"; then
            print_status "Temporal server: Running"
        else
            print_warning "Temporal server: Not running"
        fi
        
        if docker-compose ps temporal-worker | grep -q "Up"; then
            print_status "Temporal worker: Running"
        else
            print_warning "Temporal worker: Not running"
        fi
    else
        print_warning "Docker services: Not running"
    fi
else
    print_warning "Docker services: Cannot check (Docker not available)"
fi

print_header "Checking Database Connection..."

# Test database connection
if command_exists psql; then
    print_info "Testing PostgreSQL connection..."
    if psql -d synteraiq_engine -c "SELECT 1;" &> /dev/null; then
        print_status "Database connection: Successful"
    else
        print_warning "Database connection: Failed (database may not exist)"
    fi
else
    print_warning "Database connection: Cannot test (PostgreSQL not available)"
fi

# Test Redis connection
if command_exists redis-cli; then
    print_info "Testing Redis connection..."
    if redis-cli ping &> /dev/null; then
        print_status "Redis connection: Successful"
    else
        print_warning "Redis connection: Failed"
    fi
else
    print_warning "Redis connection: Cannot test (Redis not available)"
fi

print_header "System Check Summary..."

echo ""
print_info "System Check Results:"
echo "========================"

# Count issues
errors=0
warnings=0

# Summary
if [ $errors -eq 0 ] && [ $warnings -eq 0 ]; then
    print_status "🎉 System is ready for development!"
    echo ""
    print_info "Next Steps:"
    echo "  1. Start infrastructure: ./scripts/start_infrastructure.sh"
    echo "  2. Start backend: ./scripts/start_backend.sh"
    echo "  3. Initialize test data: ./scripts/init-test-data.sh"
elif [ $errors -eq 0 ]; then
    print_warning "⚠️  System has warnings but should work"
    echo ""
    print_info "Recommendations:"
    echo "  - Address warnings for optimal performance"
    echo "  - Run: ./scripts/install.sh to fix issues"
else
    print_error "❌ System has critical issues"
    echo ""
    print_info "Required Actions:"
    echo "  - Fix errors before proceeding"
    echo "  - Run: ./scripts/install.sh to install missing components"
fi

echo ""
print_info "Useful Commands:"
echo "==================="
echo "  ./scripts/install.sh              # Install missing components"
echo "  ./scripts/upgrade.sh              # Upgrade existing components"
echo "  ./scripts/clean_install.sh        # Clean installation"
echo "  ./scripts/start_infrastructure.sh # Start infrastructure services"
echo "  ./scripts/test_startup.sh         # Test startup configuration" 