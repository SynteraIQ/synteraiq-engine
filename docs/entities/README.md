# SynteraIQ Entity Documentation

## Overview

This document provides comprehensive documentation for all database entities in the SynteraIQ platform. The entities are organized by domain and follow a consistent pattern using SQLAlchemy ORM with PostgreSQL.

## Entity Categories

### 1. Core Entities
- **Account**: Multi-tenant organizations/companies
- **User**: Global user identities
- **Workspace**: Logical containers within accounts
- **Department**: Organizational units for budget management
- **Membership**: User-account and user-workspace associations

### 2. RBAC (Role-Based Access Control) Entities
- **Role**: Named collections of permissions
- **Permission**: Granular access rights
- **RolePermission**: Maps roles to permissions
- **UserRole**: Assigns roles to users with scoping

### 3. Finance Entities
- **CapExProposal**: Capital expenditure proposals
- **AOPProject**: Annual operating plan projects
- **ApprovalThreshold**: Dynamic approval limits
- **BudgetAllocation**: Department budget tracking
- **CapExAttachment**: Proposal attachments

### 4. Workflow Entities
- **WorkflowDefinition**: Workflow templates
- **WorkflowRun**: Workflow execution instances
- **StepRun**: Individual workflow step executions
- **WorkflowTemplate**: Reusable workflow patterns

### 5. Knowledge Management Entities
- **KnowledgeItem**: Documents and resources
- **Chunk**: Searchable document segments
- **Citation**: Reference tracking
- **ContentBlob**: Binary content storage
- **Review**: Content quality tracking

### 6. Audit Entities
- **AuditLog**: Comprehensive change tracking
- **EntityAudit**: Entity-specific audit trails

## Entity Base Classes and Mixins

### BaseEntity
All entities inherit from `BaseEntity` which provides:
- `id`: UUID primary key
- `created_at`: Timestamp with timezone
- `updated_at`: Timestamp with timezone
- `created_by`: User UUID (audit)
- `updated_by`: User UUID (audit)

### Mixins

#### StandardEntityMixin
Adds multi-tenancy support:
- `account_id`: Required for tenant isolation
- `deleted_at`: Soft delete timestamp

#### WorkspaceEntityMixin
For workspace-scoped entities:
- Inherits from StandardEntityMixin
- `workspace_id`: Required workspace association

#### VersionedBusinessEntityMixin
For entities requiring version control:
- Inherits from StandardEntityMixin
- `version`: Integer version number
- `version_created_at`: Version timestamp
- `version_created_by`: Version author
- `is_current`: Boolean flag for current version

#### SoftDeleteMixin
Enables soft deletion:
- `deleted_at`: Deletion timestamp
- `deleted_by`: User who deleted

#### AuditMixin
Tracks changes:
- `__audit_fields__`: List of fields to audit
- Automatic audit log creation on changes

## Core Entity Details

### Account Entity
**Table**: `accounts`
**Purpose**: Top-level multi-tenant container

**Key Fields**:
- `name`: Legal/system name
- `slug`: Unique URL-safe identifier
- `status`: active, suspended, inactive, trial
- `type`: business, enterprise, individual, demo
- `subscription_tier`: Billing tier
- `max_users`: User limit
- `max_workspaces`: Workspace limit

**Regional Settings**:
- `country`: ISO 3166-1 alpha-3 code
- `currency`: ISO 4217 code
- `timezone`: IANA timezone
- `language`: BCP 47 language tag

**Indexes**:
- Unique case-insensitive slug
- Status and type for filtering
- Created date for sorting

### User Entity
**Table**: `users`
**Purpose**: Global user identities

**Key Fields**:
- `email`: Unique, normalized to lowercase
- `password_hash`: Bcrypt hash (nullable for SSO)
- `first_name`, `last_name`: Required profile data
- `status`: active, inactive, suspended, deleted
- `email_verified`: Boolean verification flag
- `last_login_at`: Security tracking

**Security Features**:
- Case-insensitive email uniqueness
- Password complexity validation
- Audit trail on critical fields
- Soft delete for GDPR compliance

### Workspace Entity
**Table**: `workspaces`
**Purpose**: Logical containers within accounts

**Key Fields**:
- `account_id`: Parent account (required)
- `name`: Display name
- `slug`: Unique within account
- `type`: department, project, team, etc.
- `status`: active, archived, deleted
- `settings`: JSONB configuration

