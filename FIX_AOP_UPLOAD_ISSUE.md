# Fix for AOP Upload Not Creating Projects

## Problem
When uploading AOP files through the smart upload feature, projects were not being created in the database. The issue was that the upload was successful but returned 0 projects created.

## Root Cause
The smart upload service (`api/services/smart_upload_service.py`) checks if the account and organization exist in the database before creating AOP projects. When using mock tokens for authentication, the hardcoded account_id and organization_id in the mock token did not match any existing records in the database.

## Solution

### 1. Updated Mock Token IDs
Modified the frontend mock token to use valid UUIDs instead of string IDs:
- **File**: `synteraiq-ui/apps/admin/app/api/auth/test-token/route.ts`
- **Changes**:
  - `account_id: 'test-account-123'` → `account_id: '00000000-0000-0000-0000-000000000001'`
  - `organization_id: 'test-org-456'` → `organization_id: '00000000-0000-0000-0000-000000000002'`

### 2. Created Test Data Script
Created a new script to initialize test data with matching IDs:
- **File**: `scripts/recreate-mock-test-data.py`
- **Purpose**: Creates test account and organization with the exact IDs used in the mock token

### 3. Test Data Details
The script creates:
- **Account**: 
  - ID: `00000000-0000-0000-0000-000000000001`
  - Name: Test Account
  - Slug: test-account
- **Organization**:
  - ID: `00000000-0000-0000-0000-000000000002`
  - Name: Test Organization
  - Slug: test-org
- **User**:
  - Email: test@example.com
  - Password: testpassword123
  - Role: Super Admin

## How to Use

1. **Initialize test data** (run once after database reset):
   ```bash
   cd synteraiq-engine
   ./venv/bin/python scripts/recreate-mock-test-data.py
   ```

2. **Reload the frontend** to get the updated mock token

3. **Upload AOP files** - they should now create projects successfully

## Verification
To verify the fix is working:
1. Upload an AOP file through the UI
2. Check the response - it should show `projects_created > 0`
3. Navigate to the CapEx Proposals page
4. When selecting "Budgeted" category, the uploaded projects should appear in the dropdown

## Technical Details

The issue was in the `_create_aop_projects` method in `smart_upload_service.py`:
```python
# Lines 253-258
account = self.db.query(Account).filter(Account.id == context.account_id).first()
organization = self.db.query(Organization).filter(Organization.id == context.organization_id).first()

if not account or not organization:
    logger.warning(f"Account or organization not found...")
    return []  # No projects created
```

With the matching test data, this check now passes and projects are created with the correct account_id and organization_id.