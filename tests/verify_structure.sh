#!/bin/bash
# Verification Script for Test Suite Reorganization

echo "=================================================="
echo "  Test Suite Structure Verification"
echo "=================================================="
echo ""

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 1. Check directory structure
echo -e "${BLUE}1. Checking Directory Structure...${NC}"
EXPECTED_DIRS=(
    "unit"
    "unit/entities/core"
    "unit/entities/finance"
    "unit/repositories/core"
    "unit/repositories/finance"
    "unit/services/core"
    "unit/services/finance/capex"
    "unit/configuration"
    "unit/utils"
    "integration"
    "integration/api/core"
    "integration/api/finance/capex"
    "integration/workflows"
    "integration/systems"
    "e2e"
    "fixtures"
    "_archive"
)

for dir in "${EXPECTED_DIRS[@]}"; do
    if [ -d "$dir" ]; then
        echo -e "   ${GREEN}✓${NC} $dir exists"
    else
        echo -e "   ${YELLOW}✗${NC} $dir missing"
    fi
done
echo ""

# 2. Check configuration files
echo -e "${BLUE}2. Checking Configuration Files...${NC}"
CONFIG_FILES=(
    "pytest.ini"
    "conftest.py"
    "README.md"
    "REORGANIZATION_SUMMARY.md"
    "_archive/README.md"
)

for file in "${CONFIG_FILES[@]}"; do
    if [ -f "$file" ]; then
        echo -e "   ${GREEN}✓${NC} $file exists"
    else
        echo -e "   ${YELLOW}✗${NC} $file missing"
    fi
done
echo ""

# 3. Count test files
echo -e "${BLUE}3. Test File Statistics...${NC}"
UNIT_TESTS=$(find unit -name "test_*.py" 2>/dev/null | wc -l)
INTEGRATION_TESTS=$(find integration -name "test_*.py" 2>/dev/null | wc -l)
E2E_TESTS=$(find e2e -name "test_*.py" 2>/dev/null | wc -l)
ARCHIVED_TESTS=$(find _archive -name "test_*.py" 2>/dev/null | wc -l)
TOTAL_TESTS=$((UNIT_TESTS + INTEGRATION_TESTS + E2E_TESTS))

echo "   Unit Tests:        $UNIT_TESTS files"
echo "   Integration Tests: $INTEGRATION_TESTS files"
echo "   E2E Tests:         $E2E_TESTS files"
echo "   Total Active:      $TOTAL_TESTS files"
echo "   Archived:          $ARCHIVED_TESTS files"
echo ""

# 4. Check __init__.py files
echo -e "${BLUE}4. Checking Package Structure...${NC}"
MISSING_INIT=0
for dir in $(find . -type d -not -path '*/__pycache__/*' -not -path '*/_archive/*' -not -path './.pytest_cache/*'); do
    if [ ! -f "$dir/__init__.py" ]; then
        MISSING_INIT=$((MISSING_INIT + 1))
    fi
done

if [ $MISSING_INIT -eq 0 ]; then
    echo -e "   ${GREEN}✓${NC} All directories have __init__.py"
else
    echo -e "   ${YELLOW}!${NC} $MISSING_INIT directories missing __init__.py"
fi
echo ""

# 5. List key test files
echo -e "${BLUE}5. Key Test Files...${NC}"
KEY_FILES=(
    "unit/entities/core/test_user_approval_authority.py"
    "unit/repositories/core/test_user_approval_authority_repository.py"
    "unit/services/core/test_approval_authority_service.py"
    "unit/configuration/test_default_permissions.py"
    "integration/api/core/test_approval_authority_api.py"
    "integration/systems/test_permission_system.py"
)

for file in "${KEY_FILES[@]}"; do
    if [ -f "$file" ]; then
        echo -e "   ${GREEN}✓${NC} $file"
    else
        echo -e "   ${YELLOW}✗${NC} $file (missing)"
    fi
done
echo ""

# Summary
echo "=================================================="
echo -e "${GREEN}  Verification Complete!${NC}"
echo "=================================================="
echo ""
echo "Next Steps:"
echo "  1. Run: pytest -v"
echo "  2. Run: pytest --cov --cov-report=html"
echo "  3. Review: tests/README.md"
echo ""

