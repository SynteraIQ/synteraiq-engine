#!/bin/bash

# 🚀 Synteraiq Engine - Fresh Installation Script
# ===============================================
# This script provides a complete fresh installation for the backend
# Includes cleanup, dependency installation, and configuration setup

set -e  # Exit on any error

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

print_header() {
    echo -e "${PURPLE}================================${NC}"
    echo -e "${PURPLE}$1${NC}"
    echo -e "${PURPLE}================================${NC}"
}

# Check if running on macOS
if [[ "$OSTYPE" != "darwin"* ]]; then
    print_error "This script is designed for macOS. Please use the appropriate script for your OS."
    exit 1
fi

print_header "Synteraiq Engine - Fresh Installation"
echo "This script will perform a complete fresh installation including:"
echo "• System cleanup and dependency removal"
echo "• Fresh dependency installation"
echo "• Database setup and initialization"
echo "• Development environment configuration"
echo ""

# Confirmation
read -p "Do you want to proceed with fresh installation? (y/N): " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    print_warning "Installation cancelled."
    exit 0
fi

print_header "Step 1: System Cleanup"

# Stop any running services
print_status "Stopping running services..."
pkill -f "python.*run_server" || true
pkill -f "temporal" || true
pkill -f "uvicorn" || true

# Remove existing virtual environments
print_status "Removing existing virtual environments..."
rm -rf venv/ || true
rm -rf .venv/ || true
rm -rf env/ || true

# Clean Python cache
print_status "Cleaning Python cache..."
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find . -type f -name "*.pyc" -delete 2>/dev/null || true
find . -type f -name "*.pyo" -delete 2>/dev/null || true

# Clean build artifacts
print_status "Cleaning build artifacts..."
rm -rf *.egg-info/ || true
rm -rf .pytest_cache/ || true
rm -rf .coverage || true
rm -rf htmlcov/ || true

# Clean logs
print_status "Cleaning logs..."
rm -rf logs/ || true
rm -f *.log || true

# Clean Docker containers and images (if using Docker)
print_status "Cleaning Docker resources..."
docker system prune -f || true
docker volume prune -f || true

print_success "System cleanup completed!"

print_header "Step 2: System Dependencies Check"

# Check and install Homebrew
if ! command -v brew &> /dev/null; then
    print_status "Installing Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
else
    print_status "Updating Homebrew..."
    brew update
fi

# Install/Update system dependencies
print_status "Installing/Updating system dependencies..."
brew install python@3.11 postgresql@15 go || true
brew upgrade python@3.11 postgresql@15 go || true

# Install Temporal CLI
if ! command -v temporal &> /dev/null; then
    print_status "Installing Temporal CLI..."
    brew install temporal
fi

print_success "System dependencies ready!"

print_header "Step 3: Python Environment Setup"

# Create fresh virtual environment
print_status "Creating fresh Python virtual environment..."
python3.11 -m venv venv
source venv/bin/activate

# Upgrade pip
print_status "Upgrading pip..."
pip install --upgrade pip

# Install Python dependencies
print_status "Installing Python dependencies..."
pip install -r requirements.txt

print_success "Python environment setup completed!"

print_header "Step 4: Database Setup"

# Start PostgreSQL
print_status "Starting PostgreSQL..."
brew services start postgresql@15

# Wait for PostgreSQL to be ready
print_status "Waiting for PostgreSQL to be ready..."
sleep 5

# Create database
print_status "Creating database..."
createdb synteraiq_engine 2>/dev/null || print_warning "Database might already exist"

# Initialize database
print_status "Initializing database schema..."
python init-db.sql

print_success "Database setup completed!"

print_header "Step 5: Development Environment Configuration"

# Create environment files
print_status "Creating environment configuration files..."

# Backend environment
cat > .env << EOF
# Database Configuration
DATABASE_URL=postgresql://localhost/synteraiq_engine
DB_HOST=localhost
DB_PORT=5432
DB_NAME=synteraiq_engine
DB_USER=$(whoami)
DB_PASSWORD=

