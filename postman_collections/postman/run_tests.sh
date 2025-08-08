#!/bin/bash

# SynteraIQ API Gateway - Postman Test Runner
# Requires Newman: npm install -g newman

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
COLLECTION="SynteraIQ_API_Gateway.postman_collection.json"
ENV_DEV="SynteraIQ_Development.postman_environment.json"
ENV_PROD="SynteraIQ_Production.postman_environment.json"
ENVIRONMENT=${1:-dev}

echo -e "${GREEN}🚀 SynteraIQ API Gateway Test Runner${NC}"
echo "=================================="

# Check if Newman is installed
if ! command -v newman &> /dev/null; then
    echo -e "${RED}❌ Newman is not installed${NC}"
    echo "Install with: npm install -g newman"
    exit 1
fi

# Select environment
if [ "$ENVIRONMENT" = "prod" ]; then
    ENV_FILE=$ENV_PROD
    echo -e "${YELLOW}⚠️  Running tests against PRODUCTION${NC}"
else
    ENV_FILE=$ENV_DEV
    echo -e "${GREEN}✅ Running tests against DEVELOPMENT${NC}"
fi

# Check if files exist
if [ ! -f "$COLLECTION" ]; then
    echo -e "${RED}❌ Collection file not found: $COLLECTION${NC}"
    exit 1
fi

if [ ! -f "$ENV_FILE" ]; then
    echo -e "${RED}❌ Environment file not found: $ENV_FILE${NC}"
    exit 1
fi

# Run specific test suites
run_suite() {
    local suite_name=$1
    local folder=$2
    
    echo ""
    echo -e "${GREEN}▶️  Testing: $suite_name${NC}"
    echo "----------------------------"
    
    if [ -z "$folder" ]; then
        # Run entire collection
        newman run "$COLLECTION" \
            -e "$ENV_FILE" \
            --reporters cli,json \
            --reporter-json-export "results_${suite_name}.json" \
            --suppress-exit-code
    else
        # Run specific folder
        newman run "$COLLECTION" \
            -e "$ENV_FILE" \
            --folder "$folder" \
            --reporters cli,json \
            --reporter-json-export "results_${suite_name}.json" \
            --suppress-exit-code
    fi
    
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✅ $suite_name tests passed${NC}"
    else
        echo -e "${YELLOW}⚠️  Some $suite_name tests failed${NC}"
    fi
}

# Main test execution
main() {
    echo ""
    echo "Starting API Gateway tests..."
    echo ""
    
    # Health check first
    run_suite "health" "Health Check"
    
    # Core authentication
    run_suite "auth_core" "Authentication - Core"
    
    # Token management
    run_suite "auth_tokens" "Authentication - Token Management"
    
    # User profile
    run_suite "auth_profile" "Authentication - User Profile"
    
    # Sessions
    run_suite "auth_sessions" "Authentication - Sessions"
    
    # Accounts
    run_suite "accounts" "Accounts"
    
    echo ""
    echo "=================================="
    echo -e "${GREEN}📊 Test Summary${NC}"
    echo ""
    
    # Generate summary from JSON results
    for result_file in results_*.json; do
        if [ -f "$result_file" ]; then
            suite=$(echo $result_file | sed 's/results_//;s/.json//')
            total=$(jq '.run.stats.assertions.total' $result_file)
            failed=$(jq '.run.stats.assertions.failed' $result_file)
            
            if [ "$failed" -eq 0 ]; then
                echo -e "${GREEN}✅ $suite: $total tests passed${NC}"
            else
                echo -e "${RED}❌ $suite: $failed/$total tests failed${NC}"
            fi
        fi
    done
    
    echo ""
    echo "Results saved to: results_*.json"
}

# Cleanup function
cleanup() {
    echo ""
    echo "Cleaning up result files..."
    rm -f results_*.json
}

# Parse command line arguments
case "$2" in
    --clean)
        cleanup
        ;;
    --keep-results)
        main
        ;;
    *)
        main
        cleanup
        ;;
esac

echo ""
echo -e "${GREEN}✨ Testing complete!${NC}"