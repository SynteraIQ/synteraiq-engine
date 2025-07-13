# Organization Service

The `OrganizationService` provides comprehensive management of organizations within the multi-tenant system. It handles CRUD operations, admin management, invitations, and analytics for organizations.

## Features

- **Organization CRUD Operations**: Create, read, update, delete organizations
- **Admin Management**: Add, update, remove organization administrators
- **Invitation System**: Send and manage invitations to join organizations
- **Statistics & Analytics**: Get organization statistics and usage limits
- **Multi-tenant Scoping**: All operations are properly scoped to accounts and organizations

## Usage Examples

### Basic Organization Operations

```python
from apps.api.services.organization_service import OrganizationService
from apps.api.schemas.organization import OrganizationCreate, OrganizationUpdate

# Initialize service
org_service = OrganizationService(db_session)

# Create a new organization
org_data = OrganizationCreate(
    account_id=account_uuid,
    name="Engineering Team",
    slug="engineering",
    description="Software engineering organization",
    email="eng@company.com",
    max_users=50
)

organization = org_service.create_organization(org_data, created_by=user_uuid)

# Get organization by ID
org = org_service.get_organization_by_id(organization.id, account_uuid)

# Update organization
update_data = OrganizationUpdate(
    name="Advanced Engineering Team",
    max_users=75
)
updated_org = org_service.update_organization(
    organization.id, 
    account_uuid, 
    update_data
)

# Activate organization
activated_org = org_service.activate_organization(organization.id, account_uuid)
```

### Admin Management

```python
from apps.api.schemas.organization import OrganizationAdminCreate

# Add organization admin
admin_data = OrganizationAdminCreate(
    account_id=account_uuid,
    organization_id=org_uuid,
    user_id=user_uuid,
    can_manage_users=True,
    can_manage_settings=True,
    can_view_analytics=True
)

admin = org_service.add_organization_admin(admin_data)

# Get all admins for organization
admins = org_service.get_organization_admins(account_uuid, org_uuid)

# Remove admin
org_service.remove_organization_admin(admin.id, account_uuid, org_uuid)
```

### Invitation Management

```python
from apps.api.schemas.organization import OrganizationInvitationCreate
from apps.api.models.enums import UserRole

# Create invitation
invitation_data = OrganizationInvitationCreate(
    account_id=account_uuid,
    organization_id=org_uuid,
    email="newuser@company.com",
    role=UserRole.USER,
    message="Welcome to our engineering team!"
)

invitation = org_service.create_organization_invitation(invitation_data)

# Get pending invitations
pending_invitations = org_service.get_organization_invitations(
    account_uuid, 
    org_uuid, 
    is_accepted=False
)

# Accept invitation
org_service.accept_organization_invitation(invitation.id, user_uuid)
```

### Statistics and Analytics

```python
# Get organization statistics
stats = org_service.get_organization_stats(account_uuid, org_uuid)
print(f"Total users: {stats['total_users']}")
print(f"Active users: {stats['active_users']}")
print(f"Admin count: {stats['admin_count']}")

# Check organization limits
limits = org_service.check_organization_limits(account_uuid, org_uuid)
if limits['users_at_limit']:
    print("Organization has reached user limit")
```

### Search and Filtering

```python
# Search organizations
results = org_service.search_organizations(account_uuid, "engineering")

# Get organizations by status
active_orgs = org_service.get_organizations_by_status(
    account_uuid, 
    OrganizationStatus.ACTIVE
)

# Get organizations with pagination
orgs = org_service.get_organizations(
    account_uuid,
    status=OrganizationStatus.ACTIVE,
    skip=0,
    limit=10
)
```

## Service Methods

### Organization CRUD
- `create_organization()` - Create new organization
- `get_organization_by_id()` - Get organization by ID
- `get_organization_by_slug()` - Get organization by slug
- `get_organizations()` - List organizations with filtering
- `update_organization()` - Update organization details
- `delete_organization()` - Delete organization
- `activate_organization()` - Activate organization
- `suspend_organization()` - Suspend organization

### Admin Management
- `add_organization_admin()` - Add organization admin
- `get_organization_admins()` - Get organization admins
- `update_organization_admin()` - Update admin permissions
- `remove_organization_admin()` - Remove organization admin

### Invitation Management
- `create_organization_invitation()` - Create invitation
- `get_organization_invitations()` - Get invitations
- `accept_organization_invitation()` - Accept invitation
- `decline_organization_invitation()` - Decline invitation

### Analytics
- `get_organization_stats()` - Get organization statistics
- `check_organization_limits()` - Check usage limits
- `search_organizations()` - Search organizations
- `get_organizations_by_status()` - Filter by status

## Multi-tenant Features

The service integrates with the `MultiTenantService` to provide:
- Account-level scoping for all operations
- Organization-level access validation
- Cross-organization access within the same account
- Proper permission checking and validation

## Error Handling

The service includes comprehensive error handling for:
- Account and organization validation
- Unique constraint violations (slugs, emails)
- User limit enforcement
- Permission validation
- Invitation expiration and status checks 