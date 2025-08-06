# Core Platform Entities

Domain models and business entities for the SynteraIQ Engine platform.

## Overview

This module contains all core business entities that represent the fundamental concepts of the platform. These entities follow Domain-Driven Design principles and implement various patterns for consistency and maintainability.

## Entity Structure

```
entities/
└── core/
    ├── base.py                    # Base entity class
    ├── mixins.py                  # Reusable entity mixins
    ├── account.py                 # Account (tenant) entity
    ├── account_*_config.py        # Account configuration entities
    ├── user.py                    # User entity
    ├── role.py                    # Role entity
    ├── permission.py              # Permission entity
    ├── user_role.py               # User-Role relationship
    └── workspace.py               # Workspace entity
```

## Base Classes and Mixins

### BaseEntity (`base.py`)

All entities inherit from `BaseEntity` which provides:

```python
class BaseEntity:
    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, onupdate=datetime.utcnow)
```

### Mixins (`mixins.py`)

#### SoftDeleteMixin
Implements soft delete functionality:
```python
class SoftDeleteMixin:
    deleted_at = Column(DateTime, nullable=True)
    
    def soft_delete(self):
        self.deleted_at = datetime.utcnow()
    
    @property
    def is_deleted(self):
        return self.deleted_at is not None
```

#### TenantScopedMixin
Ensures multi-tenant data isolation:
```python
class TenantScopedMixin:
    account_id = Column(UUID, ForeignKey('accounts.id'), nullable=False)
```

## Core Entities

### Account (`account.py`)

The root tenant entity representing an organization or individual subscription.

**Key Fields:**
- `name`: Legal/system name
- `slug`: URL-safe unique identifier
- `display_name`: UI display name
- `type`: INDIVIDUAL, BUSINESS, or ENTERPRISE
- `status`: PENDING, ACTIVE, SUSPENDED, CANCELLED

**Relationships:**
- Has many workspaces
- Has many roles
- Has configuration tables (1-1)

**Example:**
```python
account = Account(
    name="Acme Corporation",
    slug="acme-corp",
    display_name="ACME Corp",
    type=AccountType.ENTERPRISE,
    subscription_tier="enterprise"
)
```

### Account Configuration Entities

Each account has associated configuration tables for different aspects:

#### AccountAIConfig (`account_ai_config.py`)
AI and assistant settings:
- `enabled_assistants`: List of enabled assistant types
- `ai_model_preferences`: Preferred AI models
- `auto_suggestions`: Enable/disable AI suggestions

#### AccountSecurityConfig (`account_security_config.py`)
Security and authentication settings:
- `sso_enabled`: Single sign-on configuration
- `mfa_required`: Multi-factor authentication
- `password_policy`: Password complexity rules
- `session_timeout_minutes`: Session duration

#### AccountIntegrationConfig (`account_integration_config.py`)
Third-party integrations:
- `api_keys`: External API keys (encrypted)
- `webhook_endpoints`: Webhook configurations
- `oauth_configs`: OAuth provider settings

#### AccountComplianceConfig (`account_compliance_config.py`)
Compliance and regulatory settings:
- `sox_compliant`: SOX compliance flag
- `gdpr_enabled`: GDPR compliance
- `data_retention_days`: Data retention period
- `audit_log_enabled`: Audit logging

#### AccountWorkflowConfig (`account_workflow_config.py`)
Workflow and automation settings:
- `approval_hierarchy`: Approval chain configuration
- `notification_channels`: Enabled notification types
- `workflow_templates`: Custom workflow definitions

### User (`user.py`)

Represents a platform user.

**Key Fields:**
- `email`: Unique email address
- `username`: Unique username
- `display_name`: Display name
- `password_hash`: Encrypted password
- `status`: PENDING, ACTIVE, INACTIVE, SUSPENDED

**Features:**
- Email verification tracking
- Last login tracking
- Profile metadata storage

**Example:**
```python
user = User(
    email="john@example.com",
    username="john_doe",
    display_name="John Doe",
    password_hash=hash_password("secure_password"),
    status=UserStatus.ACTIVE
)
```

### Role (`role.py`)

Defines roles for RBAC (Role-Based Access Control).

**Key Fields:**
- `name`: Role name
- `description`: Role description
- `account_id`: Optional (null for system roles)

**System Roles:**
- `super_admin`: Platform administrator
- `account_owner`: Full account control
- `account_admin`: Account management
- `workspace_admin`: Workspace management
- `user`: Standard user

**Example:**
```python
role = Role(
    name="Finance Manager",
    description="Manages financial operations",
    account_id=account_id  # Account-specific role
)
```

### Permission (`permission.py`)

Defines granular permissions.

**Key Fields:**
- `name`: Permission identifier (e.g., "capex:approve")
- `description`: Permission description