**Features**:
- Hierarchical structure support
- Member count tracking
- Activity timestamps
- Flexible JSONB settings

### Department Entity
**Table**: `departments`
**Purpose**: Organizational units for budgets

**Key Fields**:
- `code`: Unique department code
- `name`: Department name
- `parent_id`: Hierarchical structure
- `manager_id`: Department head
- `cost_center`: Financial tracking code
- `annual_budget`: Budget allocation
- `is_active`: Active status

**Business Rules**:
- Unique code per account
- Optional parent for hierarchy
- Manager assignment tracking
- Cost center integration

## RBAC Entity Details

### Role Entity
**Table**: `roles`
**Purpose**: Permission groupings

**Key Fields**:
- `name`: Display name
- `slug`: Stable identifier
- `description`: Role purpose
- `is_system`: System-defined flag
- `account_id`: Tenant scope

**System Roles**:
- Admin: Full account access
- Member: Basic user access
- CAPEX Admin: Finance administration
- Proposal Initiator: Create proposals
- Approver: Approve workflows

### Permission Entity
**Table**: `permissions`
**Purpose**: Granular access rights

**Key Format**: `domain.resource.action`
Examples:
- `account.read`: View account details
- `proposal.create`: Create proposals
- `workspace.members.update`: Manage members

**Categories**:
- System: Platform administration
- Account: Account management
- User: User administration
- Workspace: Workspace operations
- Department: Department management
- Finance: Financial operations
- Workflow: Process management

### UserRole Entity
**Table**: `user_roles`
**Purpose**: Role assignments with scoping

**Scoping Levels**:
- Account: Role applies account-wide
- Workspace: Role limited to workspace
- Resource: Role for specific resource

**Extended RBAC Fields**:
- `scope`: account/workspace/resource
- `resource_type`: Type of resource
- `resource_id`: Specific resource
- `expires_at`: Optional expiration
- `assigned_by`: Assignment tracking

## Finance Entity Details

### CapExProposal Entity
**Table**: `capex_proposals`
**Purpose**: Capital expenditure requests

**Key Fields**:
- `proposal_number`: Unique identifier
- `title`: Proposal name
- `amount_requested`: Request amount
- `currency`: ISO currency code
- `status`: draft, submitted, approved, rejected
- `priority`: high, medium, low
- `department_id`: Requesting department

**Workflow Integration**:
- `workflow_run_id`: Active workflow
- `current_approval_step`: Current stage
- Automatic status updates from workflow

### AOPProject Entity
**Table**: `aop_projects`
**Purpose**: Annual operating plan projects

**Key Fields**:
- `project_code`: Unique project identifier
- `fiscal_year`: Planning year
- `total_budget`: Allocated budget
- `consumed_budget`: Spent amount
- `department_id`: Owning department
- `status`: planning, active, completed

## Entity Relationships

### Account Hierarchy
```
Account (1) --> (N) Workspace
Account (1) --> (N) Department
Account (1) --> (N) User (via Membership)
```

### RBAC Structure
```
Role (N) <--> (N) Permission (via RolePermission)
User (N) <--> (N) Role (via UserRole)
UserRole --> Account (optional scope)
UserRole --> Workspace (optional scope)
```

### Finance Relationships
```
Department (1) --> (N) CapExProposal
Department (1) --> (N) AOPProject
CapExProposal (1) --> (N) CapExAttachment
CapExProposal (1) --> (1) WorkflowRun
```

## Database Constraints

### Check Constraints
- Email format validation
- Status value restrictions
- Slug format requirements
- Amount positivity checks
- Date range validations

### Unique Constraints
- Account slugs (case-insensitive)
- User emails (case-insensitive)
- Role names per account
- Permission keys per account
- Department codes per account

### Foreign Key Cascades
- User deletion: CASCADE to UserRoles
- Role deletion: CASCADE to RolePermissions
- Account deletion: CASCADE to Workspaces
- Workspace deletion: SET NULL references

## Performance Optimizations

### Indexes
1. **Primary Indexes**: All UUID primary keys
2. **Foreign Key Indexes**: All relationships
3. **Query Indexes**: 
   - account_id for multi-tenancy
   - status fields for filtering
   - created_at for sorting
   - email/slug for lookups
4. **Composite Indexes**:
   - (account_id, slug) for unique lookups
   - (user_id, role_id, scope) for RBAC
