#!/bin/bash
#
# Integration Test Runner using Newman (Postman CLI)
# Runs tests against fresh or existing backend state
#

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
BASE_URL="${BASE_URL:-http://localhost:8000/api/v1}"
COLLECTION_PATH="postman_collections/capex_proposal_complete.json"
ENVIRONMENT_PATH="postman_collections/capex_environment.json"
NEWMAN_REPORTS_DIR="newman_reports"

# Functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if Newman is installed
check_newman() {
    if ! command -v newman &> /dev/null; then
        log_error "Newman is not installed!"
        echo ""
        echo "Install Newman with:"
        echo "  npm install -g newman"
        echo "  # or"
        echo "  brew install newman"
        echo ""
        exit 1
    fi
}

# Check if API is running
check_api() {
    log_info "Checking if API is running..."
    
    if curl -s -f "$BASE_URL/../health" > /dev/null 2>&1; then
        log_success "API is running!"
        return 0
    else
        log_error "API is not responding at $BASE_URL"
        echo ""
        echo "Start the backend with:"
        echo "  task dev"
        echo "  # or"
        echo "  ./scripts/test_backend_setup.sh"
        echo ""
        exit 1
    fi
}

# Create test files for attachment testing
create_test_files() {
    log_info "Creating test files for attachment testing..."
    
    if [ -f "create_test_files.py" ]; then
        python3 create_test_files.py
    else
        # Create test files manually
        mkdir -p test_files
        echo "Sample SOW content" > test_files/sow.pdf
        echo "Sample estimate" > test_files/estimate.xlsx
        echo "Technical specs" > test_files/technical_specs.pdf
        echo "Vendor quote" > test_files/vendor_quote.pdf
        echo "Supporting doc 1" > test_files/supporting_doc1.pdf
        echo "Supporting doc 2" > test_files/supporting_doc2.pdf
    fi
    
    log_success "Test files ready!"
}

# Run Newman tests
run_newman_tests() {
    local test_type=$1
    
    log_info "Running Newman tests ($test_type)..."
    
    # Create reports directory
    mkdir -p "$NEWMAN_REPORTS_DIR"
    
    # Prepare Newman command
    newman_cmd="newman run $COLLECTION_PATH"
    newman_cmd="$newman_cmd -e $ENVIRONMENT_PATH"
    newman_cmd="$newman_cmd --reporters cli,json,html"
    newman_cmd="$newman_cmd --reporter-json-export $NEWMAN_REPORTS_DIR/report_$(date +%Y%m%d_%H%M%S).json"
    newman_cmd="$newman_cmd --reporter-html-export $NEWMAN_REPORTS_DIR/report_$(date +%Y%m%d_%H%M%S).html"
    
    # Add environment variables
    newman_cmd="$newman_cmd --env-var base_url=$BASE_URL"
    
    if [ "$test_type" = "smoke" ]; then
        # Run only critical tests
        newman_cmd="$newman_cmd --folder '1. Authentication' --folder '2. Test Proposal Number'"
    fi
    
    # Execute Newman
    if eval $newman_cmd; then
        log_success "All tests passed!"
        return 0
    else
        log_error "Some tests failed! Check reports in $NEWMAN_REPORTS_DIR"
        return 1
    fi
}

# Main execution
main() {
    echo "=========================================="
    echo "     Integration Test Runner"
    echo "=========================================="
    echo ""
    
    # Parse arguments
    TEST_TYPE="full"
    SETUP_BACKEND=false
    FRESH_START=false
    
    while [[ $# -gt 0 ]]; do
        case $1 in
            --smoke)
                TEST_TYPE="smoke"
                shift
                ;;
            --setup)
                SETUP_BACKEND=true
                shift
                ;;
            --fresh)
                FRESH_START=true
                SETUP_BACKEND=true
                shift
                ;;
            --help)
                echo "Usage: $0 [OPTIONS]"
                echo ""
                echo "Options:"
                echo "  --smoke   Run only smoke tests"
                echo "  --setup   Setup backend before testing"
                echo "  --fresh   Fresh backend setup (removes all data)"
                echo "  --help    Show this help message"
                echo ""
                echo "Environment Variables:"
                echo "  BASE_URL  API base URL (default: http://localhost:8000/api/v1)"
                echo ""
                exit 0
                ;;
            *)
                log_error "Unknown option: $1"
                exit 1
                ;;
        esac
    done
    
    # Setup backend if requested
    if [ "$SETUP_BACKEND" = true ]; then
        log_info "Setting up backend..."
        
        if [ "$FRESH_START" = true ]; then
            ./scripts/test_backend_setup.sh --fresh --skip-tests
        else
            ./scripts/test_backend_setup.sh --skip-tests
        fi
        
        if [ $? -ne 0 ]; then
            log_error "Backend setup failed!"
            exit 1
        fi
    fi
    
    # Check prerequisites
    check_newman
    check_api
    create_test_files
    
    # Run tests
    echo ""
    run_newman_tests "$TEST_TYPE"
    test_result=$?
    
    # Generate summary
    echo ""
    echo "=========================================="
    echo "           Test Summary"
    echo "=========================================="
    echo ""
    
    if [ $test_result -eq 0 ]; then
        log_success "All integration tests passed!"
        echo ""
        echo "📊 Reports available in: $NEWMAN_REPORTS_DIR/"
        echo "🌐 View HTML report: open $NEWMAN_REPORTS_DIR/report_*.html"
    else
        log_error "Integration tests failed!"
        echo ""
        echo "📊 Check detailed reports in: $NEWMAN_REPORTS_DIR/"
        echo "🔍 Debug with: newman run $COLLECTION_PATH -e $ENVIRONMENT_PATH --verbose"
    fi
    
    echo ""
    echo "=========================================="
    
    exit $test_result
}

# Run main
main "$@"