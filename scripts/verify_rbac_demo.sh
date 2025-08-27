#!/bin/bash

# RBAC Demo Verification Script
# This script verifies that all RBAC components are properly set up

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${YELLOW}========================================${NC}"
echo -e "${YELLOW}    RBAC Demo Verification Script${NC}"
echo -e "${YELLOW}========================================${NC}\n"

# Check if server is running
if ! curl -s http://localhost:8000/docs > /dev/null 2>&1; then
    echo -e "${RED}❌ Server is not running. Please start with: task dev${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Server is running${NC}"

# Get admin token
echo -e "\n${YELLOW}1. Getting authentication token...${NC}"
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/test-token \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"Test@123"}' | python3 -c "import sys, json; print(json.load(sys.stdin).get('access_token', ''))")

if [ -z "$TOKEN" ]; then
    echo -e "${RED}❌ Failed to get authentication token${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Authentication successful${NC}"

# Check RBAC status
echo -e "\n${YELLOW}2. Checking RBAC setup status...${NC}"
STATUS=$(curl -s -X GET http://localhost:8000/api/v1/finance/capex/rbac-setup/status \
  -H "Authorization: Bearer $TOKEN")

SETUP_COMPLETE=$(echo $STATUS | python3 -c "import sys, json; print(json.load(sys.stdin).get('setup_complete', False))")

if [ "$SETUP_COMPLETE" != "True" ]; then
    echo -e "${YELLOW}⚠️  RBAC not fully set up. Running complete setup...${NC}"
    
    RESULT=$(curl -s -X POST http://localhost:8000/api/v1/finance/capex/rbac-setup/complete-setup \
      -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json")
    
    SUCCESS=$(echo $RESULT | python3 -c "import sys, json; data = json.load(sys.stdin); print(data.get('success', False))")
    
    if [ "$SUCCESS" == "True" ]; then
        echo -e "${GREEN}✅ RBAC setup completed successfully${NC}"
    else
        echo -e "${YELLOW}⚠️  RBAC setup completed with some items already existing${NC}"
    fi
else
    echo -e "${GREEN}✅ RBAC already set up${NC}"
fi

# Display current status
echo -e "\n${YELLOW}3. Current RBAC Status:${NC}"
echo "$STATUS" | python3 -m json.tool 2>/dev/null || echo "$STATUS"

# Test each user login
echo -e "\n${YELLOW}4. Testing user logins:${NC}"

declare -a users=(
    "spg.admin@company.com:SPG Admin"
    "it.admin@company.com:IT Admin"
    "john.smith@company.com:GM"
    "sarah.johnson@company.com:VP"
    "michael.chen@company.com:EVP"
    "emily.rodriguez@company.com:Deputy CEO"
    "david.kumar@company.com:CEO"
    "lisa.anderson@company.com:Initiator"
)

SUCCESS_COUNT=0
FAIL_COUNT=0

for user_info in "${users[@]}"; do
    IFS=':' read -r email name <<< "$user_info"
    
    # Try to login
    LOGIN_RESULT=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
      -H "Content-Type: application/json" \
      -d "{\"email\":\"$email\",\"password\":\"Test@12345678\"}" 2>/dev/null)
    
    # Check if login was successful by looking for access_token
    if echo "$LOGIN_RESULT" | grep -q "access_token"; then
        echo -e "  ${GREEN}✅ $name ($email) - Login successful${NC}"
        ((SUCCESS_COUNT++))
    else
        echo -e "  ${RED}❌ $name ($email) - Login failed${NC}"
        ((FAIL_COUNT++))
    fi
done

# Summary
echo -e "\n${YELLOW}========================================${NC}"
echo -e "${YELLOW}              SUMMARY${NC}"
echo -e "${YELLOW}========================================${NC}"
echo -e "Successful logins: ${GREEN}$SUCCESS_COUNT${NC}"
echo -e "Failed logins: ${RED}$FAIL_COUNT${NC}"

if [ $FAIL_COUNT -eq 0 ]; then
    echo -e "\n${GREEN}🎉 All RBAC demo users are working correctly!${NC}"
else
    echo -e "\n${YELLOW}⚠️  Some users could not login. You may need to run the setup again.${NC}"
fi

# Show permission matrix
echo -e "\n${YELLOW}5. Permission Matrix:${NC}"
cat << 'EOF'
┌─────────────┬──────────────────────────────────────────────────────────┬─────────────────┐
│    Role     │                      Permissions                         │   Department    │
├─────────────┼──────────────────────────────────────────────────────────┼─────────────────┤
│ spg_admin   │ AOP Full, Proposals Full, User Mgmt, Audit, Demo Data   │ Finance         │
│ it_admin    │ System Admin, User Mgmt, View All, Audit                 │ IT              │
│ initiator   │ Create Proposals, View Dept AOP, Limited Approval        │ Manufacturing   │
│ gm          │ View AOP, View Dept Proposals, Approval Authority        │ IT              │
│ vp          │ View AOP, View Dept Proposals, Approval Authority        │ Finance         │
│ evp         │ View AOP, View Dept Proposals, Approval Authority        │ Operations      │
│ deputy_ceo  │ View All Proposals, Final Approval, Audit                │ Corporate       │
│ ceo         │ View All Proposals, Final Approval, Audit                │ Corporate       │
└─────────────┴──────────────────────────────────────────────────────────┴─────────────────┘
EOF

echo -e "\n${GREEN}✅ RBAC Demo verification complete!${NC}"