# SynteraIQ Postman Collections

This directory contains organized Postman collections for testing the SynteraIQ Engine API.

## Collections Overview

### 1. Account Management (`Account_Management.postman_collection.json`)
Complete account provisioning and management:
- **Account Provisioning**: Create accounts with all configurations, workspaces, roles, and admin users
- **Test Data Seeding**: Seed test users, AOP projects, CapEx proposals, and workflow templates
- **Account Management**: CRUD operations for accounts
- **Quick Setup Scripts**: One-click demo environment setup

### 2. AOP Management (`AOP_Management_Collection.json`)
Annual Operating Plan management:
- Upload AOP data from Excel/CSV
- List and filter projects
- Dashboard metrics
- Project year allocations

### 3. CapEx Proposals (`capex_proposal_complete.json`)
Capital Expenditure proposal management:
- Create and submit proposals
- Approval workflows
- Attachment management
- Multi-currency support

### 4. Workflow Engine (`flow_workflow_collection.json`)
Workflow execution and management:
- Workflow templates
- Workflow runs
- Approval tracking
- Step execution

## Environment Setup

### 1. Import Environment
Import `SynteraIQ_Environment.postman_environment.json` into Postman.

### 2. Configure Base URL
Default: `http://localhost:8000`
Update if your server runs on a different port.

### 3. Quick Start

#### Step 1: Provision an Account
Run: `Account Management > 1. Account Provisioning > Provision BUSINESS Account`

This creates:
- Account with regional settings
- 3 default workspaces (Operations, Finance, HR)
- 4 roles (Admin, Manager, User, Viewer)
- Admin user with credentials
- Workflow templates

#### Step 2: Seed Test Data
Run: `Account Management > 2. Test Data Seeding > Seed All Test Data`

This creates:
- 5 test users (password: `Test@123`)
  - manager@example.com (Manager role)
  - approver@example.com (Manager role)
  - finance@example.com (Admin role)
  - user1@example.com (User role)
  - viewer@example.com (Viewer role)
- 5 AOP projects with budgets
- 5 CapEx proposals in different statuses
- Additional workflow templates

## Account Types

### INDIVIDUAL
- 1 Personal workspace
- Best for: Individual consultants, freelancers

### BUSINESS (Recommended for testing)
- 3 Workspaces: Operations, Finance, HR
- Best for: Small to medium businesses

### ENTERPRISE
- 7 Workspaces: Corporate, Finance, Engineering, Operations, Sales & Marketing, HR, Legal
- Best for: Large corporations

## Test Credentials

### Admin User (created during provisioning)
- Email: Set during provisioning
- Password: Set during provisioning

### Test Users (created by seed endpoint)
- All test users have password: `Test@123`
- Emails:
  - manager@example.com
  - approver@example.com
  - finance@example.com
  - user1@example.com
  - viewer@example.com

## Environment Variables

Key variables set automatically:
- `account_id`: Set after account provisioning
- `account_slug`: Account identifier
- `admin_user_id`: Admin user ID
- `admin_email`: Admin email
- `auth_token`: JWT token after login
- `workspace_id`: Current workspace
- `proposal_id`: Current CapEx proposal
- `project_id`: Current AOP project

## Testing Flow

### Complete E2E Testing
1. **Provision Account**: Creates account infrastructure
2. **Seed Test Data**: Populates with sample data
3. **Login**: Get authentication token
4. **Upload AOP**: Import budget data
5. **Create CapEx Proposal**: Submit for approval
6. **Execute Workflow**: Process approvals
7. **Check Status**: Monitor workflow progress

### Quick Demo Setup
Use `Account Management > 4. Quick Setup Scripts > Complete Demo Setup` for one-click setup.

## Security Notes

⚠️ **Development Only**: The test data seeding endpoint should be disabled in production.

⚠️ **Test Accounts**: Only seed data for accounts with test slugs (example-corp, test-company, demo-account).

⚠️ **Default Passwords**: Change all default passwords in production.

## Troubleshooting

### Account Already Exists
If provisioning fails due to duplicate slug, the pre-request script generates unique slugs with timestamps.

### Missing Dependencies
Ensure all required services are running:
```bash
task dev  # Starts all services
```

### Database Issues
Reset database if needed:
```bash
task reset  # Reset and recreate database
```

## Collection Organization

Each collection follows this structure:
```
Collection
├── 1. Setup/Provisioning
├── 2. Core Operations
├── 3. Advanced Features
└── 4. Utilities/Testing
```

## Best Practices

1. **Use Environment Variables**: Don't hardcode IDs or credentials
2. **Run Tests**: Each request includes test scripts for validation
3. **Check Console**: Important information logged to Postman console
4. **Sequential Execution**: Some operations depend on previous steps
5. **Clean Up**: Use deactivate endpoints to clean up test data

## Support

For issues or questions:
1. Check the console for detailed error messages
2. Verify all services are running
3. Ensure database migrations are up to date
4. Check server logs for detailed errors