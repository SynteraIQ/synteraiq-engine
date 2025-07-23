#!/bin/bash

# Synteraiq Engine - Fresh Install Setup Script
# This script installs all required tools and software for development

set -e  # Exit on any error

echo "🚀 Starting Synteraiq Engine Fresh Install Setup..."
echo "=================================================="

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

# Helper to run PostgreSQL admin commands as the right user
run_psql_admin() {
    if [[ "$OS_TYPE" == "linux" ]]; then
        sudo -u postgres "$@"
    else
        # On macOS, connect to the postgres database explicitly
        if [[ "$1" == "psql" ]]; then
            psql -d postgres "${@:2}"
        else
            "$@"
        fi
    fi
}

# Detect OS
OS_TYPE=""
if [[ "$OSTYPE" == "darwin"* ]]; then
    OS_TYPE="macos"
elif [[ "$OSTYPE" == "linux"* ]]; then
    OS_TYPE="linux"
else
    print_error "Unsupported OS: $OSTYPE. This script supports macOS and Linux (Debian/Ubuntu)."
    exit 1
fi

# macOS block
if [[ "$OS_TYPE" == "macos" ]]; then
    # Check if Homebrew is installed
    if ! command -v brew &> /dev/null; then
        print_status "Installing Homebrew..."
        /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
        print_success "Homebrew installed successfully"
    else
        print_success "Homebrew is already installed"
    fi

    # Update Homebrew
    print_status "Updating Homebrew..."
    brew update

    # Install PostgreSQL
    print_status "Installing PostgreSQL..."
    if ! brew list postgresql@14 &> /dev/null; then
        brew install postgresql@14
        print_success "PostgreSQL 14 installed successfully"
    else
        print_success "PostgreSQL 14 is already installed"
    fi

    # Start PostgreSQL service
    print_status "Starting PostgreSQL service..."
    brew services start postgresql@14
    print_success "PostgreSQL service started"

    # Install Node.js and npm (if not already installed)
    print_status "Checking Node.js installation..."
    if ! command -v node &> /dev/null; then
        print_status "Installing Node.js..."
        brew install node
        print_success "Node.js installed successfully"
    else
        print_success "Node.js is already installed ($(node --version))"
    fi

    # Install Python 3.11 (if not already installed)
    print_status "Checking Python installation..."
    if ! command -v python3.11 &> /dev/null; then
        print_status "Installing Python 3.11..."
        brew install python@3.11
        print_success "Python 3.11 installed successfully"
    else
        print_success "Python 3.11 is already installed"
    fi

elif [[ "$OS_TYPE" == "linux" ]]; then
    # Linux (Debian/Ubuntu) block
    print_status "Updating apt package list..."
    # sudo apt update

    # # Install dependencies
    print_status "Installing required packages (curl, build-essential, libssl-dev, zlib1g-dev, etc.)..."
    sudo apt install -y curl build-essential libssl-dev zlib1g-dev libbz2-dev libreadline-dev libsqlite3-dev wget llvm libncurses5-dev libncursesw5-dev xz-utils tk-dev libffi-dev liblzma-dev python3-venv python3-pip git

    # Install PostgreSQL
    print_status "Installing PostgreSQL..."
    if ! command -v psql &> /dev/null; then
        sudo apt install -y postgresql postgresql-contrib
        print_success "PostgreSQL installed successfully"
    else
        print_success "PostgreSQL is already installed"
    fi

    # Start PostgreSQL service
    print_status "Starting PostgreSQL service..."
    sudo systemctl enable postgresql
    sudo systemctl start postgresql
    print_success "PostgreSQL service started"

    # Install Node.js (LTS) and npm
    print_status "Checking Node.js installation..."
    if ! command -v node &> /dev/null; then
        print_status "Installing Node.js (LTS)..."
        curl -fsSL https://deb.nodesource.com/setup_lts.x | sudo -E bash -
        sudo apt install -y nodejs
        print_success "Node.js installed successfully"
    else
        print_success "Node.js is already installed ($(node --version))"
    fi

    # Install Python 3.11 (if not already installed)
    print_status "Checking Python 3.11 installation..."
    if ! command -v python3.11 &> /dev/null; then
        print_status "Installing Python 3.11..."
        sudo add-apt-repository ppa:deadsnakes/ppa -y
        sudo apt update
        sudo apt install -y python3.11 python3.11-venv python3.11-distutils
        print_success "Python 3.11 installed successfully"
    else
        print_success "Python 3.11 is already installed"
    fi

    # Set python3.11 as default python3 if not already
    if ! python3 --version | grep -q "3.11"; then
        print_status "Setting python3.11 as default python3 (requires sudo update-alternatives)..."
        sudo update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 2
    fi
fi

# Create virtual environment
print_status "Setting up Python virtual environment..."
if [ ! -d "venv" ]; then
    python3.11 -m venv venv
    print_success "Virtual environment created"
else
    print_success "Virtual environment already exists"
fi

# Activate virtual environment and install Python dependencies
print_status "Installing Python dependencies..."
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# Install additional dependencies that might be missing
print_status "Installing additional Python dependencies..."
pip install itsdangerous email-validator PyJWT

print_success "Python dependencies installed successfully"


# Set up PostgreSQL database
print_status "Setting up PostgreSQL database..."

# On macOS, ensure we can connect to postgres database
if [[ "$OS_TYPE" == "macos" ]]; then
    # Create postgres database if it doesn't exist (needed for admin commands)
    if ! psql -lqt | cut -d \| -f 1 | grep -qw postgres; then
        print_status "Creating postgres database for admin operations..."
        createdb postgres
        print_success "Postgres database created"
    fi
fi

