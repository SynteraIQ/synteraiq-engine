#!/bin/bash

echo "🚀 Synteraiq Engine - Complete Installation Script"
echo "=================================================="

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

# Function to install package based on OS
install_package() {
    local package=$1
    local description=$2
    
    print_info "Installing $description..."
    
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        if command_exists brew; then
            brew install "$package"
        else
            print_error "Homebrew not found. Please install Homebrew first: https://brew.sh/"
            return 1
        fi
    elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
        # Linux
        if command_exists apt-get; then
            sudo apt-get update && sudo apt-get install -y "$package"
        elif command_exists yum; then
            sudo yum install -y "$package"
        elif command_exists dnf; then
            sudo dnf install -y "$package"
        else
            print_error "No supported package manager found"
            return 1
        fi
    else
        print_error "Unsupported operating system: $OSTYPE"
        return 1
    fi
}

print_header "Checking System Requirements..."

# Check OS
if [[ "$OSTYPE" == "darwin"* ]]; then
    print_status "Detected macOS"
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    print_status "Detected Linux"
else
    print_error "Unsupported operating system: $OSTYPE"
    exit 1
fi

# Check if we're in the right directory
if [ ! -f "requirements.txt" ]; then
    print_error "requirements.txt not found. Please run this script from the synteraiq-engine directory."
    exit 1
fi

print_header "Installing System Dependencies..."

# Install Python 3
if ! command_exists python3; then
    print_info "Installing Python 3..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install python@3.11
    else
        # For Linux, we'll use the system Python if available
        if ! command_exists python3; then
            install_package python3 "Python 3"
        fi
    fi
else
    print_status "Python 3 already installed"
fi

# Install Node.js
if ! command_exists node; then
    print_info "Installing Node.js..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install node
    else
        # Install Node.js on Linux
        curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
        sudo apt-get install -y nodejs
    fi
else
    print_status "Node.js already installed: $(node --version)"
fi

# Install PostgreSQL
if ! command_exists psql; then
    print_info "Installing PostgreSQL..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install postgresql@15
        brew services start postgresql@15
    else
        install_package postgresql postgresql-contrib "PostgreSQL"
        sudo systemctl start postgresql
        sudo systemctl enable postgresql
    fi
else
    print_status "PostgreSQL already installed"
fi

# Install Redis
if ! command_exists redis-server; then
    print_info "Installing Redis..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install redis
        brew services start redis
    else
        install_package redis-server "Redis"
        sudo systemctl start redis-server
        sudo systemctl enable redis-server
    fi
else
    print_status "Redis already installed"
fi

# Install Docker
if ! command_exists docker; then
    print_info "Installing Docker..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        print_warning "Please install Docker Desktop manually from https://www.docker.com/products/docker-desktop"
        print_info "After installation, start Docker Desktop and run this script again"
        exit 1
    else
        # Install Docker on Linux
        curl -fsSL https://get.docker.com -o get-docker.sh
        sudo sh get-docker.sh
        sudo usermod -aG docker $USER
        sudo systemctl start docker
        sudo systemctl enable docker
    fi
else
    print_status "Docker already installed: $(docker --version)"
fi

# Install Docker Compose
if ! command_exists docker-compose; then
    print_info "Installing Docker Compose..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # Docker Compose usually comes with Docker Desktop
        print_warning "Docker Compose should be installed with Docker Desktop"
    else
        sudo curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
        sudo chmod +x /usr/local/bin/docker-compose
    fi
else
    print_status "Docker Compose already installed: $(docker-compose --version)"
fi

# Install Go (required for Temporal worker)
if ! command_exists go; then
    print_info "Installing Go..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install go
    else
        # Install Go on Linux
        GO_VERSION="1.21.0"
        wget https://golang.org/dl/go${GO_VERSION}.linux-amd64.tar.gz
        sudo tar -C /usr/local -xzf go${GO_VERSION}.linux-amd64.tar.gz
        echo 'export PATH=$PATH:/usr/local/go/bin' >> ~/.bashrc
        source ~/.bashrc
        rm go${GO_VERSION}.linux-amd64.tar.gz
    fi
else
    print_status "Go already installed: $(go version)"
fi

print_header "Setting up Python Environment..."

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    print_info "Creating Python virtual environment..."
    python3 -m venv venv
    print_status "Virtual environment created"
else
    print_status "Virtual environment already exists"
fi

# Activate virtual environment
print_info "Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
print_info "Upgrading pip..."
pip install --upgrade pip

# Install Python dependencies
print_info "Installing Python dependencies..."
pip install -r requirements.txt

print_header "Setting up Database..."

# Create database if it doesn't exist
if command_exists psql; then
    print_info "Setting up PostgreSQL database..."
    
    # Try to create database (ignore if it already exists)
    createdb synteraiq_engine 2>/dev/null || print_info "Database already exists"
    
    # Run initialization script if it exists
    if [ -f "scripts/db/init-db.sql" ]; then
        print_info "Running database initialization script..."
        psql -d synteraiq_engine -f scripts/db/init-db.sql
    fi
else
    print_warning "PostgreSQL not available, skipping database setup"
fi

print_header "Setting up Infrastructure Services..."

# Start infrastructure services using Docker
if command_exists docker && docker info &> /dev/null; then
    print_info "Starting infrastructure services..."
    docker-compose up -d postgres redis temporal temporal-web
    print_status "Infrastructure services started"
    
    # Wait for Temporal to be ready before starting worker
    print_info "Waiting for Temporal server to be ready..."
    sleep 15
    
    # Start Temporal worker
    print_info "Starting Temporal worker..."
    docker-compose up -d temporal-worker
    print_status "Temporal worker started"
else
    print_warning "Docker not available, skipping infrastructure services"
fi

print_header "Testing Installation..."

# Test Python environment
print_info "Testing Python environment..."
if python -c "import fastapi, sqlalchemy, psycopg2" 2>/dev/null; then
    print_status "Python dependencies installed correctly"
else
    print_error "Python dependencies not installed correctly"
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

# Test Temporal connection
if command_exists docker && docker info &> /dev/null; then
    print_info "Testing Temporal connection..."
    if docker-compose ps temporal | grep -q "Up"; then
        print_status "Temporal server running"
        
        # Test Temporal worker
        if docker-compose ps temporal-worker | grep -q "Up"; then
            print_status "Temporal worker running"
        else
            print_warning "Temporal worker not running"
        fi
    else
        print_warning "Temporal server not running"
    fi
fi

print_header "Installation Complete!"

echo ""
print_status "🎉 Synteraiq Engine installation completed successfully!"
echo ""
print_info "Next Steps:"
echo "  1. Initialize test data: ./scripts/init-test-data.sh"
echo "  2. Start backend server: ./scripts/start_backend.sh"
echo "  3. Start infrastructure: ./scripts/start_infrastructure.sh"
echo "  4. Check status: ./scripts/status_infrastructure.sh"
echo ""
print_info "Useful Commands:"
echo "  ./scripts/start_dev.sh           # Start development environment"
echo "  ./scripts/test_startup.sh        # Test startup configuration"
echo "  ./scripts/start_infrastructure.sh # Start all infrastructure services"
echo ""
print_info "Documentation:"
echo "  ./scripts/README.md              # Quick start guide"
echo "  ./scripts/STARTUP_SCRIPTS_README.md # Detailed documentation"
echo "  ./scripts/INFRASTRUCTURE_SCRIPTS_README.md # Infrastructure guide"
echo ""
print_status "Happy coding! 🚀" 