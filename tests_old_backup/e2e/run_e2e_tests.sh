#!/bin/bash

# End-to-End Test Runner for CapEx System
# Tests all major flows implemented so far

set -e  # Exit on error

echo "================================================"
echo "     CapEx System End-to-End Test Suite"
echo "================================================"
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if test database exists
echo "📦 Checking test database..."
if ! psql -U postgres -lqt | cut -d \| -f 1 | grep -qw synteraiq_test; then
    echo -e "${YELLOW}Creating test database...${NC}"
    createdb -U postgres synteraiq_test
fi

# Run migrations on test database
echo "🔄 Running migrations on test database..."
DATABASE_URL="postgresql://postgres:postgres@localhost/synteraiq_test" \
    ./venv/bin/alembic upgrade head

echo ""
echo "🧪 Running End-to-End Tests..."
echo "================================"

# Test categories
declare -a test_categories=(
    "AOP Upload & Department Creation:test_aop_department_flow.py"
    "Proposal & Attachments:test_proposal_attachment_flow.py"
    "Autofill with Context:test_autofill_context_flow.py"
    "Enhanced Chat & Agents:test_enhanced_chat_flow.py"
)

# Track results
total_tests=0
passed_tests=0
failed_tests=0

# Run each test category
for category in "${test_categories[@]}"; do
    IFS=':' read -r name file <<< "$category"
    echo ""
    echo "📋 Testing: $name"
    echo "   File: tests/e2e/$file"
    echo "   ----------------------------------------"
    
    if DATABASE_URL="postgresql://postgres:postgres@localhost/synteraiq_test" \
       ./venv/bin/pytest tests/e2e/$file -v --tb=short; then
        echo -e "   ${GREEN}✓ $name tests passed${NC}"
        ((passed_tests++))
    else
        echo -e "   ${RED}✗ $name tests failed${NC}"
        ((failed_tests++))
    fi
    ((total_tests++))
done

echo ""
echo "================================================"
echo "              Test Summary"
echo "================================================"
echo ""

if [ $failed_tests -eq 0 ]; then
    echo -e "${GREEN}✨ All test categories passed! ($passed_tests/$total_tests)${NC}"
    echo ""
    echo "✅ System Components Verified:"
    echo "   • Department architecture and workspace matching"
    echo "   • AOP upload with automatic department creation"
    echo "   • Proposal creation with instructions field"
    echo "   • File attachment storage and management"
    echo "   • Autofill context aggregation from multiple sources"
    echo "   • Hierarchical chat agent system"
    echo "   • Agent routing and context gathering"
    echo "   • Conversation memory per agent"
    echo "   • LLM integration with mock provider"
    exit 0
else
    echo -e "${RED}❌ Some tests failed ($failed_tests/$total_tests categories)${NC}"
    echo -e "${GREEN}   Passed: $passed_tests categories${NC}"
    echo -e "${RED}   Failed: $failed_tests categories${NC}"
    echo ""
    echo "Please review the failures above and fix any issues."
    exit 1
fi