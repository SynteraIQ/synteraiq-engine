#!/bin/bash

# Test runner script for local development
# Usage: ./scripts/run-tests.sh [unit|integration|api|contract|all] [options]

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Default values
TEST_TYPE=${1:-all}
COVERAGE=${2:-false}
VERBOSE=""

# Parse additional options
for arg in "$@"; do
    case $arg in
        --coverage)
            COVERAGE=true
            ;;
        --verbose|-v)
            VERBOSE="-v"
            ;;
        --help|-h)
            echo "Usage: $0 [test-type] [options]"
            echo ""
            echo "Test types:"
            echo "  unit        Run unit tests"
            echo "  integration Run integration tests"
            echo "  api         Run API tests"
            echo "  contract    Run contract tests"
            echo "  security    Run security tests"
            echo "  all         Run all tests (default)"
            echo ""
            echo "Options:"
            echo "  --coverage  Generate coverage report"
            echo "  --verbose   Verbose output"
            echo "  --help      Show this help message"
            exit 0
            ;;
    esac
done

echo -e "${GREEN}=== SynteraIQ Test Runner ===${NC}"
echo ""

# Check if virtual environment is activated
if [[ -z "$VIRTUAL_ENV" ]]; then
    echo -e "${YELLOW}Warning: Virtual environment not activated${NC}"
    echo "Activating virtual environment..."
    source venv/bin/activate 2>/dev/null || source .venv/bin/activate 2>/dev/null || {
        echo -e "${RED}Error: Could not activate virtual environment${NC}"
        exit 1
    }
fi

# Install test dependencies if needed
if ! python -c "import pytest" 2>/dev/null; then
    echo -e "${YELLOW}Installing test dependencies...${NC}"
    pip install -r tests/requirements-test.txt
fi

# Set test environment variables
export TESTING=true
export DATABASE_URL=${DATABASE_URL:-"postgresql://postgres:postgres@localhost:5432/synteraiq_test"}
export REDIS_URL=${REDIS_URL:-"redis://localhost:6379"}
export LOG_LEVEL=${LOG_LEVEL:-"INFO"}

# Function to run tests
run_tests() {
    local test_path=$1
    local test_name=$2
    
    echo -e "${GREEN}Running ${test_name} tests...${NC}"
    
    if [ "$COVERAGE" = true ]; then
        pytest $test_path $VERBOSE \
            --cov=core_platform \
            --cov=api_gateway \
            --cov=flow \
            --cov-report=term-missing \
            --cov-report=html
    else
        pytest $test_path $VERBOSE
    fi
    
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ ${test_name} tests passed${NC}"
    else
        echo -e "${RED}✗ ${test_name} tests failed${NC}"
        return 1
    fi
}

# Function to check services
check_services() {
    echo -e "${YELLOW}Checking required services...${NC}"
    
    # Check PostgreSQL
    if ! pg_isready -h localhost -p 5432 >/dev/null 2>&1; then
        echo -e "${RED}PostgreSQL is not running${NC}"
        echo "Start it with: brew services start postgresql@15 (macOS) or sudo systemctl start postgresql (Linux)"
        exit 1
    fi
    
    # Check Redis
    if ! redis-cli ping >/dev/null 2>&1; then
        echo -e "${YELLOW}Redis is not running (optional for most tests)${NC}"
    fi
    
    echo -e "${GREEN}Services check complete${NC}"
}

# Function to setup test database
setup_test_db() {
    echo -e "${YELLOW}Setting up test database...${NC}"
    
    # Create test database if it doesn't exist
    psql -U postgres -h localhost -c "CREATE DATABASE synteraiq_test;" 2>/dev/null || true
    
    # Run migrations
    DATABASE_URL=$DATABASE_URL alembic upgrade head
    
    echo -e "${GREEN}Test database ready${NC}"
}

# Function to run security tests
run_security_tests() {
    echo -e "${GREEN}Running security tests...${NC}"
    
    # Install security tools if needed
    pip install bandit safety >/dev/null 2>&1
    
    echo "Running Bandit..."
    bandit -r core_platform api_gateway flow --severity-level medium
    
    echo "Checking dependencies..."
    safety check
    
    echo -e "${GREEN}Security tests complete${NC}"
}

# Main test execution
case $TEST_TYPE in
    unit)
        check_services
        setup_test_db
        run_tests "tests/unit" "Unit"
        ;;
    integration)
        check_services
        setup_test_db
        run_tests "tests/integration" "Integration"
        ;;
    api)
        check_services
        setup_test_db
        
        # Start API server in background
        echo -e "${YELLOW}Starting API server...${NC}"
        uvicorn api_gateway.run_api_gateway:app --host 0.0.0.0 --port 8000 &
        API_PID=$!
        sleep 3
        
        # Run API tests
        run_tests "tests/api" "API"
        TEST_RESULT=$?
        
        # Stop API server
        kill $API_PID 2>/dev/null || true
        
        exit $TEST_RESULT
        ;;
    contract)
        run_tests "tests/contract" "Contract"
        ;;
    security)
        run_security_tests
        ;;
    all)
        check_services
        setup_test_db
        
        # Run all test suites
        FAILED=0
        
        run_tests "tests/unit" "Unit" || FAILED=1
        run_tests "tests/integration" "Integration" || FAILED=1
        
        # Start API server for API tests
        echo -e "${YELLOW}Starting API server for API tests...${NC}"
        uvicorn api_gateway.run_api_gateway:app --host 0.0.0.0 --port 8000 &
        API_PID=$!
        sleep 3
        
        run_tests "tests/api" "API" || FAILED=1
        kill $API_PID 2>/dev/null || true
        
        run_tests "tests/contract" "Contract" || FAILED=1
        
        if [ $FAILED -eq 0 ]; then
            echo -e "\n${GREEN}=== All tests passed! ===${NC}"
        else
            echo -e "\n${RED}=== Some tests failed ===${NC}"
            exit 1
        fi
        ;;
    *)
        echo -e "${RED}Unknown test type: $TEST_TYPE${NC}"
        echo "Use: unit, integration, api, contract, security, or all"
        exit 1
        ;;
esac

# Show coverage report location if generated
if [ "$COVERAGE" = true ]; then
    echo -e "\n${GREEN}Coverage report generated at: htmlcov/index.html${NC}"
    echo "Open with: open htmlcov/index.html (macOS) or xdg-open htmlcov/index.html (Linux)"
fi