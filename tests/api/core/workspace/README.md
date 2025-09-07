# Workspace API Tests

This directory contains comprehensive tests for the Workspace API endpoints.

## Test Files

### `test_list_get.py` ✨
- Tests workspace listing with pagination, filtering, and search
- Tests workspace detail retrieval and current workspace
- Comprehensive permission and access control testing
- Cross-account access restriction verification
- Error handling and edge cases

## Running the Tests

### Prerequisites
1. Ensure the API server is running on `http://localhost:8000`
2. Database should be accessible and properly configured
3. Install test dependencies: `pip install pytest pytest-asyncio httpx`

### Run All Workspace Tests
```bash
# From the project root
python -m pytest tests/api/core/workspace/ -v
```

### Run Specific Test File
```bash
# Test list/get endpoints
python -m pytest tests/api/core/workspace/test_list_get.py -v
```

### Run Specific Test Method
```bash
# Test just the list endpoint
python -m pytest tests/api/core/workspace/test_list_get.py::TestWorkspaceListGet::test_list_workspaces_success -v

# Test just the get endpoint  
python -m pytest tests/api/core/workspace/test_list_get.py::TestWorkspaceListGet::test_get_workspace_success -v

# Test current workspace
python -m pytest tests/api/core/workspace/test_list_get.py::TestWorkspaceListGet::test_get_current_workspace_success -v
```

### Quick Manual Test
```bash
# Run the simple endpoint tester (from project root)
python test_workspace_endpoints.py
```

## Test Coverage

### Workspace List Endpoint (`GET /api/v1/core/workspaces`)

**Functionality Tests:**
- ✅ Basic listing with default pagination
- ✅ Custom pagination (page, page_size) 
- ✅ Search by workspace name and description
- ✅ Filter by status
- ✅ Response structure validation
- ✅ Pagination metadata (meta.pagination structure)

**Security Tests:**
- ✅ workspace.read permission required
- ✅ Account scoping (users only see their workspaces)
- ✅ Unauthenticated requests get 401/403

**Edge Cases:**
- ✅ Large page sizes (up to 100)
- ✅ Invalid page sizes return 422
- ✅ Empty search results
- ✅ Invalid filter values

### Workspace Get Endpoint (`GET /api/v1/core/workspaces/{id}`)

**Functionality Tests:**
- ✅ Successful workspace retrieval with complete details
- ✅ Response structure validation
- ✅ Workspace data integrity

**Error Handling:**
- ✅ Non-existent workspace returns 404
- ✅ Invalid UUID format returns 422
- ✅ Proper error messages

**Security Tests:**
- ✅ workspace.read permission required
- ✅ Cross-account access blocked (404/403)
- ✅ Unauthenticated requests get 401/403

### Current Workspace Endpoint (`GET /api/v1/core/workspaces/current`)

**Functionality Tests:**
- ✅ Successful current workspace retrieval
- ✅ Returns correct workspace for authenticated user
- ✅ Response structure validation

**Security Tests:**
- ✅ Authentication required
- ✅ Returns user's current workspace only

## Test Data

The tests create the following test data:
- 1 Main user with workspace for primary testing
- 2+ Additional users with workspaces for cross-account testing
- Each workspace has unique names and company associations
- All created via proper signup → setup flow

## API Response Examples

### List Response
```json
{
  "success": true,
  "data": [
    {
      "id": "123e4567-e89b-12d3-a456-426614174000",
      "name": "Test Workspace",
      "slug": "test-workspace",
      "account_id": "456e7890-e12f-34a5-b678-901234567890",
      "created_at": "2024-01-15T10:30:00Z",
      "updated_at": "2024-01-15T10:30:00Z"
    }
  ],
  "meta": {
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total": 5,
      "total_pages": 1,
      "has_next": false,
      "has_prev": false
    }
  },
  "message": "Found 1 workspaces"
}
```

### Detail Response
```json
{
  "success": true,
  "data": {
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "name": "Test Workspace",
    "slug": "test-workspace",
    "account_id": "456e7890-e12f-34a5-b678-901234567890",
    "created_at": "2024-01-15T10:30:00Z",
    "updated_at": "2024-01-15T10:30:00Z"
  },
  "message": "Workspace details retrieved successfully"
}
```

### Current Workspace Response
```json
{
  "success": true,
  "data": {
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "name": "Test Workspace",
    "slug": "test-workspace", 
    "account_id": "456e7890-e12f-34a5-b678-901234567890"
  },
  "message": "Current workspace retrieved successfully"
}
```

## Architecture Notes

### Response Structure Differences
Unlike account endpoints, workspace endpoints use a different pagination structure:
- **Accounts**: Pagination data directly in `data` field
- **Workspaces**: Pagination data in `meta.pagination` field
- Both patterns are valid and follow different conventions in the codebase

### Permission System
- Requires `workspace.read` permission for listing and retrieval
- Account-scoped: Users only see workspaces from their account
- Workspace-scoped: Current workspace is based on user's active workspace

### Service Layer Integration
- Uses ServiceHandler with ServiceResult pattern
- Proper error handling through service layer
- Consistent with other core module endpoints

## Notes

- Tests use unique email addresses with timestamps to avoid conflicts
- Cross-account testing verifies isolation between different accounts
- Tests are designed to be independent and can run in any order  
- Some tests may be skipped if prerequisites aren't met (e.g., need multiple workspaces)

## Troubleshooting

### Common Issues

1. **403/404 Permission Errors**: User doesn't have workspace.read permission
   - Ensure user has proper RBAC setup
   - Check workspace belongs to user's account

2. **404 Not Found**: Endpoint not registered or workspace doesn't exist
   - Verify router is properly included
   - Check workspace ID is valid and belongs to user's account

3. **500 Internal Server Error**: Database or service layer issue
   - Check database connection
   - Verify all service methods are implemented
   - Check logs for detailed error messages

4. **422 Validation Error**: Invalid request parameters
   - Check parameter types and constraints
   - Verify UUID format for workspace IDs

5. **Different Response Structure**: Workspace endpoints use `meta.pagination`
   - This is expected behavior, different from account endpoints
   - Both patterns exist in the codebase