#!/bin/bash
#
# Backend Setup and Testing Script
# Ensures backend comes up correctly with test@example.com always working
# For use by frontend developers and new engineers onboarding
#

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
API_URL="http://localhost:8000/api/v1"
HEALTH_URL="http://localhost:8000/health"
MAX_RETRIES=30
RETRY_DELAY=2

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to check if a command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to wait for service
wait_for_service() {
    local url=$1
    local service_name=$2
    local retries=0
    
    log_info "Waiting for $service_name to be ready..."
    
    while [ $retries -lt $MAX_RETRIES ]; do
        if curl -s -f "$url" > /dev/null 2>&1; then
            log_success "$service_name is ready!"
            return 0
        fi
        
        retries=$((retries + 1))
        echo -n "."
        sleep $RETRY_DELAY
    done
    
    echo ""
    log_error "$service_name failed to start after $MAX_RETRIES attempts"
    return 1
}

# Function to test authentication
test_authentication() {
    log_info "Testing authentication with test@example.com..."
    
    # Try test-token endpoint
    response=$(curl -s -X GET "$API_URL/auth/test-token")
    
    if echo "$response" | grep -q "access_token"; then
        log_success "Test token endpoint working!"
        token=$(echo "$response" | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
        echo "$token"
        return 0
    fi
    
    # Fallback to login endpoint
    log_info "Trying login endpoint..."
    response=$(curl -s -X POST "$API_URL/auth/login" \
        -H "Content-Type: application/json" \
        -d '{"email":"test@example.com","password":"Test@123"}')
    
    if echo "$response" | grep -q "access_token"; then
        log_success "Login successful!"
        token=$(echo "$response" | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
        echo "$token"
        return 0
    fi
    
    log_error "Authentication failed!"
    echo "$response"
    return 1
}

# Function to run integration tests
run_integration_tests() {
    local token=$1
    
    log_info "Running integration tests..."
    
    # Test 1: Create proposal with auto-generated number
    log_info "Test 1: Creating proposal with auto-generated number..."
    response=$(curl -s -X POST "$API_URL/capex/proposals" \
        -H "Authorization: Bearer $token" \
        -H "Content-Type: application/json" \
        -d '{
            "name": "Integration Test Proposal",
            "description": "Created by backend setup test",
            "category": "UNBUDGETED",
            "budget_requested": 50000,
            "priority": "medium"
        }')
    
    if echo "$response" | grep -q "proposal_no"; then
        proposal_no=$(echo "$response" | python3 -c "import sys, json; print(json.load(sys.stdin)['proposal_no'])" 2>/dev/null || echo "")
        proposal_id=$(echo "$response" | python3 -c "import sys, json; print(json.load(sys.stdin)['id'])" 2>/dev/null || echo "")
        log_success "Proposal created: $proposal_no"
    else
        log_error "Failed to create proposal"
        echo "$response"
        return 1
    fi
    
    # Test 2: Create proposal with custom number
    log_info "Test 2: Creating proposal with custom number..."
    custom_no="CPX-2024-01-TEST$(date +%s)"
    response=$(curl -s -X POST "$API_URL/capex/proposals" \
        -H "Authorization: Bearer $token" \
        -H "Content-Type: application/json" \
        -d "{
            \"proposal_no\": \"$custom_no\",
            \"name\": \"Custom Number Test\",
            \"category\": \"BUDGETED\",
            \"budget_requested\": 25000
        }")
    
    if echo "$response" | grep -q "$custom_no"; then
        log_success "Custom proposal number working: $custom_no"
    else
        log_error "Custom proposal number failed"
        echo "$response"
    fi
    
    # Test 3: List proposals
    log_info "Test 3: Listing proposals..."
    response=$(curl -s -X GET "$API_URL/capex/proposals" \
        -H "Authorization: Bearer $token")
    
    if echo "$response" | grep -q "proposals"; then
        count=$(echo "$response" | python3 -c "import sys, json; print(len(json.load(sys.stdin)['proposals']))" 2>/dev/null || echo "0")
        log_success "Found $count proposals"
    else
        log_error "Failed to list proposals"
    fi
    
    # Test 4: Test unified endpoint (without files for now)
    log_info "Test 4: Testing unified endpoint..."
    response=$(curl -s -X POST "$API_URL/capex/proposals/with-attachments" \
        -H "Authorization: Bearer $token" \
        -F "name=Unified Endpoint Test" \
        -F "budget_requested=30000" \
        -F "category=UNBUDGETED" \
        -F "priority=high")
    
    if echo "$response" | grep -q "proposal_no"; then
        log_success "Unified endpoint working!"
    else
        log_warning "Unified endpoint may have issues"
    fi
    
    return 0
}

# Main execution
main() {
    echo "=========================================="
    echo "   Backend Setup and Testing Script"
    echo "=========================================="
    echo ""
    
    # Check prerequisites
    log_info "Checking prerequisites..."
    
    if ! command_exists docker; then
        log_error "Docker is not installed"
        exit 1
    fi
    
    if ! command_exists docker-compose; then
        log_error "Docker Compose is not installed"
        exit 1
    fi
    
    if ! command_exists task; then
        log_warning "Task is not installed. Install with: brew install go-task/tap/go-task"
    fi
    
    if ! command_exists curl; then
        log_error "curl is not installed"
        exit 1
    fi
    
    # Parse arguments
    FRESH_START=false
    SKIP_TESTS=false
    
    while [[ $# -gt 0 ]]; do
        case $1 in
            --fresh)
                FRESH_START=true
                shift
                ;;
            --skip-tests)
                SKIP_TESTS=true
                shift
                ;;
            --help)
                echo "Usage: $0 [OPTIONS]"
                echo ""
                echo "Options:"
                echo "  --fresh       Clean start (docker-compose down -v)"
                echo "  --skip-tests  Skip integration tests"
                echo "  --help        Show this help message"
                exit 0
                ;;
            *)
                log_error "Unknown option: $1"
                exit 1
                ;;
        esac
    done
    
    # Fresh start if requested
    if [ "$FRESH_START" = true ]; then
        log_info "Performing fresh start..."
        echo ""
        
        log_warning "This will delete all data!"
        read -p "Are you sure? (y/N): " confirm
        
        if [ "$confirm" = "y" ] || [ "$confirm" = "Y" ]; then
            log_info "Stopping all containers..."
            docker-compose down -v || true
            
            log_info "Removing any orphaned containers..."
            docker-compose rm -f || true
            
            log_info "Cleaning up volumes..."
            docker volume prune -f || true
            
            log_success "Clean start completed!"
        else
            log_info "Skipping fresh start"
        fi
    fi
    
    # Start services
    log_info "Starting services..."
    echo ""
    
    if command_exists task; then
        log_info "Using task to start services..."
        task services:up
        
        # Wait for PostgreSQL
        sleep 5
        
        log_info "Initializing database..."
        task db:init || true
        
        log_info "Creating test user..."
        task db:test-user || true
        
        log_info "Starting API server..."
        ./venv/bin/python run_api_gateway.py &
        API_PID=$!
        
    else
        log_info "Using docker-compose directly..."
        docker-compose up -d postgres
        
        # Wait for PostgreSQL
        log_info "Waiting for PostgreSQL..."
        sleep 10
        
        # Initialize database manually
        log_info "Creating database..."
        docker-compose exec -T postgres createdb -U postgres synteraiq_engine || true
        
        # Run initialization script
        if [ -f "./venv/bin/python" ]; then
            log_info "Running database initialization..."
            ./venv/bin/python scripts/db/init_gateway_db.py || true
        else
            log_warning "Python virtual environment not found. Please run: python3 -m venv venv && ./venv/bin/pip install -r requirements.txt"
        fi
        
        # Start API server
        if [ -f "./venv/bin/python" ]; then
            log_info "Starting API server..."
            ./venv/bin/python run_api_gateway.py &
            API_PID=$!
        fi
    fi
    
    # Wait for API to be ready
    wait_for_service "$HEALTH_URL" "API Server"
    
    # Test authentication
    log_info "Verifying test@example.com account..."
    echo ""
    
    TOKEN=$(test_authentication)
    if [ $? -ne 0 ]; then
        log_error "Authentication verification failed!"
        log_info "Attempting to create test user..."
        
        # Try to create test user
        if [ -f "./venv/bin/python" ]; then
            ./venv/bin/python scripts/db/init_gateway_db.py
            sleep 2
            TOKEN=$(test_authentication)
            
            if [ $? -ne 0 ]; then
                log_error "Failed to set up test user!"
                exit 1
            fi
        fi
    fi
    
    # Run integration tests
    if [ "$SKIP_TESTS" = false ]; then
        echo ""
        run_integration_tests "$TOKEN"
    fi
    
    # Summary
    echo ""
    echo "=========================================="
    echo "           Setup Complete!"
    echo "=========================================="
    echo ""
    log_success "Backend is running and test@example.com is working!"
    echo ""
    echo "📚 API Documentation: http://localhost:8000/docs"
    echo "🔐 Test Account: test@example.com / Test@123"
    echo ""
    echo "📮 To test with Postman:"
    echo "   1. Import: postman_collections/capex_proposal_complete.json"
    echo "   2. Import: postman_collections/capex_environment.json"
    echo "   3. Run 'Get Test Token' first"
    echo ""
    echo "🛑 To stop services:"
    echo "   task services:down"
    echo "   # or"
    echo "   docker-compose down"
    echo ""
    echo "=========================================="
}

# Run main function
main "$@"