5. **Functional Indexes**:
   - Lower(email) for case-insensitive search
   - Lower(slug) for case-insensitive uniqueness

### JSONB Fields
Used for flexible, schema-less data:
- Account.settings
- Workspace.metadata
- User.preferences
- Proposal.custom_fields

## Audit and Compliance

### Audit Features
1. **Field-Level Auditing**: Track changes to critical fields
2. **User Tracking**: created_by/updated_by on all entities
3. **Timestamp Tracking**: created_at/updated_at timestamps
4. **Soft Delete**: Preserve data for compliance
5. **Audit Log Table**: Comprehensive change history

### GDPR Compliance
- Soft delete for data recovery
- User data anonymization support
- Audit trail for data processing
- Consent tracking capabilities

## Migration Best Practices

### Schema Evolution
1. Use Alembic for all schema changes
2. Never modify existing migrations
3. Test migrations on staging first
4. Include rollback procedures
5. Document breaking changes

### Data Migration
1. Use batch processing for large datasets
2. Implement progress tracking
3. Validate data integrity post-migration
4. Keep migration logs
5. Plan for zero-downtime migrations

## Security Considerations

### Multi-Tenancy
- Always filter by account_id
- Validate tenant access in services
- Use Row-Level Security (RLS) where applicable
- Audit cross-tenant access attempts

### Data Protection
- Encrypt sensitive fields at rest
- Use secure password hashing (bcrypt)
- Implement field-level encryption for PII
- Regular security audits

### Access Control
- Enforce RBAC at service layer
- Validate permissions before operations
- Log permission checks
- Implement principle of least privilege

## Performance Guidelines

### Query Optimization
1. Use indexes effectively
2. Avoid N+1 queries with eager loading
3. Implement query result caching
4. Use database views for complex queries
5. Monitor slow query logs

### Scaling Strategies
1. Implement connection pooling
2. Use read replicas for queries
3. Partition large tables by tenant
4. Archive old data regularly
5. Implement caching layers

## Maintenance Operations

### Regular Tasks
1. Update database statistics
2. Rebuild fragmented indexes
3. Archive audit logs
4. Clean soft-deleted records
5. Monitor table growth

### Health Checks
1. Connection pool usage
2. Query performance metrics
3. Index usage statistics
4. Table size monitoring
5. Constraint violation tracking

## Development Guidelines

### Entity Creation
1. Extend BaseEntity
2. Choose appropriate mixins
3. Add docstrings
4. Define indexes
5. Add constraints
6. Configure audit fields

### Relationship Definition
1. Use clear naming conventions
2. Define cascade behaviors
3. Add back_populates
4. Document cardinality
5. Consider lazy loading

### Testing Requirements
1. Unit tests for entities
2. Integration tests for relationships
3. Performance tests for queries
4. Migration tests
5. Constraint validation tests

## Appendix

### Status Values

**Account Status**:
- `trial`: Trial period
- `active`: Active subscription
- `suspended`: Temporarily disabled
- `inactive`: No active subscription
- `cancelled`: Terminated

**User Status**:
- `active`: Can login
- `inactive`: Cannot login
- `suspended`: Temporarily blocked
- `deleted`: Soft deleted

**Proposal Status**:
- `draft`: Being prepared
- `submitted`: Under review
- `approved`: Approved
- `rejected`: Denied
- `cancelled`: Withdrawn

### Type Values

**Account Type**:
- `individual`: Personal account
- `business`: Standard business
- `enterprise`: Large organization
- `demo`: Demo account

**Workspace Type**:
- `department`: Department workspace
- `project`: Project workspace
- `team`: Team workspace
- `sandbox`: Testing workspace

### Common Patterns

**Slug Generation**:
```python
import re
def generate_slug(name):
    slug = re.sub(r'[^\w\s-]', '', name.lower())
    slug = re.sub(r'[-\s]+', '-', slug)
    return slug.strip('-')
```

**Soft Delete Query**:
```python
query = session.query(Entity).filter(
    Entity.deleted_at.is_(None)
)
```

**Multi-Tenant Query**:
```python
query = session.query(Entity).filter(
    Entity.account_id == current_account_id
)
```

## Support and Resources

- Database Schema Diagrams: `/docs/diagrams/`
- Migration Scripts: `/alembic/versions/`
- Entity Tests: `/tests/unit/entities/`
- Performance Benchmarks: `/tests/performance/`

---
*Last Updated: 2024*
*Version: 1.0*