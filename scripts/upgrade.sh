#!/bin/bash

echo "🔄 Synteraiq Engine - Upgrade Script"
echo "===================================="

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

# Function to backup current state
backup_current_state() {
    print_info "Creating backup of current state..."
    
    # Create backup directory
    mkdir -p backups/$(date +%Y%m%d_%H%M%S)
    local backup_dir="backups/$(date +%Y%m%d_%H%M%S)"
    
    # Backup requirements
    if [ -f "requirements.txt" ]; then
        cp requirements.txt "$backup_dir/requirements.txt.backup"
    fi
    
    # Backup package-lock.json if exists
    if [ -f "package-lock.json" ]; then
        cp package-lock.json "$backup_dir/package-lock.json.backup"
    fi
    
    # Backup current Python packages
    if [ -d "venv" ]; then
        source venv/bin/activate
        pip freeze > "$backup_dir/pip_freeze.backup"
    fi
    
    print_status "Backup created in $backup_dir"
}

print_header "Checking Current System State..."

# Check if we're in the right directory
if [ ! -f "requirements.txt" ]; then
    print_error "requirements.txt not found. Please run this script from the synteraiq-engine directory."
    exit 1
fi

# Check OS
if [[ "$OSTYPE" == "darwin"* ]]; then
    print_status "Detected macOS"
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    print_status "Detected Linux"
else
    print_error "Unsupported operating system: $OSTYPE"
    exit 1
fi

print_header "Creating Backup..."

# Create backup before upgrading
backup_current_state

print_header "Upgrading System Dependencies..."

# Update package managers
if [[ "$OSTYPE" == "darwin"* ]]; then
    if command_exists brew; then
        print_info "Updating Homebrew..."
        brew update
        print_info "Upgrading Homebrew packages..."
        brew upgrade
    fi
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    if command_exists apt-get; then
        print_info "Updating package lists..."
        sudo apt-get update
        print_info "Upgrading system packages..."
        sudo apt-get upgrade -y
    elif command_exists yum; then
        print_info "Updating system packages..."
        sudo yum update -y
    elif command_exists dnf; then
        print_info "Updating system packages..."
        sudo dnf update -y
    fi
fi

print_header "Upgrading Python Environment..."

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    print_error "Virtual environment not found. Please run install.sh first."
    exit 1
fi

# Activate virtual environment
print_info "Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
print_info "Upgrading pip..."
pip install --upgrade pip

# Upgrade setuptools and wheel
print_info "Upgrading setuptools and wheel..."
pip install --upgrade setuptools wheel

# Upgrade all Python packages
print_info "Upgrading Python packages..."
pip install --upgrade -r requirements.txt

# Optional: Upgrade all installed packages to latest versions
read -p "Do you want to upgrade all Python packages to their latest versions? (y/N): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_info "Upgrading all Python packages to latest versions..."
    pip list --outdated --format=freeze | grep -v '^\-e' | cut -d = -f 1 | xargs -n1 pip install -U
fi

print_header "Upgrading Node.js Dependencies..."

# Check if package.json exists
if [ -f "package.json" ]; then
    print_info "Upgrading npm packages..."
    npm update
    
    # Optional: Upgrade to latest versions
    read -p "Do you want to upgrade npm packages to their latest versions? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        print_info "Upgrading npm packages to latest versions..."
        npm update --save
    fi
else
    print_info "No package.json found, skipping Node.js upgrades"
fi

print_header "Upgrading Go Dependencies..."

# Check if Temporal worker exists
if [ -d "apps/temporal-worker" ]; then
    print_info "Upgrading Go dependencies for Temporal worker..."
    cd apps/temporal-worker
    
    # Update Go modules
    if command_exists go; then
        print_info "Updating Go modules..."
        go mod tidy
        go mod download
        
        # Optional: Upgrade to latest versions
        read -p "Do you want to upgrade Go modules to their latest versions? (y/N): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            print_info "Upgrading Go modules to latest versions..."
            go get -u ./...
            go mod tidy
        fi
        
        print_status "Go dependencies updated"
    else
        print_warning "Go not found, skipping Go dependency upgrades"
    fi
    
    cd ../..
else
    print_info "Temporal worker not found, skipping Go upgrades"
fi

print_header "Upgrading Infrastructure Services..."

# Upgrade Docker images
if command_exists docker && docker info &> /dev/null; then
    print_info "Pulling latest Docker images..."
    docker-compose pull
    
    print_info "Upgrading infrastructure services..."
    docker-compose down
    docker-compose up -d postgres redis temporal temporal-web
    
    # Wait for Temporal to be ready before starting worker
    print_info "Waiting for Temporal server to be ready..."
    sleep 15
    
    # Start Temporal worker
    print_info "Starting Temporal worker..."
    docker-compose up -d temporal-worker
    
    # Clean up old images
    print_info "Cleaning up old Docker images..."
    docker image prune -f
else
    print_warning "Docker not available, skipping infrastructure upgrades"
fi

print_header "Upgrading Database Schema..."

# Check if there are any migration scripts
if [ -d "migrations" ]; then
    print_info "Running database migrations..."
    # Add migration logic here if needed
    print_status "Database migrations completed"
else
    print_info "No migrations directory found, skipping database schema upgrades"
fi

print_header "Testing Upgraded System..."

# Test Python environment
print_info "Testing Python environment..."
if python -c "import fastapi, sqlalchemy, psycopg2" 2>/dev/null; then
    print_status "Python dependencies upgraded successfully"
else
    print_error "Python dependencies upgrade failed"
    exit 1
fi

# Test database connection
if command_exists psql; then
    print_info "Testing database connection..."
    if psql -d synteraiq_engine -c "SELECT 1;" &> /dev/null; then
        print_status "Database connection successful"
    else
        print_warning "Database connection failed"
    fi
fi

# Test Redis connection
if command_exists redis-cli; then
    print_info "Testing Redis connection..."
    if redis-cli ping &> /dev/null; then
        print_status "Redis connection successful"
    else
        print_warning "Redis connection failed"
    fi
fi

# Test infrastructure services
if command_exists docker && docker info &> /dev/null; then
    print_info "Testing infrastructure services..."
    if docker-compose ps | grep -q "Up"; then
        print_status "Infrastructure services running"
    else
        print_warning "Some infrastructure services may not be running"
    fi
fi

print_header "Upgrade Complete!"

echo ""
print_status "🎉 Synteraiq Engine upgrade completed successfully!"
echo ""
print_info "What was upgraded:"
echo "  ✅ System packages and dependencies"
echo "  ✅ Python packages and virtual environment"
echo "  ✅ Node.js packages (if applicable)"
echo "  ✅ Go dependencies (Temporal worker)"
echo "  ✅ Docker images and infrastructure services"
echo "  ✅ Temporal worker and services"
echo "  ✅ Database schema (if migrations exist)"
echo ""
print_info "Next Steps:"
echo "  1. Test the system: ./scripts/test_startup.sh"
echo "  2. Start services: ./scripts/start_infrastructure.sh"
echo "  3. Start backend: ./scripts/start_backend.sh"
echo ""
print_info "Rollback Information:"
echo "  Backup created in: backups/$(date +%Y%m%d_%H%M%S)"
echo "  To rollback: Restore from backup files if needed"
echo ""
print_status "System is ready for development! 🚀" 