# Drop existing postgres user if it exists (fresh install)
if psql -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='postgres'" 2>/dev/null | grep -q 1; then
    print_status "Dropping existing postgres user..."
    dropuser postgres
    print_success "Existing postgres user dropped"
fi

# Create fresh postgres user
print_status "Creating fresh postgres user..."
createuser -s postgres
print_success "Fresh postgres user created"

# Drop existing database if it exists (fresh install)
if psql -d postgres -lqt | cut -d \| -f 1 | grep -qw synteraiq_engine; then
    print_status "Dropping existing synteraiq_engine database..."
    dropdb synteraiq_engine
    print_success "Existing database dropped"
fi

# Create fresh database
print_status "Creating fresh synteraiq_engine database..."
createdb synteraiq_engine
print_success "Fresh database synteraiq_engine created"

# Set up environment variables
print_status "Setting up environment variables..."
if [ ! -f ".env" ]; then
    cat > .env << EOF
# Database Configuration
# NOTE: Default password is set for local development. Change in production!
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/synteraiq_engine

# JWT Configuration
JWT_SECRET_KEY=your-secret-key-change-in-production

# Session Configuration
SESSION_SECRET_KEY=your-session-secret-key-change-in-production

# OAuth Configuration (optional)
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
MICROSOFT_CLIENT_ID=
MICROSOFT_CLIENT_SECRET=
MICROSOFT_TENANT_ID=

# Development Configuration
DB_ECHO=False
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20
DB_POOL_TIMEOUT=30
DB_POOL_RECYCLE=1800

# Testing Configuration
TESTING=False
EOF
    print_success "Environment file created"
else
    print_success "Environment file already exists"
fi

# Test database connection
print_status "Testing database connection..."
if source venv/bin/activate && python -c "
import sys
sys.path.append('.')
from apps.api.db.database import test_db_connection
if test_db_connection():
    print('Database connection successful')
else:
    print('Database connection failed')
    sys.exit(1)
"; then
    print_success "Database connection test passed"
else
    print_error "Database connection test failed"
    exit 1
fi

# Create a script to initialize test data
print_status "Creating test data initialization script..."
cat > init-test-data.sh << 'EOF'
#!/bin/bash

# Synteraiq Engine - Test Data Initialization Script
# This script initializes the database with test data

set -e

echo "🧪 Initializing Test Data..."
echo "============================"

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

# Activate virtual environment
source venv/bin/activate

# Initialize database with test data
print_status "Creating database tables..."
./venv/bin/python -c "
import sys
sys.path.append('.')
from apps.api.db.init_db import init_db
init_db()
print('Database tables created successfully')
"

print_status "Inserting test data..."
./venv/bin/python -c "
import sys
sys.path.append('.')
from apps.api.db.database import SessionLocal
from apps.api.models.account import Account, AccountStatus
from apps.api.models.user import User
from apps.api.models.organization import Organization
from apps.api.models.user_group import UserGroup
from apps.api.models.enums import UserRole
import uuid

db = SessionLocal()

try:
    # Create test account
    test_account = Account(
        id=uuid.uuid4(),
        name='Test Account',
        slug='test-account',
        status=AccountStatus.ACTIVE,
        description='Test account for development'
    )
    db.add(test_account)
    db.commit()
    db.refresh(test_account)
    print(f'Created test account: {test_account.name}')

    # Create test organization
    test_org = Organization(
        id=uuid.uuid4(),
        name='Test Organization',
        slug='test-org',
        account_id=test_account.id,
        description='Test organization for development'
    )
    db.add(test_org)
    db.commit()
    db.refresh(test_org)
    print(f'Created test organization: {test_org.name}')

    # Create test user
    test_user = User(
        id=uuid.uuid4(),
        email='test@example.com',
        first_name='Test',
        last_name='User',
        account_id=test_account.id,
        organization_id=test_org.id,
        is_verified=True,
        is_active=True
    )
    db.add(test_user)
    db.commit()
    db.refresh(test_user)
    print(f'Created test user: {test_user.email}')

    # Create user role
    from apps.api.models.user import UserRole
    user_role = UserRole(
        user_id=test_user.id,
        account_id=test_account.id,
        role=UserRole.SUPER_ADMIN
    )
    db.add(user_role)
    db.commit()
    print(f'Created user role: {user_role.role.value}')

    print('Test data inserted successfully')

except Exception as e:
    print(f'Error inserting test data: {e}')
    db.rollback()
    raise
finally:
    db.close()
"

print_success "Test data initialization completed!"
echo ""
echo "Test Account Details:"
echo "  - Email: test@example.com"
echo "  - Account: Test Account"
echo "  - Organization: Test Organization"
echo "  - Role: Super Admin"
echo ""
echo "You can now start the backend server with: ./scripts/start_backend.sh"
EOF

chmod +x init-test-data.sh
print_success "Test data initialization script created"

# Create a development startup script
print_status "Creating development startup script..."
cat > start-dev.sh << 'EOF'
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
EOF

chmod +x start-dev.sh
print_success "Development startup script created"

print_success "🎉 Fresh install setup completed successfully!"
echo ""
echo "Next steps:"
echo "1. Initialize test data: ./scripts/init-test-data.sh"
echo "2. Start development environment: ./scripts/start-dev.sh"
echo "3. Or start backend only: ./scripts/start_backend.sh"
echo ""
echo "Environment URLs:"
echo "  - Backend API: http://localhost:5001"
echo "  - API Documentation: http://localhost:5001/docs"
echo "  - Frontend Admin: http://localhost:3001"
echo ""
echo "Test credentials:"
echo "  - Email: test@example.com"
echo "  - Account: Test Account"
echo "  - Role: Super Admin" 