# API Configuration
API_HOST=0.0.0.0
API_PORT=5001
DEBUG=true

# JWT Configuration
JWT_SECRET_KEY=your-super-secret-jwt-key-change-in-production
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30

# Temporal Configuration
TEMPORAL_HOST=localhost
TEMPORAL_PORT=7233
TEMPORAL_NAMESPACE=default

# File Upload Configuration
UPLOAD_DIR=./uploads
MAX_FILE_SIZE=10485760  # 10MB
EOF

print_success "Environment configuration completed!"

print_header "Step 6: Development Scripts Setup"

# Create development scripts
print_status "Creating development scripts..."

# Backend start script
cat > start-dev.sh << 'EOF'
#!/bin/bash
cd "$(dirname "$0")"
source venv/bin/activate
echo "🚀 Starting Synteraiq Engine Backend..."
python run_server.py
EOF
chmod +x start-dev.sh

# Temporal start script
cat > start-temporal.sh << 'EOF'
#!/bin/bash
echo "🚀 Starting Temporal Server..."
temporal server start-dev --db-filename /tmp/temporal.db
EOF
chmod +x start-temporal.sh

# Temporal worker start script
cat > start-worker.sh << 'EOF'
#!/bin/bash
cd apps/temporal-worker
echo "🚀 Starting Temporal Worker..."
go run main.go
EOF
chmod +x start-worker.sh

# Full backend environment start script
cat > start-all.sh << 'EOF'
#!/bin/bash
echo "🚀 Starting Complete Synteraiq Engine Environment..."

# Start Temporal server in background
echo "Starting Temporal server..."
./start-temporal.sh &
TEMPORAL_PID=$!

# Wait for Temporal to be ready
sleep 5

# Start Temporal worker in background
echo "Starting Temporal worker..."
./start-worker.sh &
WORKER_PID=$!

# Wait for worker to be ready
sleep 3

# Start backend
echo "Starting backend..."
./start-dev.sh &
BACKEND_PID=$!

echo "✅ All backend services started!"
echo "🔗 Backend API: http://localhost:5001"
echo "⚡ Temporal UI: http://localhost:8233"
echo ""
echo "Press Ctrl+C to stop all services"

# Wait for interrupt
trap "echo 'Stopping all services...'; kill $TEMPORAL_PID $WORKER_PID $BACKEND_PID 2>/dev/null; exit" INT
wait
EOF
chmod +x start-all.sh

print_success "Development scripts created!"

print_header "Step 7: Verification"

# Test installations
print_status "Verifying installations..."

# Test Python
python3.11 --version
pip --version

# Test PostgreSQL
psql --version

# Test Temporal
temporal --version

# Test Go
go version

print_success "All verifications passed!"

print_header "Installation Complete! 🎉"

echo -e "${GREEN}✅ Fresh installation completed successfully!${NC}"
echo ""
echo -e "${CYAN}📋 Next Steps:${NC}"
echo "1. Start the complete backend environment:"
echo "   ./start-all.sh"
echo ""
echo "2. Or start services individually:"
echo "   ./start-temporal.sh     # Temporal server"
echo "   ./start-worker.sh       # Temporal worker"
echo "   ./start-dev.sh          # Backend API"
echo ""
echo -e "${CYAN}🌐 Access URLs:${NC}"
echo "• Backend API: http://localhost:5001"
echo "• API Documentation: http://localhost:5001/docs"
echo "• Temporal UI: http://localhost:8233"
echo ""
echo -e "${CYAN}📁 Project Structure:${NC}"
echo "• API: ./apps/api/"
echo "• Temporal Worker: ./apps/temporal-worker/"
echo "• Database: PostgreSQL (synteraiq_engine)"
echo ""
echo -e "${YELLOW}⚠️  Important Notes:${NC}"
echo "• Update .env file with your specific configuration"
echo "• Change default secrets in production"
echo "• Database is pre-configured for development"
echo ""
echo -e "${GREEN}🚀 Happy coding!${NC}" 