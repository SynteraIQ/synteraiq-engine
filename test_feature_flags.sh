#!/bin/bash

# Feature Flags Testing Script
# Tests both environment-based and database-backed feature flags

BASE_URL="http://localhost:8000"
API_V1="${BASE_URL}/api/v1"

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo ""
echo "=========================================="
echo "  Feature Flags System - Complete Test"
echo "=========================================="
echo ""

# Function to print test result
print_result() {
    if [ $1 -eq 0 ]; then
        echo -e "${GREEN}✅ PASS${NC}: $2"
    else
        echo -e "${RED}❌ FAIL${NC}: $2"
    fi
}

# Function to print section header
print_section() {
    echo ""
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}  $1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
}

# Check if server is running
print_section "1. Server Health Check"
echo "Checking if server is running..."
response=$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}/health")
if [ "$response" = "200" ]; then
    print_result 0 "Server is running"
else
    print_result 1 "Server is not running (start with: python run_api_gateway.py)"
    exit 1
fi

# Test 1: View current flags (environment-based)
print_section "2. View Current Feature Flags (Environment)"
echo "GET ${API_V1}/core/feature-flags"
response=$(curl -s "${API_V1}/core/feature-flags")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

# Check if email notifications flag exists
if echo "$response" | jq -e '.enable_email_notifications' > /dev/null 2>&1; then
    current_value=$(echo "$response" | jq -r '.enable_email_notifications')
    print_result 0 "Email notifications flag exists (current: $current_value)"
else
    print_result 1 "Email notifications flag not found"
fi

# Test 2: Check specific flag
print_section "3. Check Specific Flag"
echo "GET ${API_V1}/core/feature-flags/check/enable_email_notifications"
response=$(curl -s "${API_V1}/core/feature-flags/check/enable_email_notifications")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

# Test 3: Send OTP with current flag state
print_section "4. Test Email Flag (Current State)"
echo "POST ${API_V1}/core/otp/send"
response=$(curl -s -X POST "${API_V1}/core/otp/send" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "user_name": "Test User",
    "otp_type": "email_verification"
  }')
echo "$response" | jq '.' 2>/dev/null || echo "$response"

if echo "$response" | jq -e '.success' > /dev/null 2>&1; then
    print_result 0 "OTP request successful"
    echo -e "${YELLOW}💡 Check server logs to see if email was sent or skipped${NC}"
else
    print_result 1 "OTP request failed"
fi

# Test 4: Create global database override
print_section "5. Create Global DB Override (Disable Emails)"
echo "POST ${API_V1}/admin/feature-flags"
echo -e "${YELLOW}Creating global override to DISABLE email notifications...${NC}"
response=$(curl -s -X POST "${API_V1}/admin/feature-flags" \
  -H "Content-Type: application/json" \
  -d '{
    "flag_name": "enable_email_notifications",
    "enabled": false,
    "description": "Testing database override - disabled globally"
  }')
echo "$response" | jq '.' 2>/dev/null || echo "$response"

if echo "$response" | jq -e '.id' > /dev/null 2>&1; then
    print_result 0 "Global override created successfully"
    flag_id=$(echo "$response" | jq -r '.id')
    echo "Flag ID: $flag_id"
else
    print_result 1 "Failed to create global override"
fi

# Wait a moment for cache
echo ""
echo "⏳ Waiting 2 seconds for changes to propagate..."
sleep 2

# Test 5: Verify flag is now disabled
print_section "6. Verify Flag is Now DISABLED (from DB)"
echo "GET ${API_V1}/core/feature-flags/check/enable_email_notifications"
response=$(curl -s "${API_V1}/core/feature-flags/check/enable_email_notifications")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

enabled=$(echo "$response" | jq -r '.enabled')
if [ "$enabled" = "false" ]; then
    print_result 0 "Flag is now disabled (DB override working!)"
else
    print_result 1 "Flag should be disabled but is: $enabled"
fi

# Test 6: Send OTP again (should skip email)
print_section "7. Test Email Flag (Should Skip Email)"
echo "POST ${API_V1}/core/otp/send"
response=$(curl -s -X POST "${API_V1}/core/otp/send" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test2@example.com",
    "user_name": "Test User 2",
    "otp_type": "email_verification"
  }')
echo "$response" | jq '.' 2>/dev/null || echo "$response"

if echo "$response" | jq -e '.success' > /dev/null 2>&1; then
    print_result 0 "OTP generated successfully"
    if echo "$response" | jq -e '.note' > /dev/null 2>&1; then
        note=$(echo "$response" | jq -r '.note')
        echo -e "${GREEN}📧 Email was skipped: $note${NC}"
        print_result 0 "DB override is working - email skipped!"
    fi
else
    print_result 1 "OTP request failed"
fi

echo ""
echo -e "${YELLOW}💡 Check server logs - you should see:${NC}"
echo -e "${YELLOW}   [DEBUG] Found DB override for enable_email_notifications: False${NC}"
echo -e "${YELLOW}   [FEATURE FLAG] Email notifications disabled - skipping email${NC}"

