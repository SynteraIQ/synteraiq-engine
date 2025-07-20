#!/bin/bash

echo "🧹 Synteraiq Engine - Clean Installation Script"
echo "==============================================="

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

print_header "⚠️  WARNING: This will remove existing installations!"

echo ""
print_warning "This script will perform a clean installation by:"
echo "  🗑️  Removing existing virtual environment"
echo "  🗑️  Removing existing node_modules"
echo "  🗑️  Stopping and removing Docker containers"
echo "  🗑️  Removing Docker volumes (database data)"
echo "  🗑️  Removing Temporal worker and Go cache"
echo "  🗑️  Cleaning up temporary files"
echo ""

read -p "Are you sure you want to continue? This will DELETE ALL DATA! (type 'YES' to confirm): " -r
if [[ ! $REPLY =~ ^YES$ ]]; then
    print_error "Clean installation cancelled."
    exit 1
fi

print_header "Stopping Running Services..."

# Stop any running services
print_info "Stopping infrastructure services..."
if command_exists docker && docker info &> /dev/null; then
    docker-compose down -v 2>/dev/null || true
    print_status "Docker services stopped and volumes removed"
fi

# Kill any running Python processes
print_info "Stopping Python processes..."
pkill -f "uvicorn" 2>/dev/null || true
pkill -f "python.*main" 2>/dev/null || true
print_status "Python processes stopped"

print_header "Cleaning Existing Installations..."

# Remove virtual environment
if [ -d "venv" ]; then
    print_info "Removing virtual environment..."
    rm -rf venv
    print_status "Virtual environment removed"
fi

# Remove node_modules
if [ -d "node_modules" ]; then
    print_info "Removing node_modules..."
    rm -rf node_modules
    print_status "node_modules removed"
fi

# Remove Python cache files
print_info "Cleaning Python cache files..."
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find . -type f -name "*.pyc" -delete 2>/dev/null || true
find . -type f -name "*.pyo" -delete 2>/dev/null || true
print_status "Python cache files cleaned"

# Remove temporary files
print_info "Cleaning temporary files..."
rm -rf .pytest_cache 2>/dev/null || true
rm -rf .coverage 2>/dev/null || true
rm -rf htmlcov 2>/dev/null || true
print_status "Temporary files cleaned"

# Remove Go cache and build files
print_info "Cleaning Go cache and build files..."
rm -rf apps/temporal-worker/tmp 2>/dev/null || true
rm -rf apps/temporal-worker/build 2>/dev/null || true
go clean -cache 2>/dev/null || true
go clean -modcache 2>/dev/null || true
print_status "Go cache and build files cleaned"

# Remove Docker volumes and images
if command_exists docker && docker info &> /dev/null; then
    print_info "Cleaning Docker resources..."
    
    # Remove containers
    docker-compose down -v --remove-orphans 2>/dev/null || true
    
    # Remove volumes
    docker volume prune -f 2>/dev/null || true
    
    # Remove unused images
    docker image prune -f 2>/dev/null || true
    
    # Remove unused networks
    docker network prune -f 2>/dev/null || true
    
    # Remove Temporal worker image specifically
    docker rmi synteraiq_temporal_worker 2>/dev/null || true
    
    print_status "Docker resources cleaned"
fi

# Remove database files
print_info "Cleaning database files..."
rm -f *.db 2>/dev/null || true
rm -f *.sqlite 2>/dev/null || true
print_status "Database files cleaned"

print_header "System Cleanup Complete!"

echo ""
print_status "🧹 Clean installation preparation completed!"
echo ""
print_info "What was cleaned:"
echo "  ✅ Virtual environment (venv)"
echo "  ✅ Node.js dependencies (node_modules)"
echo "  ✅ Python cache files"
echo "  ✅ Go cache and build files"
echo "  ✅ Docker containers and volumes"
echo "  ✅ Temporal worker images"
echo "  ✅ Database files"
echo ""
print_info "Next Steps:"
echo "  1. Run fresh installation: ./scripts/install.sh"
echo "  2. Or run setup script: ./scripts/setup-fresh-install.sh"
echo ""
print_warning "All data has been removed. You will need to reinstall everything."
echo ""
read -p "Do you want to proceed with a fresh installation now? (y/N): " -r
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_info "Starting fresh installation..."
    ./scripts/install.sh
else
    print_info "Clean installation preparation completed."
    print_info "Run './scripts/install.sh' when you're ready to install."
fi 