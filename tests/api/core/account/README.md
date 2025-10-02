# Account API Tests

This directory contains comprehensive tests for the Account API endpoints.

## Test Files

### `test_signup_setup.py`
- Tests the complete signup and setup flow
- Verifies account creation, RBAC seeding, and workspace setup
- Tests regional settings detection based on email domains
- End-to-end flow validation

### `test_list_get.py` ✨ (New)
- Tests account listing with pagination, filtering, and search
- Tests account detail retrieval with statistics
- Comprehensive permission and access control testing
- Error handling and edge cases

## Running the Tests

### Prerequisites
1. Ensure the API server is running on `http://localhost:8000`
2. Database should be accessible and properly configured
3. Install test dependencies: `pip install pytest pytest-asyncio httpx`

### Run All Account Tests
```bash
# From the project root
python -m pytest tests/api/core/account/ -v
```

### Run Specific Test File
```bash
# Test signup/setup flow
python -m pytest tests/api/core/account/test_signup_setup.py -v

# Test list/get endpoints
python -m pytest tests/api/core/account/test_list_get.py -v
```

### Run Specific Test Method
```bash
# Test just the list endpoint
python -m pytest tests/api/core/account/test_list_get.py::TestAccountListGet::test_list_accounts_success -v

# Test just the get endpoint  
python -m pytest tests/api/core/account/test_list_get.py::TestAccountListGet::test_get_account_success -v
```

### Quick Manual Test
```bash
# Run the simple endpoint tester (from project root)
python test_account_endpoints.py
```

## Test Coverage

### Account List Endpoint (`GET /api/v1/core/accounts`)

**Functionality Tests:**
- ✅ Basic listing with default pagination
- ✅ Custom pagination (page, page_size)
- ✅ Search by account name, slug, and admin email
- ✅ Filter by status, type, subscription_tier, country
- ✅ Sorting by various fields (asc/desc)
- ✅ Response structure validation
- ✅ Statistics included (user_count, workspace_count)

**Security Tests:**
- ✅ Super admin permission required
- ✅ Regular users get 403 Forbidden
- ✅ Unauthenticated requests get 401 Unauthorized

**Edge Cases:**
- ✅ Large page sizes (up to 100)
- ✅ Invalid page sizes return 422
- ✅ Empty search results
- ✅ Invalid filter values

### Account Get Endpoint (`GET /api/v1/core/accounts/{id}`)

**Functionality Tests:**
- ✅ Successful account retrieval with complete details
- ✅ Statistics included (user_count, workspace_count)
- ✅ Response structure validation
- ✅ Regional settings included

**Error Handling:**
- ✅ Non-existent account returns 404
- ✅ Invalid UUID format returns 422
- ✅ Proper error messages

**Security Tests:**
- ✅ Super admin permission required
- ✅ Regular users get 403 Forbidden
- ✅ Unauthenticated requests get 401 Unauthorized

## Test Data

The tests create the following test data:
- 1 Super admin user with full permissions
- 3 Test accounts with different properties:
  - US account (`@example.com`)
  - Indian account (`@example.in`) 
  - Generic account (`@demo.org`)
- Each account has 1+ workspaces and users

## API Response Examples

### List Response
```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "name": "Test Company 1",
        "slug": "test-company-1",
        "status": "active",
        "status_label": "Active",
        "status_semantic": "success",
        "type": "business",
        "subscription_tier": "trial",
        "country": "USA",
        "currency": "USD",
        "user_count": 1,
        "workspace_count": 1,
        "created_at": "2024-01-15T10:30:00Z",
        "created_at_display": "15/01/2024",
        "created_at_relative": "2 days ago",
        "is_active": true,
        "has_workspaces": true
      }
    ],
    "total": 5,
    "page": 1,
    "page_size": 20,
    "total_pages": 1,
    "has_next": false,
    "has_prev": false
  }
}
```

### Detail Response
```json
{
  "success": true,
  "data": {
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "name": "Test Company 1",
    "slug": "test-company-1",
    "display_name": "Test Company 1",
    "type": "business",
    "status": "active",
    "subscription_tier": "trial",
    "created_at": "2024-01-15T10:30:00Z",
    "updated_at": "2024-01-15T10:30:00Z",
    "country": "USA",
    "currency": "USD",
    "timezone": "America/New_York",
    "language": "en-US",
    "user_count": 1,
    "workspace_count": 1
  }
}
```

## Notes

- Tests use unique email addresses with timestamps to avoid conflicts
- Super admin permissions are simulated (in production, would need proper RBAC setup)
- Tests clean up after themselves where possible
- Some tests may be skipped if prerequisites aren't met
- Tests are designed to be independent and can run in any order

## Troubleshooting

### Common Issues

1. **403 Permissions Error**: The user doesn't have admin permissions
   - Ensure super admin setup is correct
   - Check RBAC configuration

2. **404 Not Found**: Endpoint not registered
   - Verify router is properly included
   - Check API server is running latest code

3. **500 Internal Server Error**: Database or service layer issue
   - Check database connection
   - Verify all repository methods are implemented
   - Check logs for detailed error messages

4. **422 Validation Error**: Invalid request parameters
   - Check parameter types and constraints
   - Verify UUID format for IDs