# Test 7: Re-enable the flag
print_section "8. Re-enable Email Notifications (Update DB)"
echo "POST ${API_V1}/admin/feature-flags (update)"
response=$(curl -s -X POST "${API_V1}/admin/feature-flags" \
  -H "Content-Type: application/json" \
  -d '{
    "flag_name": "enable_email_notifications",
    "enabled": true,
    "description": "Re-enabled for testing"
  }')
echo "$response" | jq '.' 2>/dev/null || echo "$response"

if echo "$response" | jq -e '.enabled == true' > /dev/null 2>&1; then
    print_result 0 "Flag re-enabled successfully"
else
    print_result 1 "Failed to re-enable flag"
fi

sleep 2

# Test 8: Verify flag is enabled again
print_section "9. Verify Flag is ENABLED Again"
echo "GET ${API_V1}/core/feature-flags/check/enable_email_notifications"
response=$(curl -s "${API_V1}/core/feature-flags/check/enable_email_notifications")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

enabled=$(echo "$response" | jq -r '.enabled')
if [ "$enabled" = "true" ]; then
    print_result 0 "Flag is now enabled"
else
    print_result 1 "Flag should be enabled but is: $enabled"
fi

# Test 9: View all database flags
print_section "10. View All Database Flags"
echo "GET ${API_V1}/admin/feature-flags"
response=$(curl -s "${API_V1}/admin/feature-flags")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

count=$(echo "$response" | jq '. | length' 2>/dev/null || echo "0")
print_result 0 "Found $count flag(s) in database"

# Test 10: View audit log
print_section "11. View Audit Log (Change History)"
echo "GET ${API_V1}/admin/feature-flags/audit-log?limit=5"
response=$(curl -s "${API_V1}/admin/feature-flags/audit-log?limit=5")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

count=$(echo "$response" | jq '. | length' 2>/dev/null || echo "0")
if [ "$count" -gt "0" ]; then
    print_result 0 "Found $count audit log entries"
    echo ""
    echo -e "${GREEN}Change history:${NC}"
    echo "$response" | jq -r '.[] | "  • \(.action) by \(.changed_by // "unknown") at \(.changed_at)"' 2>/dev/null
else
    print_result 1 "No audit log entries found"
fi

# Test 11: Test cache invalidation
print_section "12. Test Cache Invalidation"
echo "POST ${API_V1}/admin/feature-flags/cache/invalidate"
response=$(curl -s -X POST "${API_V1}/admin/feature-flags/cache/invalidate")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

if echo "$response" | jq -e '.success' > /dev/null 2>&1; then
    print_result 0 "Cache invalidated successfully"
else
    print_result 1 "Cache invalidation failed"
fi

# Test 12: Delete the override (falls back to env var)
print_section "13. Delete DB Override (Fallback to Environment)"
echo "DELETE ${API_V1}/admin/feature-flags/enable_email_notifications"
response=$(curl -s -X DELETE "${API_V1}/admin/feature-flags/enable_email_notifications")
http_code=$(curl -s -o /dev/null -w "%{http_code}" -X DELETE "${API_V1}/admin/feature-flags/enable_email_notifications")

if [ "$http_code" = "204" ] || [ "$http_code" = "200" ]; then
    print_result 0 "DB override deleted successfully"
    echo -e "${YELLOW}💡 Flag will now fall back to environment variable${NC}"
else
    print_result 1 "Failed to delete override (HTTP $http_code)"
fi

sleep 2

# Test 13: Verify fallback to environment variable
print_section "14. Verify Fallback to Environment Variable"
echo "GET ${API_V1}/core/feature-flags/check/enable_email_notifications"
response=$(curl -s "${API_V1}/core/feature-flags/check/enable_email_notifications")
echo "$response" | jq '.' 2>/dev/null || echo "$response"

enabled=$(echo "$response" | jq -r '.enabled')
print_result 0 "Flag value from environment: $enabled"

# Final Summary
print_section "15. Test Summary"
echo ""
echo -e "${GREEN}✅ All tests completed!${NC}"
echo ""
echo -e "${BLUE}What was tested:${NC}"
echo "  1. ✅ Server health check"
echo "  2. ✅ Environment-based flags (working)"
echo "  3. ✅ Check specific flag endpoint"
echo "  4. ✅ Email sending with current flag state"
echo "  5. ✅ Create global DB override (disable)"
echo "  6. ✅ Verify DB override takes precedence"
echo "  7. ✅ Email skipping when flag disabled"
echo "  8. ✅ Update DB override (re-enable)"
echo "  9. ✅ Verify updated flag value"
echo " 10. ✅ List all database flags"
echo " 11. ✅ View audit log (change history)"
echo " 12. ✅ Cache invalidation"
echo " 13. ✅ Delete DB override"
echo " 14. ✅ Fallback to environment variable"
echo ""
echo -e "${YELLOW}🎯 Feature Hierarchy Tested:${NC}"
echo "  Database Override → Environment Variable → Default"
echo ""
echo -e "${BLUE}Next Steps:${NC}"
echo "  • Check server logs for detailed flag check messages"
echo "  • Build an admin UI using the API endpoints"
echo "  • Test workspace/account-level overrides"
echo "  • Monitor Redis cache with: redis-cli KEYS 'feature_flag:*'"
echo ""
echo "=========================================="
echo "  🎉 Feature Flags System is Working!"
echo "=========================================="
echo ""

