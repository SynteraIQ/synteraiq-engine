# Production-Ready Entity Configuration

## Overview
All core platform entities have been enhanced with production-ready features for scalability, performance, and compliance.

## Key Production Features

### 1. Performance Optimizations
- **Strategic Indexes**: Each entity has carefully selected indexes for common query patterns
- **Partial Indexes**: Conditional indexes for active records, reducing index size
- **Case-Insensitive Indexes**: Functional indexes on slug/email fields for case-insensitive uniqueness
- **Composite Indexes**: Multi-column indexes for complex queries

### 2. Data Integrity
- **Check Constraints**: Enforce business rules at database level
  - Minimum length constraints for critical fields
  - Format validation for emails and keys
  - Enum validation for status fields
- **Unique Constraints**: Prevent duplicate data
  - Global uniqueness for emails
  - Account-scoped uniqueness for slugs
  - Workspace-scoped uniqueness for memberships

### 3. Audit & Compliance
- **Full Audit Trail**: All critical entities use `AuditMixin`
- **Soft Delete**: Recovery capability with `SoftDeleteMixin`
- **Entity-Specific Audit Tables**: Separate audit tables per entity type for performance
- **Audit Context**: Tracks who made changes and when

### 4. Multi-Tenancy
- **Account Isolation**: Complete data separation between accounts
- **Workspace Organization**: Logical grouping within accounts
- **Flexible Scoping**: Roles can be assigned at global, account, or workspace level

## Entity Details

### Account Entity
```sql
-- Key Features:
- Case-insensitive unique slug
- Subscription tier tracking
- Regional settings (timezone, currency, language)
- Limits enforcement (max_users, max_workspaces)
- JSONB fields for flexible configuration

-- Indexes:
- ux_accounts_lower_slug (unique, case-insensitive)
- ix_accounts_active (partial for active accounts)
- ix_accounts_trial (partial for trial accounts)
```

### User Entity
```sql
-- Key Features:
- Global unique email (case-insensitive)
- Password hashing with bcrypt
- Email verification tracking
- Last login tracking
- Soft delete for GDPR compliance

-- Indexes:
- ux_users_lower_email (unique, case-insensitive)
- ix_users_active (partial for active+verified users)
- ix_users_unverified (partial for pending verification)
```

### Workspace Entity
```sql
-- Key Features:
- Account-scoped unique slug
- Default workspace support
- Cascade delete from account
- Soft delete for recovery

-- Indexes:
- ux_workspaces_account_lower_slug (unique per account)
- ix_workspaces_default (partial for default workspaces)
- ix_workspaces_active (partial for non-deleted)
```

### Membership Entities

#### AccountMembership
```sql
-- Key Features:
- Unique user per account
- Account-scoped username (optional)
- Status tracking (ACTIVE, INVITED, SUSPENDED)
- JSONB metadata for custom attributes

-- Indexes:
- uq_account_memberships_account_user (unique)
- ux_account_memberships_account_lower_username (optional username)
- ix_account_memberships_active (partial for active members)
```

#### WorkspaceMembership
```sql
-- Key Features:
- Composite primary key (workspace_id, user_id)
- Status tracking
- Join date tracking
- Minimal overhead (pure junction table)

-- Indexes:
- ix_ws_memberships_active (partial for active members)
```

### RBAC Entities

#### Role
```sql
-- Key Features:
- Unique slug and name
- Case-insensitive slug
- Soft delete for recovery
- Full audit trail

-- Indexes:
- ux_roles_lower_slug (unique, case-insensitive)
```

#### Permission
```sql
-- Key Features:
- Hierarchical key structure (e.g., capex.request.create)
- Format validation with regex
- Soft delete for recovery

-- Indexes:
- ux_permissions_lower_key (unique, case-insensitive)
```

#### UserRole
```sql
-- Key Features:
- Flexible scoping (global/account/workspace)
- Unique constraints per scope level
- Check constraint prevents dual scoping
- Soft delete for recovery

-- Indexes:
- uq_user_roles_global (partial unique for global roles)
- uq_user_roles_account (partial unique for account roles)
- uq_user_roles_workspace (partial unique for workspace roles)
```

## Best Practices

### 1. Always Use Mixins
- `BaseEntity`: Provides id, timestamps, audit fields
- `SoftDeleteMixin`: Adds soft delete capability
- `AuditMixin`: Adds audit trail tracking

### 2. Index Strategy
- Add indexes for foreign keys
- Create partial indexes for common filters
- Use functional indexes for case-insensitive searches
- Consider composite indexes for multi-column queries

### 3. Constraint Strategy
- Use check constraints for data validation
- Add unique constraints for business rules
- Include table comments for documentation

### 4. Cascade Strategy
- CASCADE delete for dependent entities
- RESTRICT delete for referenced entities
- Soft delete for recoverable data

## Migration Considerations

### Adding New Indexes
```python
# In Alembic migration
op.create_index(
    "ix_table_column",
    "table_name",
    ["column"],
    postgresql_where=text("condition")  # For partial indexes
)
```

### Adding Check Constraints
```python
# In Alembic migration
op.create_check_constraint(
    "ck_table_rule",
    "table_name",
    "column > 0"
)
```

### Adding Table Comments
```python
# In entity definition
__table_args__ = (
    {'comment': 'Table description for documentation'},
)
```

## Performance Tips

1. **Use Partial Indexes**: Reduce index size by filtering rows
2. **Avoid Over-Indexing**: Each index adds write overhead
3. **Monitor Query Plans**: Use EXPLAIN ANALYZE to verify index usage
4. **Regular Maintenance**: VACUUM and ANALYZE tables periodically
5. **Consider Partitioning**: For very large audit tables

## Security Considerations

1. **Audit Everything**: Use AuditMixin for compliance
2. **Soft Delete**: Maintain data for recovery/compliance
3. **Check Constraints**: Enforce rules at database level
4. **Cascade Carefully**: Prevent accidental data loss
5. **Index Sensitive Fields**: Fast lookups without scanning

## Monitoring

### Key Metrics to Track
- Index hit ratio
- Table bloat
- Query performance
- Audit table growth
- Soft-deleted record count

### Maintenance Tasks
```sql
-- Vacuum tables
VACUUM ANALYZE table_name;

-- Check index usage
SELECT * FROM pg_stat_user_indexes WHERE relname = 'table_name';

-- Find missing indexes
SELECT * FROM pg_stat_user_tables WHERE seq_scan > idx_scan;
```

## Future Enhancements

1. **Table Partitioning**: For audit tables > 100M rows
2. **Read Replicas**: For read-heavy workloads
3. **Materialized Views**: For complex aggregations
4. **Archive Strategy**: Move old audit data to cold storage
5. **Index Advisor**: Automated index recommendations