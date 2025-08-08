# AOP Upload Postman Collection

This collection tests the AOP (Annual Operating Plan) file upload functionality.

## Setup

1. **Import Collection and Environment**
   - Import `AOP_Upload_Test.postman_collection.json` into Postman
   - Import `AOP_Upload_Test.postman_environment.json` as environment
   - Select the "AOP Upload Test Environment" in Postman

2. **Test Files Available**
   - `test_simple.csv` - Basic project data without year allocations
   - `test_with_years.csv` - Projects with fiscal year budget breakdowns
   - `test_invalid.csv` - Invalid data for testing validation

## Running Tests

1. **Authentication**
   - Run "Get Test Token" first - this sets up authentication for all subsequent requests
   - Token is automatically saved to environment variables

2. **Upload Tests**
   - **Upload CSV - Simple**: Tests basic CSV upload
   - **Upload CSV - With Year Allocations**: Tests CSV with FY columns
   - **Upload Excel File**: Tests Excel format (requires .xlsx file)
   - **Upload with Missing Required Fields**: Tests validation

3. **Dashboard**
   - **Get Dashboard Metrics**: View uploaded project statistics
   - **List Projects**: List all uploaded projects

## CSV Format Requirements

### Required Fields
- `Project Name` (or variations: Name, PROJECT_NAME, Project)
- `Department` (or variations: Dept, Unit, Division)
- `Cost` (or variations: Budget, Total Cost, Amount, CAPEX)

### Optional Fields
- `Type` (Growth, Maintenance, Replacement, Regulatory, Strategic)
- `Nature` (New, Expansion, Upgrade, Refurbishment)
- `Priority` (Critical, High, Medium, Low)
- `Description`
- `Category`
- `WBS Number`
- `Project No` (auto-generated if not provided)

### Year Allocation Columns (Optional)
- `FY2024`, `FY2025`, etc. - For fiscal year planning
- `FY2024 Planned`, `FY2024 Approved`, `FY2024 Actual` - For detailed allocations

## Expected Responses

### Successful Upload
```json
{
  "success": true,
  "version": 1,
  "projects_created": 5,
  "projects_skipped": 0,
  "errors": [],
  "processing_time": 0.123
}
```

### Validation Errors
```json
{
  "success": false,
  "errors": [
    "Row 2: Missing required fields: Project Name, Cost",
    "Row 3: Invalid budget amount (must be > 0)"
  ]
}
```

## Testing from Command Line

You can also test using curl:

```bash
# Get token
TOKEN=$(curl -s http://localhost:8000/api/v1/auth/test-token | jq -r '.access_token')

# Upload CSV
curl -X POST http://localhost:8000/api/v1/finance/aop/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@test_simple.csv" \
  -F "version_note=Test upload" \
  | jq
```

## Notes

- Duplicate projects (same name + department) are automatically skipped
- Project numbers are auto-generated if not provided
- Departments that don't exist in workspaces will use placeholder IDs
- All amounts are stored in the account's base currency
- Year allocations default to current fiscal year if not specified