**Permission Patterns:**
- `resource:action` format (e.g., "user:create")
- Wildcard support (e.g., "capex:*")
- Hierarchical (e.g., "account:*" includes all account permissions)

### UserRole (`user_role.py`)

Links users to roles with scope.

**Key Fields:**
- `user_id`: User reference
- `role_id`: Role reference
- `scope`: GLOBAL, ACCOUNT, or WORKSPACE
- `account_id`: Required for ACCOUNT/WORKSPACE scope
- `workspace_id`: Required for WORKSPACE scope

**Scoping:**
```python
# Global scope (platform admin)
UserRole(user_id=user_id, role_id=admin_role_id, scope=RoleScope.GLOBAL)

# Account scope
UserRole(user_id=user_id, role_id=role_id, scope=RoleScope.ACCOUNT, account_id=account_id)

# Workspace scope
UserRole(user_id=user_id, role_id=role_id, scope=RoleScope.WORKSPACE, 
         account_id=account_id, workspace_id=workspace_id)
```

### Workspace (`workspace.py`)

Organizational units within an account.

**Key Fields:**
- `account_id`: Parent account
- `name`: Workspace name
- `slug`: URL-safe identifier
- `type`: DEFAULT, DEPARTMENT, PROJECT, TEAM, REGION

**Features:**
- Budget tracking
- Member management
- Project association
- Settings storage

**Example:**
```python
workspace = Workspace(
    account_id=account_id,
    name="Engineering",
    slug="engineering",
    type=WorkspaceType.DEPARTMENT,
    budget_allocated=500000
)
```

## Entity Relationships

```
Account (1) ─────> (*) Workspace
   │                      │
   ├──> (1) AIConfig      └──> (*) Project
   ├──> (1) SecurityConfig
   ├──> (1) IntegrationConfig
   ├──> (1) ComplianceConfig
   └──> (1) WorkflowConfig
   
User (*) <───> (*) Role (via UserRole)
         UserRole has scope (GLOBAL/ACCOUNT/WORKSPACE)
         
Role (*) <───> (*) Permission (via RolePermission)
```

## Usage Patterns

### Creating Entities

```python
# With repository
from core_platform.data_layer import AccountRepository

async with AsyncSessionLocal() as session:
    repo = AccountRepository(session)
    account = await repo.create(
        name="Test Corp",
        slug="test-corp",
        display_name="Test Corporation",
        account_type=AccountType.BUSINESS
    )
```

### Querying with Relationships

```python
# Eager load relationships
from sqlalchemy.orm import selectinload

query = select(Account).options(
    selectinload(Account.workspaces),
    selectinload(Account.ai_config)
).where(Account.slug == "test-corp")

result = await session.execute(query)
account = result.scalar_one_or_none()
```

### Soft Delete

```python
# Soft delete an entity
account.soft_delete()
await session.commit()

# Query excluding soft-deleted
query = select(Account).where(
    Account.deleted_at.is_(None)
)
```

## Validation

Entities use SQLAlchemy validators and constraints:

```python
class Account(BaseEntity):
    slug = Column(String(100), unique=True, nullable=False)
    
    @validates('slug')
    def validate_slug(self, key, value):
        if not re.match(r'^[a-z0-9-]+$', value):
            raise ValueError("Slug must be lowercase alphanumeric with hyphens")
        return value
```

## Enums

Common enumerations used across entities:

```python
class AccountType(str, Enum):
    INDIVIDUAL = "INDIVIDUAL"
    BUSINESS = "BUSINESS"
    ENTERPRISE = "ENTERPRISE"

class AccountStatus(str, Enum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    CANCELLED = "CANCELLED"

class UserStatus(str, Enum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"

class RoleScope(str, Enum):
    GLOBAL = "GLOBAL"
    ACCOUNT = "ACCOUNT"
    WORKSPACE = "WORKSPACE"

class WorkspaceType(str, Enum):
    DEFAULT = "DEFAULT"
    DEPARTMENT = "DEPARTMENT"
    PROJECT = "PROJECT"
    TEAM = "TEAM"
    REGION = "REGION"
```

## Best Practices

1. **Always use UUIDs** for primary keys
2. **Include audit fields** (created_at, updated_at)
3. **Use soft deletes** for important entities
4. **Apply appropriate mixins** for consistency
5. **Define relationships** explicitly
6. **Use enums** for status/type fields
7. **Add indexes** for frequently queried fields
8. **Validate data** at the model level

## Migration Support

When modifying entities:

1. Create migration: `alembic revision --autogenerate -m "Description"`
2. Review generated migration
3. Apply: `alembic upgrade head`

## Testing

```python
from core_platform.entities.core import Account, AccountType

def test_account_creation():
    account = Account(
        name="Test",
        slug="test",
        display_name="Test Account",
        type=AccountType.BUSINESS
    )
    assert account.slug == "test"
    assert account.type == AccountType.BUSINESS
```